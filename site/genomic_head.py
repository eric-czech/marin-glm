from dataclasses import dataclass
import math
import torch
from torch import nn
from torch.nn import functional as F

# Stable order from data/support/site/genomic-classes.json, checked at build time.
TYPES = ("cds", "5utr", "3utr", "intron", "promoter", "enhancer", "silencer",
         "trna", "rrna", "lncrna", "snrna", "snorna")
CLASSES = ("neutral",) + TYPES  # label IDs and marginal columns
N_TYPES = len(TYPES)
N_PAIRS = N_TYPES * (N_TYPES - 1) // 2
N_STATES = 1 << N_TYPES


@dataclass(frozen=True)
class HeadConfig:
    num_queries: int = 8          # M, query count
    projection_width: int = 128   # d, projection width
    coverage_bins: int = 12       # K, positive bins with doubling upper bounds
    alpha: float = 0.25           # maximum deviation of each scale from 1
    bypass_prob: float = 0.10     # per window, during training only


class GenomicHead(nn.Module):
    def __init__(self, width, phylo_width, config=HeadConfig()):
        super().__init__()
        self.config = config
        M, d = config.num_queries, config.projection_width
        if min(M, d, phylo_width) < 1 or not 0 <= config.bypass_prob <= 1:
            raise ValueError("Invalid dimensions or gate bypass probability.")
        if not 1 <= config.coverage_bins <= 63:
            raise ValueError("Expected 1 to 63 positive bins.")
        self.phylo = nn.Linear(phylo_width, d, bias=False)
        nn.init.zeros_(self.phylo.weight)                   # start with g = 1
        self.norm = nn.LayerNorm(width)
        self.key = nn.Linear(width, d, bias=False)
        self.value = nn.Linear(width, d, bias=False)
        self.query = nn.Parameter(torch.randn(M, d) * 0.02)
        self.readout = nn.Linear(M * d, N_TYPES + N_PAIRS)
        self.coverage = nn.Linear(M * d + 1, N_TYPES * config.coverage_bins)
        self.base = nn.Linear(d, N_TYPES)

        ids = torch.arange(N_STATES)[:, None]
        bits = ((ids >> torch.arange(N_TYPES)) & 1).float()
        self.register_buffer("states", torch.cat((ids == 0, bits), dim=1))
        i, j = torch.triu_indices(N_TYPES, N_TYPES, offset=1)
        state_terms = torch.cat((bits, bits[:, i] * bits[:, j]), dim=1)
        self.register_buffer("state_terms", state_terms, persistent=False)

    def gate(self, e, alpha):
        alpha = self.config.alpha if alpha is None else alpha
        if not 0 <= alpha <= 1:
            raise ValueError("Expected alpha between 0 and 1.")
        if alpha == 0:
            return 1.0
        delta = alpha * self.phylo(e.detach()).tanh()       # [B,d]
        if self.training:
            keep = torch.rand(len(e), 1, device=e.device) >= self.config.bypass_prob
            delta = delta * keep
        return 1 + delta[:, None, :]                        # [B,1,d]

    def check_inputs(self, H, e):
        if H.ndim != 3 or H.size(1) == 0:
            raise ValueError("Expected nonempty windows [B,L,D].")
        if e.shape != (len(H), self.phylo.in_features):
            raise ValueError("Expected one species embedding per window.")

    def adjust_scores(self, scores, offsets):
        if offsets is not None:
            if self.training or offsets.shape != (N_STATES,):
                raise ValueError("Offsets require eval mode and one entry per state.")
            scores = scores + offsets.to(scores)
            if not torch.isfinite(scores.amax(dim=1)).all():
                raise ValueError("Invalid offsets or no allowed state for a window.")
        return scores

    def positive_bins(self, h, L):
        K = self.config.coverage_bins
        log_L = h.new_full((len(h), 1), math.log(L))
        z = self.coverage(torch.cat((h, log_L), dim=1))
        z = z.float().reshape(len(h), N_TYPES, K)
        upper = bin_limits(L, K, h.device)
        lower = F.pad(upper[:-1], (1, 0))
        return z.masked_fill(upper == lower, -torch.inf)

    def forward(self, H, e, dense=False, offsets=None, alpha=None, *, coverage=False):
        self.check_inputs(H, e)
        X = self.norm(H)
        keys, V = self.key(X), self.value(X)            # [B,L,d]
        g = self.gate(e, alpha)                        # shared species scales

        attn = self.query @ keys.transpose(1, 2) / math.sqrt(keys.size(-1))
        A = attn.float().softmax(-1)                   # [B,M,L]
        h = ((A.to(V.dtype) @ V) * g).flatten(1)       # [B,M*d]

        coefficients = self.readout(h)                # [B,78], unary then pairwise
        scores = F.linear(coefficients, self.state_terms).float()  # [B,4096]
        scores = self.adjust_scores(scores, offsets)
        joint = scores.softmax(-1)                     # [B,4096]
        bins = self.positive_bins(h, H.size(1)) if coverage else None
        bases = self.base(V * g).float() if dense else None
        return dict(scores=scores, joint=joint, marginal=joint @ self.states.float(),
                    calls=self.states[scores.argmax(-1)].bool(),
                    bin_logits=bins, base_logits=bases)


def bin_limits(L, K, device):
    # Inclusive upper counts floor(L / 2**r) avoid rounding at bin edges.
    r = torch.arange(K - 1, -1, -1, device=device)
    return L >> r


