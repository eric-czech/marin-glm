"""Reciprocal feature placement using UCSC chains and pinned sequence sizes.

Chain headers call the input assembly "target" (tName) and the output "query"
(qName). API names refer to the direction of the desired coordinate conversion.
All intervals, including the intervals returned on reverse alignments, use
zero-based half-open coordinates on the forward reference sequence.
"""

import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from contextlib import contextmanager
from itertools import accumulate, pairwise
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


class _Gap(NamedTuple):
    # Bounds include the indel and the aligned runs immediately beside it.
    lo: int
    hi: int
    src: int
    dst: int  # in alignment orientation
    sq: int
    tq: int
    sequence: str
    orientation: str


def _decode_edits(cigar):
    ops = re.findall(r"([1-9][0-9]*)([ID])", cigar)
    if (
        not ops
        or "".join(n + op for n, op in ops) != cigar
        or any(a[1] == b[1] for a, b in pairwise(ops))
    ):
        raise ValueError("Invalid ordered gap operations")
    return [(int(n) if op == "I" else 0, int(n) if op == "D" else 0) for n, op in ops]


class Interval(NamedTuple):
    sequence: str
    start: int
    end: int
    strand: str


class Placement(NamedTuple):
    interval: Interval | None
    reason: str


def _junction_bases(start, end):
    return (*range(start - 2, start + 2), *range(end - 2, end + 2))


def _read_bases(fetch, sequence, start, end):
    bases = fetch(sequence, start, end)
    if isinstance(bases, str):
        bases = bases.encode("ascii")
    if not isinstance(bases, bytes) or len(bases) != end - start:
        raise ValueError(
            f"Sequence reader did not return all bases for {sequence}[{start}:{end}]"
        )
    bases = bases.upper()
    if bases.translate(None, b"ACGTRYSWKMBDHVN"):
        raise ValueError(f"Invalid DNA symbol for {sequence}[{start}:{end}]")
    return bases


_COMPLEMENT = bytes.maketrans(b"ACGTRYSWKMBDHVN", b"TGCAYRSWMKVHDBN")


def _oriented_bases(fetch, name, start, end, size, strand):
    if strand == "+":
        return _read_bases(fetch, name, start, end)
    return _read_bases(fetch, name, size - end, size - start).translate(_COMPLEMENT)[
        ::-1
    ]


def _repeat_allows_shift(source, target, src, dst, source_gap, target_gap, shift):
    """Can this indel move by shift columns while preserving every aligned base pair?

    Identical copies on the longer allele preserve the original substitutions
    as well as the matches. Require called DNA on both alleles. Read outwards
    from the gap to stop at the first difference between repeat copies.
    """
    distance = abs(shift)
    for offset in range(0, distance, 64):
        stop = min(distance, offset + 64)
        lo, hi = (offset, stop) if shift > 0 else (-stop, -offset)
        a = source(src + lo, src + hi)
        b = target(dst + lo, dst + hi)
        if a.translate(None, b"ACGT") or b.translate(None, b"ACGT"):
            return False
        if source_gap:
            same_copy = a == source(src + source_gap + lo, src + source_gap + hi)
        else:
            same_copy = b == target(dst + target_gap + lo, dst + target_gap + hi)
        if not same_copy:
            return False
    return True


def _called_interior(fetch, interval):
    # The junction checks already cover the two terminal bases on either side.
    for start in range(interval.start + 2, interval.end - 2, 65536):
        bases = _read_bases(
            fetch, interval.sequence, start, min(start + 65536, interval.end - 2)
        )
        if bases.translate(None, b"ACGT"):
            return False
    return True


