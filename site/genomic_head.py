from dataclasses import dataclass
import math
import torch
from torch import nn
from torch.nn import functional as F

TYPES = ("cds", "utr", "promoter", "enhancer", "ncrna")
CLASSES = ("neutral",) + TYPES  # base IDs and marginal columns
N_TYPES = len(TYPES)
N_STATES = 1 << N_TYPES

@dataclass(frozen=True)
class HeadConfig:
    num_queries: int = 8          # M, query count
    projection_width: int = 128   # d, projection width
    alpha: float = 0.25           # maximum deviation of each scale from 1
    bypass_prob: float = 0.10     # per window, during training only

class GenomicHead(nn.Module):
    def __init__(self, width, phylo_width, config=HeadConfig()):
        super().__init__()
        self.config = config
        M, d = config.num_queries, config.projection_width
        if min(M, d, phylo_width) < 1 or not 0 <= config.bypass_prob <= 1:
            raise ValueError("Invalid dimensions or gate bypass probability.")
        self.phylo = nn.Linear(phylo_width, d, bias=False)
        nn.init.zeros_(self.phylo.weight)                   # start with g = 1
        self.norm = nn.LayerNorm(width)
        self.key = nn.Linear(width, d, bias=False)
        self.value = nn.Linear(width, d, bias=False)
        self.query = nn.Parameter(torch.randn(M, d) * 0.02)
        self.readout = nn.Linear(M * d, N_STATES)  # one row per complete joint state
        self.base = nn.Linear(d, len(CLASSES))

        ids = torch.arange(N_STATES)[:, None]
        bits = ((ids >> torch.arange(N_TYPES)) & 1).float()
        self.register_buffer("states", torch.cat((ids == 0, bits), dim=1))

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

    def adjust_scores(self, scores, length, offsets):
        if length < N_TYPES:  # One label per base limits how many types fit.
            impossible = self.states[:, 1:].sum(1) > length
            scores = scores.masked_fill(impossible, -torch.inf)
        if offsets is not None:
            if self.training or offsets.shape != (N_STATES,):
                raise ValueError("Offsets require eval mode and one entry per state.")
            scores = scores + offsets.to(scores)
            if not torch.isfinite(scores.amax(dim=1)).all():
                raise ValueError("Invalid offsets or no allowed state for a window.")
        return scores

    def forward(self, H, e, dense=False, offsets=None, alpha=None):
        self.check_inputs(H, e)
        X = self.norm(H)
        K, V = self.key(X), self.value(X)          # [B,L,d]
        g = self.gate(e, alpha)                    # 1 + α tanh(phylo(e)), or 1

        attn = self.query @ K.transpose(1, 2) / math.sqrt(K.size(-1))
        A = attn.float().softmax(-1)               # [B,M,L], over bases
        S = A.to(V.dtype) @ V                      # [B,M,d]
        z = self.readout((S * g).flatten(1))       # one logit per joint state
        scores = self.adjust_scores(z.float(), H.size(1), offsets)
        joint = scores.softmax(-1)                 # any feature: 1 - joint[:, 0]

        # Base CE also trains V and g. Skip this branch for window-only inference.
        base_logits = self.base(V * g).float() if dense else None
        return dict(scores=scores, joint=joint, base_logits=base_logits,
                    marginal=joint @ self.states.float(),
                    calls=self.states[scores.argmax(-1)].bool())


def window_targets(y):
    # y [B,L] is int64. Each observed functional label k sets bit k-1.
    counts = torch.zeros(len(y), len(CLASSES), dtype=torch.float32, device=y.device)
    counts.scatter_add_(1, y, torch.ones_like(y, dtype=counts.dtype))
    present = counts[:, 1:] > 0
    state = (present.long() << torch.arange(N_TYPES, device=y.device)).sum(1)
    return state, counts


def balanced_base_ce(logits, y, counts):
    ce = F.cross_entropy(logits.transpose(1, 2), y, reduction="none")  # [B,L]
    sums = torch.zeros_like(counts).scatter_add_(1, y, ce)            # [B,6]
    by_label = sums / counts.clamp_min(1)          # absent labels contribute 0
    by_window = by_label.sum(1) / (counts > 0).sum(1)
    return by_window.mean()


def training_loss(head, H, e, y, dense_weight=1.0):
    out = head(H, e, dense=(dense_weight != 0))
    state, counts = window_targets(y)              # [B], [B,6]
    loss = F.cross_entropy(out["scores"], state)
    if dense_weight != 0:
        base_ce = balanced_base_ce(out["base_logits"], y, counts)
        loss = loss + dense_weight * base_ce
    return loss, torch.bincount(state, minlength=N_STATES)


@torch.no_grad()
def fit_offsets(scores, target, tol=1e-6, max_steps=500):
    # Cached unadjusted logits [N,32]. Length masks are already -inf.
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


def example(encoder_states, species_embeddings, species_ids, start, stop, y):
    # H [B,L,D] covers only the scored bases. y [B,L] labels that slice.
    H = encoder_states[:, start:stop].detach().float()
    e = species_embeddings[species_ids].to(H.device).float()
    head = GenomicHead(H.size(-1), e.size(-1)).to(H.device)
    loss, batch_counts = training_loss(head, H, e, y)
    loss.backward()

    # Illustrate the readouts. In practice, use a trained checkpoint here.
    head.eval()
    with torch.no_grad():
        out = head(H, e)                          # window-only screening
        any_feature = 1 - out["joint"][:, 0]
        cds_and_utr = out["joint"][:, 3::4].sum(-1)  # both low bits on
        bases = head(H, e, dense=True)["base_logits"].softmax(-1)
        # Optional: fit b on a cache of unadjusted scores from representative windows.
        # b = fit_offsets(torch.cat(cached_batches), target_freq)
        # out = head(H, e, offsets=b)
    return any_feature, cds_and_utr, bases
