"""Read original minimap2 PAF and NCBI Remap ASMASM alignments in source order.

Ordinary UCSC blocks store the two gap lengths but lose their order. Emit an
additional comment for compound or terminal gaps when the original edit script
supplies this information. The Chain reader uses it only for repeat ambiguity.
"""

import re

_OP = re.compile(r"([1-9][0-9]*)([=XMID])")
_GFF_OP = re.compile(r"([MID])([1-9][0-9]*)")


def _ordered_chain(name, size, qs, qe, target, tlen, ts, te, strand, ident, ops):
    """ops run in increasing source order; ts and te use forward target coordinates."""
    if strand not in ("+", "-") or not (0 <= qs < qe <= size and 0 <= ts < te <= tlen):
        raise ValueError(f"Alignment {ident} disagrees with reference coordinates")
    a, b = qs, ts if strand == "+" else tlen - te
    target_end = te if strand == "+" else tlen - ts
    blocks = []
    leading = []
    gaps = leading
    # Each block holds its starting offsets, length, and the following ordered edits.
    for count, op in ops:
        n = int(count)
        if op in "=XM":
            if blocks and not gaps:
                blocks[-1][2] += n
            else:
                gaps = []
                blocks.append([a, b, n, gaps])
        elif gaps and gaps[-1][1] == op:
            gaps[-1] = (gaps[-1][0] + n, op)
        else:
            gaps.append((n, op))
        a += n if op != "D" else 0
        b += n if op != "I" else 0
    if not blocks or (a, b) != (qe, target_end):
        raise ValueError(f"Edit operations disagree with alignment {ident}")
    first_a, first_b, _, _ = blocks[0]
    last_a, last_b, last_size, _ = blocks[-1]
    yield (
        f"chain 0 {name} {size} + {first_a} {last_a + last_size} {target} {tlen} "
        f"{strand} {first_b} {last_b + last_size} {ident}"
    )
    if leading:
        yield "#gap-before " + "".join(f"{n}{op}" for n, op in leading)
    for index, (a, b, width, after) in enumerate(blocks):
        terminal = index == len(blocks) - 1
        if after and (terminal or len(after) > 1):
            yield "#gap-after " + "".join(f"{n}{op}" for n, op in after)
        if terminal:
            yield str(width)
        else:
            next_a, next_b, _, _ = blocks[index + 1]
            yield f"{width} {next_a - a - width} {next_b - b - width}"


def paf_chains(lines, source_sizes, target_sizes, query_windows=None, *, first_id=1):
    """Read all PAF paths, including secondary paths. Query windows use forward source coordinates."""
    for serial, line in enumerate(lines, first_id):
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
        ):
            raise ValueError(
                f"PAF record {serial} disagrees with reference coordinates"
            )
        tags = [v[5:] for v in fields[12:] if v.startswith("cg:Z:")]
        if len(tags) != 1:
            raise ValueError(f"Expected one alignment CIGAR on PAF record {serial}")
        ops = _OP.findall(tags[0])
        if not ops or "".join(n + op for n, op in ops) != tags[0]:
            raise ValueError(f"Invalid alignment CIGAR on PAF record {serial}")
        # Minimap2 writes operations in target-forward order on either strand.
        yield from _ordered_chain(
            name,
            source_sizes[name],
            lo + qs,
            lo + qe,
            target,
            tlen,
            ts,
            te,
            strand,
            serial,
            ops if strand == "+" else reversed(ops),
        )


def remap_chains(lines, source_sizes, target_sizes, *, first_id=1):
    """Read NCBI ASMASM GFF3. Its Target attribute names the source molecule.

    GFF coordinates are one-based inclusive. The edit script starts at the
    oriented start of each molecule; reverse it when the source strand is '-'.
    """
    for serial, line in enumerate(lines, first_id):
        if line.startswith("#") or not line.strip():
            continue
        fields = line.rstrip("\r\n").split("\t")
        if len(fields) != 9 or fields[6] not in ("+", "-"):
            raise ValueError(f"Invalid NCBI alignment at line {serial}")
        attr = dict(v.split("=", 1) for v in fields[8].split(";") if v)
        parts = attr.get("Target", "").split()
        if len(parts) != 4 or parts[3] not in ("+", "-"):
            raise ValueError(f"Expected stranded Target in NCBI alignment {serial}")
        name, lo, hi, side = parts
        qs, qe = int(lo) - 1, int(hi)
        target = fields[0]
        if name not in source_sizes or target not in target_sizes:
            raise ValueError(f"Unknown NCBI alignment sequence at line {serial}")
        words = attr.get("Gap", f"M{qe - qs}").split()
        ops = []
        for word in words:
            match = _GFF_OP.fullmatch(word)
            if not match:
                raise ValueError(f"Invalid NCBI alignment edit at line {serial}")
            op, count = match.groups()
            ops.append((count, op))
        yield from _ordered_chain(
            name,
            source_sizes[name],
            qs,
            qe,
            target,
            target_sizes[target],
            int(fields[3]) - 1,
            int(fields[4]),
            "+" if side == fields[6] else "-",
            serial,
            ops if side == "+" else reversed(ops),
        )