def _junction_sequence(fetch, interval):
    name, start, end, orientation = interval
    bases = _read_bases(fetch, name, start - 2, start + 2) + _read_bases(
        fetch, name, end - 2, end + 2
    )
    if orientation == "-":
        return bases.translate(bytes.maketrans(b"ACGT", b"TGCA"))[::-1]
    return bases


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
        self._ordered_gaps = defaultdict(list)
        ids = set()
        active = False
        first = False
        before = after = adjoining = None
        for number, line in enumerate(lines, 1):
            parts = line.split()
            if parts and parts[0] in ("#gap-before", "#gap-after"):
                if not active or len(parts) != 2:
                    raise ValueError(f"Misplaced ordered gap at line {number}")
                if parts[0] == "#gap-before":
                    if not first or before is not None:
                        raise ValueError(f"Unexpected leading gap at line {number}")
                    before = _decode_edits(parts[1])
                else:
                    if after is not None:
                        raise ValueError(f"Duplicate gap at line {number}")
                    after = _decode_edits(parts[1])
                continue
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
                first = True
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
            if before is not None:
                if (
                    sum(s for s, _ in before) > start
                    or sum(t for _, t in before) > qstart
                ):
                    raise ValueError(
                        f"Leading edits outside reference at line {number}"
                    )
                adjoining = before[-1]
            if adjoining is not None:
                # Only the last deposited gap touches this aligned run.
                s, t = adjoining
                self._ordered_gaps[seq].append(
                    _Gap(
                        start - s,
                        start + n,
                        start - s,
                        qstart - t,
                        s,
                        t,
                        out,
                        orientation,
                    )
                )
            before = adjoining = None
            start += n
            qstart += n
            if after is not None:
                total = tuple(map(sum, zip(*after)))
                if gaps and (tuple(gaps) != total or not all(gaps)):
                    raise ValueError(
                        f"Ordered edits disagree with chain gap at line {number}"
                    )
                if start + total[0] > size or qstart + total[1] > out_size:
                    raise ValueError(
                        f"Trailing edits outside reference at line {number}"
                    )
                # The first gap can move left. For an internal compound gap the
                # final gap can also move right into the next aligned block.
                s, t = after[0]
                self._ordered_gaps[seq].append(
                    _Gap(start - n, start + s, start, qstart, s, t, out, orientation)
                )
                adjoining = after[-1] if gaps else None
                after = None
            first = False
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
        self._gap_indices = {}
        for seq, blocks in by_sequence.items():
            blocks.sort()
            self._index[seq] = (
                [b.start for b in blocks],
                list(accumulate((b.end for b in blocks), max)),
                blocks,
            )

    def _junction_target(self, sequence, start, end):
        if start < 2 or end + 2 > self.source_sizes[sequence] or end - start < 4:
            return Placement(None, "incomplete splice junctions")
        if sequence not in self._index:
            return Placement(None, "unaligned splice junction")
        starts, ends, blocks = self._index[sequence]
        common = None
        mapped = []
        for position in _junction_bases(start, end):
            hits = defaultdict(set)
            for i in range(
                bisect_right(ends, position), bisect_right(starts, position)
            ):
                block = blocks[i]
                if position >= block.end:
                    continue
                offset = (
                    position - block.start
                    if block.orientation == "+"
                    else block.end - 1 - position
                )
                hits[
                    block.sequence, block.output_start + offset, block.orientation
                ].add(block.chain_id)
            if not hits:
                return Placement(None, "unaligned splice junction")
            if len(hits) != 1:
                return Placement(None, "multiple splice junction placements")
            (name, coordinate, orientation), ids = next(iter(hits.items()))
            common = ids if common is None else common & ids
            if not common:
                return Placement(None, "splice junctions on different alignments")
            mapped.append(coordinate)
        lo, hi = min(mapped) + 2, max(mapped) - 1
        expected = _junction_bases(lo, hi)
        if hi - lo < 4 or tuple(mapped) != (
            expected if orientation == "+" else expected[::-1]
        ):
            return Placement(None, "discontinuous splice junction")
        return Placement(Interval(name, lo, hi, orientation), "")

    def _gap_index(self, sequence):
        # A competing alignment can put a boundary base inside a gap. Index the
        # gap AND its two adjacent runs to find these alternatives too.
        if sequence not in self._gap_indices:
            previous = {}
            gaps = list(self._ordered_gaps.get(sequence, ()))
            for right in self._index[sequence][2]:
                left = previous.get(right.chain_id)
                previous[right.chain_id] = right
                if left is None:
                    continue
                width = left.end - left.start
                if left.orientation == "+":
                    dst = left.output_start + width
                    target_gap = right.output_start - dst
                else:
                    dst = self.target_sizes[left.sequence] - left.output_start
                    target_gap = left.output_start - (
                        right.output_start + right.end - right.start
                    )
                source_gap = right.start - left.end
                if bool(target_gap) != bool(source_gap):
                    gaps.append(
                        _Gap(
                            left.start,
                            right.end,
                            left.end,
                            dst,
                            source_gap,
                            target_gap,
                            left.sequence,
                            left.orientation,
                        )
                    )
            gaps.sort(key=lambda gap: gap.lo)
            self._gap_indices[sequence] = (
                [g.lo for g in gaps],
                list(accumulate((g.hi for g in gaps), max)),
                gaps,
            )
        return self._gap_indices[sequence]

    def _repeat_conflict(self, sequence, start, end, hit, source_bases, target_bases):
        """Find a second concrete boundary coordinate from an equivalent indel placement."""
        starts, ends, gaps = self._gap_index(sequence)
        expected = _junction_bases(hit.start, hit.end)
        if hit.strand == "-":
            expected = expected[::-1]

        def source(a, b):
            return _read_bases(source_bases, sequence, a, b)

        for pos, want in zip(_junction_bases(start, end), expected):
            for i in range(bisect_right(ends, pos), bisect_right(starts, pos)):
                first, last, src, dst, sq, tq, name, direction = gaps[i]
                if pos >= last:
                    continue
                size = self.target_sizes[name]
                z = pos - src
                # In the source, an anchor is either before the shifted gap,
                # after it, or unaligned. Only the first two give coordinates.
                candidates = (
                    (max(0, z + 1), dst + z),
                    (min(0, z - sq), dst + z + tq - sq),
                )
                for k, oriented in candidates:
                    if not k or k < first - src or k > last - src - sq:
                        continue
                    mapped = oriented if direction == "+" else size - 1 - oriented
                    if (name, mapped, direction) == (
                        hit.sequence,
                        want,
                        hit.strand,
                    ):
                        continue

                    def target(a, b, name=name, size=size, direction=direction):
                        return _oriented_bases(
                            target_bases, name, a, b, size, direction
                        )

                    if _repeat_allows_shift(
                        source, target, src, dst, sq, tq, k
                    ) and source(pos, pos + 1) == target(oriented, oriented + 1):
                        return True
        return False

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

    def place(
        self,
        sequence,
        start,
        end,
        strand,
        *,
        feature_id=None,
        source_bases=None,
        target_bases=None,
    ):
        """Place a feature on the target assembly; readers take forward half-open coordinates.

        A gapped intron can retain its identity through its two splice junctions.
        Sequence readers are required when testing such a placement. Other feature
        classes and ungapped introns use the ordinary whole-interval rule.
        """
        strict = self._place_whole(sequence, start, end, strand)
        gap_reasons = ("partial source interval", "insertion on destination")
        if (
            feature_id != "intron"
            or strict.interval is not None
            or strict.reason.removeprefix("reverse: ") not in gap_reasons
        ):
            return strict
        return self._place_intron(
            sequence, start, end, strand, source_bases, target_bases
        )

    def _place_intron(self, sequence, start, end, strand, source_bases, target_bases):
        result = self.forward._junction_target(sequence, start, end)
        hit = result.interval
        if hit is None:
            return result
        back = self.reverse._junction_target(hit.sequence, hit.start, hit.end)
        if back.interval is None:
            return Placement(None, "reverse: " + back.reason)
        if back.interval != Interval(sequence, start, end, hit.strand):
            return Placement(None, "reciprocal splice junctions or orientation differ")
        if source_bases is None or target_bases is None:
            raise ValueError(
                "Gapped intron placement needs both pinned sequence readers"
            )
        source = Interval(sequence, start, end, "+")
        src = _junction_sequence(source_bases, source)
        dest = _junction_sequence(target_bases, hit)
        if src.translate(None, b"ACGT") or dest.translate(None, b"ACGT"):
            return Placement(None, "uncalled sequence at splice junction")
        if src != dest:
            return Placement(None, "splice junction nucleotides differ")
        if not _called_interior(source_bases, source) or not _called_interior(
            target_bases, hit
        ):
            return Placement(None, "uncalled sequence inside intron")
        if self.forward._repeat_conflict(
            sequence, start, end, hit, source_bases, target_bases
        ):
            return Placement(None, "multiple splice junction placements in a repeat")
        if self.reverse._repeat_conflict(
            hit.sequence, hit.start, hit.end, back.interval, target_bases, source_bases
        ):
            return Placement(
                None, "reverse: multiple splice junction placements in a repeat"
            )
        return Placement(hit._replace(strand=self._strand(strand, hit.strand)), "")

    @staticmethod
    def _strand(strand, direction):
        return (
            {"+": "-", "-": "+", "unknown": "unknown"}[strand]
            if direction == "-"
            else strand
        )

    def _place_whole(self, sequence, start, end, strand):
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
        out_strand = self._strand(strand, hit.strand)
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
