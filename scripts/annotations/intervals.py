"""Local Parquet interval store. Summaries count distinct intervals and complete tiles."""

import hashlib
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "data/support/local/annotations"
CACHE = ROOT / "data/support/cache"
FIELDS = ["sequence", "length", "lower_bound", "feature", "start", "end", "strand", "basis"]
TYPES = dict(
    zip(
        FIELDS,
        [pa.string(), pa.int64(), pa.int8(), pa.string(), pa.int64(), pa.int64(), pa.string(), pa.string()],
    )
)


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def normalize(table):
    """Exclude gaps too short to trust as introns. Preserve other exclusion reasons."""
    size = pc.subtract(table["end"], table["start"])
    short = pc.and_(pc.greater(size, 0), pc.less_equal(size, 5))
    candidate = pc.and_(pc.equal(table["feature"], "intron"), short)
    basis = table["basis"]
    mask = pc.and_(candidate, pc.invert(pc.starts_with(basis, "O.")))
    if not pc.any(mask).as_py():
        return table
    basis = pc.if_else(mask, "O.microgap", basis)
    return table.set_column(table.schema.get_field_index("basis"), "basis", basis)


def load_tsv(path):
    table = csv.read_csv(
        path,
        read_options=csv.ReadOptions(column_names=FIELDS, use_threads=False),
        parse_options=csv.ParseOptions(delimiter="\t", quote_char=False),
        convert_options=csv.ConvertOptions(column_types=TYPES, strings_can_be_null=False),
    )
    return normalize(table)


def counts(table):
    """Count tile unions via a sweep on sorted half-open spans, without materializing bases."""

    def codes(field):
        x = pc.dictionary_encode(table[field].combine_chunks())
        return x.indices.to_numpy(), x.dictionary.to_pylist()

    seq, _ = codes("sequence")
    fields, features = codes("feature")
    strand, _ = codes("strand")
    reasons, bases = codes("basis")
    cats = np.array([r[0] for r in bases])[reasons]
    start, end, length, bound = (table[k].to_numpy() for k in ("start", "end", "length", "lower_bound"))
    if np.any((cats != "O") & ((start < 0) | (end <= start) | (end > length))):
        raise ValueError("invalid usable coordinates")
    summary = {}
    for j, feature in enumerate(features):
        idx = np.flatnonzero(fields == j)
        idx = idx[np.lexsort((strand[idx], end[idx], start[idx], seq[idx]))]

        def regions(i):
            return (
                int(
                    1
                    + np.count_nonzero(
                        (np.diff(seq[i]) != 0)
                        | (np.diff(start[i]) != 0)
                        | (np.diff(end[i]) != 0)
                        | (np.diff(strand[i]) != 0)
                    )
                )
                if i.size
                else 0
            )

        def tiles(i, size):
            if not i.size:
                return 0
            offset = seq[i].astype("int64") * (int(length[i].max()) // size + 1)
            lo = offset + start[i] // size
            hi = offset + np.minimum((end[i] - 1) // size + 1, length[i] // size)
            previous = np.maximum.accumulate(hi)
            return int(np.maximum(0, hi - np.maximum(lo, np.r_[0, previous[:-1]])).sum())

        sets = {}
        for cat in "CPO":
            i = idx[cats[idx] == cat]
            if not i.size:
                continue
            why = {bases[n]: regions(i[reasons[i] == n]) for n in np.unique(reasons[i])}
            sets[cat] = dict(n=regions(i), why=why)
            if cat != "O":
                sets[cat].update(t=tiles(i, 2048), full=tiles(i, 131072), bound=bool(bound[i].any()))
        if "C" in sets or "P" in sets:
            c, p = [sets.get(cat, {}).get("t", 0) for cat in "CP"]
            intersection = c + p - tiles(idx[cats[idx] != "O"], 2048) if c and p else 0
            sets["overlap"] = [c - intersection, intersection, p - intersection]
        summary[feature] = sets
    return summary


def save(table, filename):
    out = LOCAL / filename
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        table,
        out,
        compression="zstd",
        use_dictionary=["sequence", "length", "feature", "strand", "basis"],
        column_encoding={"start": "DELTA_BINARY_PACKED", "end": "DELTA_BINARY_PACKED"},
    )
    return dict(path=out.relative_to(ROOT).as_posix(), sha256=digest(out), size=out.stat().st_size)


def rows_table(rows):
    table = pa.Table.from_arrays(
        [pa.array(c, type=t) for c, t in zip(zip(*rows), TYPES.values())], names=FIELDS
    )
    return normalize(table)
