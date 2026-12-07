"""Reciprocal, whole-interval placement using UCSC chains and pinned sequence sizes.

Chain headers call the input assembly "target" (tName) and the output "query"
(qName). API names refer to the direction of the desired coordinate conversion.
All intervals, including the intervals returned on reverse alignments, use
zero-based half-open coordinates on the forward reference sequence.
"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from contextlib import contextmanager
from itertools import accumulate
from numbers import Integral
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NamedTuple


class _Block(NamedTuple):
    start: int
    end: int
    output_start: int
    sequence: str
    orientation: str
    chain_id: int


class Interval(NamedTuple):
    sequence: str
    start: int
    end: int
    strand: str


class Placement(NamedTuple):
    interval: Interval | None
    reason: str


class Chain:
    """Load and check an entire chain file before using any of its blocks."""

    def __init__(self, lines, source_sizes, target_sizes):
        self.source_sizes = dict(source_sizes)
        self.target_sizes = dict(target_sizes)
        for sizes in (self.source_sizes, self.target_sizes):
            if not sizes or any(
                not isinstance(name, str)
                or not name
                or isinstance(size, bool)
                or not isinstance(size, Integral)
                or size < 1
                for name, size in sizes.items()
            ):
                raise ValueError(
                    "A sequence manifest must give a positive integer length per named sequence"
                )
        by_sequence = defaultdict(list)
        ids = set()
        active = False
        for number, line in enumerate(lines, 1):
            parts = line.split()
            if not parts or parts[0].startswith("#"):
                if active:
                    raise ValueError(f"Unterminated chain at line {number}")
                continue
            if parts[0] == "chain":
                if active or len(parts) != 13:
                    raise ValueError(f"Invalid chain header at line {number}")
                (
                    _,
                    score,
                    seq,
                    size,
                    side,
                    start,
                    stop,
                    out,
                    out_size,
                    orientation,
                    qstart,
                    qstop,
                    ident,
                ) = parts
                score, size, start, stop, out_size, qstart, qstop, ident = map(
                    int, (score, size, start, stop, out_size, qstart, qstop, ident)
                )
                if (
                    score < 0
                    or ident < 0
                    or ident in ids
                    or side != "+"
                    or orientation not in ("+", "-")
                    or not (0 <= start < stop <= size)
                    or not (0 <= qstart < qstop <= out_size)
                ):
                    raise ValueError(
                        f"Invalid chain coordinates, ID or orientation at line {number}"
                    )
                if (
                    self.source_sizes.get(seq) != size
                    or self.target_sizes.get(out) != out_size
                ):
                    raise ValueError(
                        f"Chain sequence size disagrees with reference at line {number}"
                    )
                ids.add(ident)
                active = True
                continue
            if not active or len(parts) not in (1, 3):
                raise ValueError(f"Unexpected alignment block at line {number}")
            n, *gaps = map(int, parts)
            if (
                n <= 0
                or start + n > stop
                or qstart + n > qstop
                or any(g < 0 for g in gaps)
            ):
                raise ValueError(f"Invalid alignment block at line {number}")
            output_start = qstart if orientation == "+" else out_size - qstart - n
            by_sequence[seq].append(
                _Block(start, start + n, output_start, out, orientation, ident)
            )
            start += n
            qstart += n
            if gaps:
                start += gaps[0]
                qstart += gaps[1]
                if start >= stop or qstart >= qstop:
                    raise ValueError(
                        f"Alignment gap leaves no terminal block at line {number}"
                    )
            else:
                if start != stop or qstart != qstop:
                    raise ValueError(
                        f"Terminal block misses chain endpoint at line {number}"
                    )
                active = False
        if active or not ids:
            raise ValueError("Missing terminal block or empty chain file")
        self._index = {}
        for seq, blocks in by_sequence.items():
            blocks.sort()
            self._index[seq] = (
                [b.start for b in blocks],
                list(accumulate((b.end for b in blocks), max)),
                blocks,
            )

    def _whole(self, sequence, lo, hi):
        if sequence not in self.source_sizes:
            raise ValueError(f"Unknown source sequence {sequence!r}")
        if (
            not isinstance(lo, Integral)
            or not isinstance(hi, Integral)
            or isinstance(lo, bool)
            or isinstance(hi, bool)
            or not 0 <= lo < hi <= self.source_sizes[sequence]
        ):
            raise ValueError(f"Source interval outside {sequence}")
        lo, hi = int(lo), int(hi)
        if sequence not in self._index:
            return Placement(None, "no aligned bases")
        starts, ends, blocks = self._index[sequence]
        hits = {}
        for i in range(bisect_right(ends, lo), bisect_left(starts, hi)):
            b = blocks[i]
            a, z = max(lo, b.start), min(hi, b.end)
            if a >= z:
                continue
            if b.orientation == "+":
                x, y = b.output_start + a - b.start, b.output_start + z - b.start
            else:
                x, y = b.output_start + b.end - z, b.output_start + b.end - a
            covered, left, right = hits.get(
                (b.chain_id, b.sequence, b.orientation), (0, x, y)
            )
            hits[b.chain_id, b.sequence, b.orientation] = (
                covered + z - a,
                min(x, left),
                max(y, right),
            )
        full = {
            Interval(seq, start, end, direction)
            for (_, seq, direction), (covered, start, end) in hits.items()
            if covered == hi - lo
        }
        if not full:
            return Placement(
                None, "partial source interval" if hits else "no aligned bases"
            )
        if len(full) != 1:
            return Placement(None, "multiple whole placements")
        mapped = full.pop()
        if mapped.end - mapped.start != hi - lo:
            return Placement(None, "insertion on destination")
        return Placement(mapped, "")


class ReciprocalChain:
    def __init__(self, forward, reverse):
        if (
            forward.source_sizes != reverse.target_sizes
            or forward.target_sizes != reverse.source_sizes
        ):
            raise ValueError(
                "Forward and reverse chains must describe the same pair of references"
            )
        self.forward = forward
        self.reverse = reverse

    def place(self, sequence, start, end, strand):
        if strand not in ("+", "-", "unknown"):
            raise ValueError(f"Invalid feature strand {strand!r}")
        result = self.forward._whole(sequence, start, end)
        hit = result.interval
        if hit is None:
            return result
        back = self.reverse._whole(hit.sequence, hit.start, hit.end)
        if back.interval is None:
            return Placement(None, "reverse: " + back.reason)
        if back.interval != Interval(sequence, start, end, hit.strand):
            return Placement(None, "reciprocal coordinates or orientation differ")
        out_strand = (
            {"+": "-", "-": "+", "unknown": "unknown"}[strand]
            if hit.strand == "-"
            else strand
        )
        return Placement(Interval(hit.sequence, hit.start, hit.end, out_strand), "")


@contextmanager
def atomic_output(path):
    """A failed writer leaves the previous completed file at its original path."""
    path = Path(path)
    with NamedTemporaryFile(
        dir=path.parent, prefix=path.name + ".", suffix=".pending", delete=False
    ) as handle:
        tmp = Path(handle.name)
    try:
        yield tmp
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
