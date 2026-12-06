"""Counts for exact tiers and cumulative policies within one reference.

Sorting once per feature permits interval unions without enumerating bases or
treating multiple isoforms as independent regions.
"""

import numpy as np
import pyarrow.compute as pc


def unpack(table):
    def encode(v):
        x = pc.dictionary_encode(v)
        return x.indices.to_numpy(), x.dictionary.to_pylist()

    a = table["start"].combine_chunks()
    nested = hasattr(a, "offsets")
    if nested:
        record = pc.list_parent_indices(a).to_numpy()

        def values(k):
            v = table[k].combine_chunks()
            if not np.array_equal(a.offsets.to_numpy(), v.offsets.to_numpy()):
                raise ValueError("Inconsistent parallel list lengths")
            return v.values
    else:
        record = np.arange(len(a))

        def values(k):
            return table[k].combine_chunks()

    def metadata(k):
        codes, names = encode(table[k].combine_chunks())
        return codes[record], names

    size = table["length"].to_numpy()
    lower = table["lower_bound"].to_numpy()
    seq, names = metadata("sequence")
    length = size[record]
    # When exact sequence lengths are unavailable, use a common observed
    # extent on each sequence. All resulting tile counts are lower bounds.
    ext = np.zeros(len(names), dtype=np.int64)
    np.maximum.at(ext, seq, length)
    length = np.where(lower[record] > 0, ext[seq], length)
    return dict(
        seq=seq,
        names=names,
        strand=metadata("strand")[0],
        feature=encode(values("feature")),
        basis=encode(
            values("decision" if "decision" in table.column_names else "basis")
        ),
        start=values("start").to_numpy(),
        end=values("end").to_numpy(),
        length=length,
        lower=lower[record],
        record=record if nested else None,
    )


def summarize(t, tiers, examples=True, redirects=None):
    data = unpack(t)
    seq, sgn, start, end, length, bound, record = (
        data[k] for k in ("seq", "strand", "start", "end", "length", "lower", "record")
    )
    feature, features = data["feature"]
    basis, reasons = data["basis"]
    reasons = [(redirects or {}).get(r, r) for r in reasons]
    # Several historical decisions may now share one rule. Recode before
    # counting to avoid overwriting counts or duplicating a model.
    if len(reasons) != len(set(reasons)):
        ids = {r: i for i, r in enumerate(dict.fromkeys(reasons))}
        basis = np.array([ids[r] for r in reasons])[basis]
        reasons = list(ids)
    tier = np.array([tiers[r] or 0 for r in reasons], dtype=np.int8)[basis]
    invalid = (start < 0) | (end <= start) | (end > length)
    if np.any((tier > 0) & (tier < 4) & invalid):
        raise ValueError("Usable interval outside reference")

    def windows(i, width):
        if not len(i):
            return 0
        offset = seq[i].astype("int64") * (int(length[i].max()) // width + 2)
        a = offset + start[i] // width
        b = offset + np.minimum((end[i] - 1) // width + 1, length[i] // width)
        return int(
            np.maximum(
                b - np.maximum(a, np.r_[0, np.maximum.accumulate(b)[:-1]]), 0
            ).sum()
        )

    def distinct(i):
        i = i[~invalid[i]]
        if not i.size:
            return 0
        return 1 + int(
            np.count_nonzero(
                (np.diff(seq[i]) != 0)
                | (np.diff(start[i]) != 0)
                | (np.diff(end[i]) != 0)
                | (np.diff(sgn[i]) != 0)
            )
        )

    def numrecords(i):
        return int(len(np.unique(record[i]))) if record is not None else None

    out = {}
    for j, f in enumerate(features):
        a = np.flatnonzero(feature == j)
        a = a[np.lexsort((sgn[a], end[a], start[a], seq[a]))]
        vals = {}
        active = False
        for code in range(5):
            i = a[tier[a] == code]
            if not len(i):
                continue
            why = {}
            sample = {}
            for k in np.unique(basis[i]):
                indices = i[basis[i] == k]
                why[reasons[k]] = (
                    numrecords(indices) if record is not None else distinct(indices)
                )
                if examples and record is not None:
                    at = int(record[indices[0]])
                    sample[reasons[k]] = t["record_id"][at].as_py()
            v = dict(records=numrecords(i), n=distinct(i), why=why, examples=sample)
            if code in (1, 2, 3):
                thru = a[(tier[a] > 0) & (tier[a] <= code)] if active else i
                exact = (v["n"], windows(i, 2048), windows(i, 131072))
                union = (
                    (distinct(thru), windows(thru, 2048), windows(thru, 131072))
                    if active
                    else exact
                )
                v.update(
                    t=exact[1],
                    full=exact[2],
                    through=union,
                    bound=bool(np.any(bound[thru])),
                )
                active = True
            vals[str(code)] = v
        out[f] = vals
    return out
