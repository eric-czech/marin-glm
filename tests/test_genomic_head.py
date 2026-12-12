"""Synthetic checks for the Architecture example. The site build needs no torch."""
from importlib.util import find_spec
import runpy
import unittest

from scripts.architecture_code import SOURCE, coverage_edges

if find_spec('torch') is not None:
    import torch
    from torch.nn import functional as F
    model = runpy.run_path(str(SOURCE))
    Head, Config = model['GenomicHead'], model['HeadConfig']
    train = model['training_loss']
    close = torch.testing.assert_close


@unittest.skipUnless(find_spec('torch'), 'PyTorch is optional')
class HeadTest(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(3)
        self.head = Head(16, 4, Config(bypass_prob=0))
        self.H = torch.randn(3, 8, 16)
        self.e = torch.randn(3, 4)
        self.y = torch.zeros(3, 8, 12, dtype=torch.bool)
        self.y[0, :2, 0] = True
        self.y[0, 0, 3] = True   # overlap, two features
        self.y[1, :, 1] = True   # one feature, complete coverage
        self.counts = self.y.sum(1)  # window 2 is neutral

    def test_screening_skips_both_optional_layers(self):
        calls = []
        for layer in [self.head.coverage, self.head.base]:
            layer.register_forward_hook(lambda module, args, out: calls.append(module))
        screen = self.head(self.H, self.e)
        self.assertFalse(calls)
        self.assertIsNone(screen['bin_logits'])
        self.assertIsNone(screen['base_logits'])
        for branch, layer in [('coverage', self.head.coverage), ('dense', self.head.base)]:
            calls.clear()
            out = self.head(self.H, self.e, **{branch: True})
            self.assertEqual(calls, [layer])
            close(out['joint'], screen['joint'])
        self.assertEqual(sum(p.numel() for p in Head(1024, 64).parameters()), 502650)

    def test_pairwise_scores_require_both_features(self):
        with torch.no_grad():
            self.head.readout.weight.zero_()
            self.head.readout.bias.zero_()
            self.head.readout.bias[0] = 2
            self.head.readout.bias[1] = -1
            self.head.readout.bias[12] = 3  # first pair, cds and 5utr
            self.head.readout.bias[-1] = -4  # last pair, snrna and snorna
        scores = self.head(self.H, self.e)['scores'][0]
        states = [0, 1, 2, 3, 7, 1024, 2048, 3072, 3075]
        close(scores[states], torch.tensor([0., 2., -1., 4., 4., 0., 0., -4., 0.]))

    def test_registry_bits(self):
        self.assertEqual(self.head.states.shape, (4096, 13))
        for idx in range(12):
            flags = self.head.states[1 << idx]
            self.assertEqual(flags.nonzero().flatten().tolist(), [idx + 1])
        self.assertEqual(self.head.states[0].nonzero().flatten().tolist(), [0])

    def test_loss_reductions(self):
        out = self.head(self.H, self.e, coverage=True, dense=True)
        self.assertEqual(model['window_targets'](self.counts).tolist(), [9, 2, 0])
        nll = -out['bin_logits'].log_softmax(-1)
        # Exact right endpoints 1/4, 1/8 and 1 land at K-3, K-4 and K-1.
        coverage = ((nll[0, 0, -3] + nll[0, 3, -4]) / 2 + nll[1, 1, -1]) / 2
        close(model['coverage_ce'](out['bin_logits'][:2], self.counts[:2], 8), coverage)
        ce = F.binary_cross_entropy_with_logits(out['base_logits'], self.y.float(),
                                                reduction='none').mean(-1)
        base0 = (ce[0, :2].mean() + ce[0, 0] + ce[0, 2:].mean()) / 3
        base = (base0 + ce[1].mean() + ce[2].mean()) / 3
        window = F.cross_entropy(out['scores'], torch.tensor([9, 2, 0]))
        loss, _ = train(self.head, self.H, self.e, self.y,
                        coverage_weight=.4, dense_weight=.3)
        close(loss, window + .4 * coverage + .3 * base)
        counts_only, _ = train(self.head, self.H, self.e, counts=self.counts,
                               dense_weight=0, coverage_weight=.4)
        close(counts_only, window + .4 * coverage)

    def test_one_base_and_neutral_batches(self):
        H = self.H[:, :1]
        y = torch.ones(3, 1, 12, dtype=torch.bool)
        loss, counts = train(self.head, H, self.e, y, coverage_weight=1)
        self.assertEqual(counts[4095], 3)
        self.assertTrue(loss.isfinite())
        q = self.head(H, self.e, coverage=True)['bin_logits'].softmax(-1)
        self.assertTrue((q[..., -1] == 1).all())
        loss, _ = train(self.head, self.H, self.e, self.y * False, coverage_weight=1)
        loss.backward()
        self.assertTrue(loss.isfinite())
        self.assertTrue((self.head.coverage.weight.grad == 0).all())

    def test_reachable_bins(self):
        edges = coverage_edges(SOURCE.read_text(encoding="utf-8"))
        for L in (1, 2048, 8193):
            limits = model['bin_limits'](L, Config().coverage_bins, 'cpu')
            self.assertEqual(limits.tolist(), [int(L * edge) for edge in edges[1:]])
        for K in (1, 4, 12):
            head = Head(16, 4, Config(coverage_bins=K))
            for L in (1, 3, 8, 257, 2048, 8193):
                expected = set()
                for n in range(1, L + 1):
                    expected.add(next(b for b in range(K) if n / L <= 2**(b - K + 1)))
                q = head.positive_bins(torch.zeros(1, 1024), L).softmax(-1)[0, 0]
                self.assertEqual(set(q.nonzero().flatten().tolist()), expected)

    def test_prevalence_and_zero_coverage(self):
        self.head.eval()
        out = self.head(self.H, self.e, coverage=True, dense=True)
        target = torch.zeros(4096)
        target[0], target[3] = 0.7, 0.3
        offsets = model['fit_offsets'](out['scores'], target)
        adj = self.head(self.H, self.e, coverage=True, dense=True, offsets=offsets)
        close(adj['joint'].mean(0), target, atol=2e-6, rtol=0)
        for result in (out, adj):
            probs = model['coverage_probabilities'](result)
            close(probs.sum(-1), torch.ones(3, 12))
            close(probs[..., 1:].sum(-1), result['marginal'][:, 1:])
        close(adj['bin_logits'], out['bin_logits'])
        close(adj['base_logits'], out['base_logits'])

    def test_gradient_paths(self):
        shared = {'norm', 'value', 'phylo'}
        attention = {'key', 'query'}
        out = self.head(self.H, self.e, coverage=True, dense=True)
        cases = [
            (F.cross_entropy(out['scores'], model['window_targets'](self.counts)),
             shared | attention | {'readout'}),
            (model['coverage_ce'](out['bin_logits'], self.counts, 8),
             shared | attention | {'coverage'}),
            (model['balanced_base_ce'](out['base_logits'], self.y), shared | {'base'}),
        ]
        for loss, expected in cases:
            self.head.zero_grad(set_to_none=True)
            loss.backward(retain_graph=True)
            for name, param in self.head.named_parameters():
                if name.split('.')[0] in expected:
                    self.assertGreater(param.grad.norm().item(), 0, name)
                else:
                    self.assertIsNone(param.grad, name)
