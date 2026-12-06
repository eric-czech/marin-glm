"""Count positive windows from all providers on one coordinate system per species.

Inputs use zero-based, half-open intervals. A sequence index refers to a
mapped chromosome or contig with an exact length. No sequence data is needed.
"""

import numpy as np

WIDTHS = (8_192, 131_072, 1_048_576)


def count_windows(lengths, seq, start, end, tier, cutoffs=(1, 2, 3)):
    """Return {tier cutoff: {window size: (examples, single-base tokens)}}."""
    lengths, seq, start, end, tier = (np.asarray(x, dtype=np.int64) for x in (lengths, seq, start, end, tier))
    if any(x.ndim != 1 for x in (lengths, seq, start, end, tier)):
        raise ValueError("Expected one-dimensional arrays")
    if np.any(lengths <= 0):
        raise ValueError("Expected positive chromosome or contig lengths")
    if not len(seq) == len(start) == len(end) == len(tier):
        raise ValueError("Intervals and tiers must be parallel")
    if not set(cutoffs) <= {1, 2, 3} or not np.all((1 <= tier) & (tier <= 4)):
        raise ValueError("Unknown evidence tier")
    ids = np.flatnonzero(tier <= max(cutoffs))
    if np.any((seq[ids] < 0) | (seq[ids] >= len(lengths))):
        raise ValueError("Interval without a mapped sequence")
    if np.any((start[ids] < 0) | (end[ids] <= start[ids]) | (end[ids] > lengths[seq[ids]])):
        raise ValueError("Interval outside the mapped sequence")
    # Sort once across all features, strands, isoforms and providers. The
    # ordering is still valid after filtering tiers or rounding to any grid.
    ids = ids[np.lexsort((start[ids], seq[ids]))]
    # Give each contig its own range aligned to all three grid widths.
    stride = WIDTHS[-1]
    padded = ((lengths + stride - 1) // stride) * stride
    offset = np.cumsum(padded) - padded
    counts = {}
    for cutoff in cutoffs:
        idx = ids[tier[ids] <= cutoff]
        origin = offset[seq[idx]]
        lo = origin + start[idx]
        hi = origin + end[idx]
        limit = origin + lengths[seq[idx]]
        counts[cutoff] = {}
        for width in WIDTHS:
            left = lo // width * width
            right = ((hi - 1) // width + 1) * width
            # Count just the extension beyond tiles already encountered.
            left[1:] = np.maximum(left[1:], np.maximum.accumulate(right[:-1]))
            fresh = right > left
            examples = int((right[fresh] - left[fresh]).sum()) // width
            # A short contig or terminal tile contributes only its real bases.
            missing = np.maximum(right[fresh] - limit[fresh], 0).sum()
            counts[cutoff][width] = (examples, examples * width - int(missing))
    return counts