def coverage_probabilities(out):
    # [B,12,K+1]. Column 0 means zero coverage of this particular feature.
    q = out["bin_logits"].softmax(-1)
    m = out["marginal"][:, 1:, None].clamp(0, 1)
    return torch.cat((1 - m, m * q), dim=-1)


def window_targets(counts):
    # Column k-1 gives the count for feature ID k. All zeros give state 0.
    bits = torch.arange(N_TYPES, device=counts.device)
    return ((counts > 0).long() << bits).sum(1)


def coverage_ce(logits, counts, L):
    upper = bin_limits(L, logits.size(-1), counts.device)
    present = counts > 0                               # [B,12], from annotations
    bins = (counts[..., None] > upper).sum(-1)
    targets = bins.masked_fill(~present, -100)          # CE ignores absent features
    ce = F.cross_entropy(logits.transpose(1, 2), targets, reduction="none")
    per_window = ce.sum(1) / present.sum(1).clamp_min(1)
    return per_window.sum() / present.any(1).sum().clamp_min(1)


def balanced_base_ce(logits, y):
    errors = F.binary_cross_entropy_with_logits(logits, y.float(), reduction="none")
    per_base = errors.mean(-1, keepdim=True)            # [B,L,1]
    groups = torch.cat((~y.any(-1, keepdim=True), y), dim=-1)  # neutral first
    sizes = groups.sum(1)                              # [B,13], groups can overlap
    per_group = (groups * per_base).sum(1) / sizes.clamp_min(1)
    return (per_group.sum(1) / (sizes > 0).sum(1)).mean()


def objective(out, counts, L, y, dense_weight, coverage_weight):
    state = window_targets(counts)
    loss = F.cross_entropy(out["scores"], state)
    if dense_weight:
        loss = loss + dense_weight * balanced_base_ce(out["base_logits"], y)
    if coverage_weight:
        loss = loss + coverage_weight * coverage_ce(out["bin_logits"], counts, L)
    return loss, torch.bincount(state, minlength=N_STATES)


def training_loss(head, H, e, y=None, *, counts=None, dense_weight=1., coverage_weight):
    # Supply either multi-hot labels or precomputed counts for window training.
    B, L, _ = H.shape
    if y is not None:
        if y.shape != (B, L, N_TYPES) or y.dtype != torch.bool or counts is not None:
            raise ValueError("Supply boolean labels [B,L,12] without separate counts.")
        counts = y.sum(1)
    elif dense_weight or counts is None:
        raise ValueError("Counts-only training requires counts and dense_weight=0.")
    elif (counts.shape != (B, N_TYPES) or counts.dtype != torch.long
          or ((counts < 0) | (counts > L)).any()):
        raise ValueError("Expected int64 counts [B,12] between 0 and L.")
    if dense_weight < 0 or coverage_weight < 0:
        raise ValueError("Auxiliary weights must be nonnegative.")
    out = head(H, e, dense=bool(dense_weight), coverage=bool(coverage_weight))
    return objective(out, counts, L, y, dense_weight, coverage_weight)


@torch.no_grad()
def fit_offsets(scores, target, tol=1e-6, max_steps=500):
    # Fit the mean joint probabilities on a cache of unadjusted logits [N,4096].
    if scores.ndim != 2 or scores.size(1) != N_STATES or scores.size(0) == 0:
        raise ValueError("Expected a nonempty [windows,states] cache.")
    t = target.to(device=scores.device, dtype=torch.float64)
    if t.shape != (N_STATES,) or (t < 0).any() or not torch.isclose(t.sum(), t.new_tensor(1.)):
        raise ValueError("Expected nonnegative state frequencies summing to one.")
    t = t / t.sum()
    keep = t > 0
    z = scores[:, keep].double()
    if not torch.isfinite(z.amax(1)).all() or not torch.isfinite(z.amax(0)).all():
        raise ValueError("Invalid logits or no support for a window or target state.")

    b = torch.zeros_like(t[keep])
    for _ in range(max_steps):
        log_p = (z + b).log_softmax(dim=1)
        log_mean = log_p.logsumexp(dim=0) - math.log(len(z))
        if (log_mean.exp() - t[keep]).abs().max() <= tol:
            offsets = torch.full_like(t, -torch.inf)       # mask zero targets
            offsets[keep] = b
            return offsets
        b += t[keep].log() - log_mean
        b -= b.mean()
    raise ValueError("Frequency fit did not converge. Check support and step limit.")


def example(encoder_states, species_embeddings, species_ids, start, stop, y, mu):
    # y [B,L,12] contains overlapping boolean labels for this slice.
    H = encoder_states[:, start:stop].detach().float()
    e = species_embeddings[species_ids].to(H.device).float()
    head = GenomicHead(H.size(-1), e.size(-1)).to(H.device)
    loss, state_counts = training_loss(head, H, e, y, coverage_weight=mu)
    loss.backward()
    # Without positions, pass counts=y.sum(1), dense_weight=0, coverage_weight=mu.

    # Illustrate inference. Use a trained checkpoint in practice.
    head.eval()
    with torch.no_grad():
        out = head(H, e)                          # no coverage or nucleotide readout
        any_feature = 1 - out["joint"][:, 0]
        # Bits 0 and 1 correspond to cds and 5utr. Other bits are free.
        cds_and_5utr = out["joint"][:, 3::4].sum(-1)
        # Optional prevalence adjustment: pass offsets=fit_offsets(cache, target).
        detailed = head(H, e, coverage=True, dense=True)
        coverage = coverage_probabilities(detailed)       # [B,12,K+1]
        bases = detailed["base_logits"].sigmoid()         # [B,L,12]
    return any_feature, cds_and_5utr, coverage, bases
