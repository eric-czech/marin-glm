"""Read minimap2 genome-to-genome PAF as source-to-target UCSC chains.

Query windows, when present, are slices on the forward source assembly. All
reported primary, secondary and supplementary alignments use the same geometry.
Minimap2 emits the cg operations in forward target order on either strand.
"""

import re
from itertools import pairwise

_OP = re.compile(r"([1-9][0-9]*)([=XMID])")


def _blocks(cigar, reverse):
    tokens = _OP.findall(cigar)
    if not tokens or "".join(n + op for n, op in tokens) != cigar:
        raise ValueError("Expected a genome alignment with a complete cg:Z CIGAR")
    # Return runs in forward source order. Consecutive matches and substitutions
    # form a single ungapped coordinate block.
    position = [0, 0]
    aligned = []
    for n, op in reversed(tokens) if reverse else tokens:
        length = int(n)
        a, b = position
        if op in "=XM":
            if aligned and (a, b) == (
                aligned[-1][0] + aligned[-1][2],
                aligned[-1][1] + aligned[-1][2],
            ):
                aligned[-1][2] += length
            else:
                aligned.append([a, b, length])
        position[0] += length if op != "D" else 0
        position[1] += length if op != "I" else 0
    if not aligned:
        raise ValueError("PAF record has no aligned bases")
    return aligned, position


def paf_chains(lines, source_sizes, target_sizes, query_windows=None):
    """Yield text records suitable for Chain, checking the source and target manifests.

    query_windows maps the PAF query name to (source sequence, start, end).
    Without it, query names and lengths must agree with whole source molecules.
    One input iterator must cover all competing alignments used in a placement.
    """
    for serial, line in enumerate(lines, 1):
        fields = line.rstrip("\r\n").split("\t")
        if len(fields) < 13:
            raise ValueError(f"Incomplete PAF record {serial}")
        query, qlen, qs, qe, strand, target, tlen, ts, te = fields[:9]
        qlen, qs, qe, tlen, ts, te = map(int, (qlen, qs, qe, tlen, ts, te))
        if query_windows is None:
            name, lo, hi = query, 0, qlen
        else:
            name, lo, hi = query_windows[query]
        if (
            name not in source_sizes
            or (query_windows is None and qlen != source_sizes[name])
            or not 0 <= lo < hi <= source_sizes[name]
            or hi - lo != qlen
            or target_sizes.get(target) != tlen
            or not 0 <= qs < qe <= qlen
            or not 0 <= ts < te <= tlen
            or strand not in ("+", "-")
        ):
            raise ValueError(
                f"PAF record {serial} disagrees with reference coordinates"
            )
        tags = [v[5:] for v in fields[12:] if v.startswith("cg:Z:")]
        if len(tags) != 1:
            raise ValueError(f"Expected one alignment CIGAR on PAF record {serial}")
        blocks, consumed = _blocks(tags[0], strand == "-")
        if consumed != [qe - qs, te - ts]:
            raise ValueError(f"CIGAR consumption disagrees with PAF record {serial}")
        source_offset = lo + qs
        target_offset = ts if strand == "+" else tlen - te
        first_a, first_b, _ = blocks[0]
        last_a, last_b, last_size = blocks[-1]
        yield (
            f"chain 0 {name} {source_sizes[name]} + {source_offset + first_a} "
            f"{source_offset + last_a + last_size} {target} {tlen} {strand} "
            f"{target_offset + first_b} {target_offset + last_b + last_size} {serial}"
        )
        for (a, b, size), (next_a, next_b, _) in pairwise(blocks):
            yield f"{size} {next_a - a - size} {next_b - b - size}"
        yield str(last_size)
