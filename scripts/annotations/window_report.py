"""Summarize local window estimates at the four Taxonomy partitions."""

from collections import defaultdict

import numpy as np
import project
from annotations.window_estimates import PARTS, WIDTHS, Inventory


def references(inv, d):
    indices = defaultdict(lambda: defaultdict(dict))
    for i, (t, a, k) in enumerate(zip(d["taxid"], d["assembly"], d["tier"])):
        indices[int(t)][str(a)][int(k)] = i
    rows = []
    for t, assemblies in indices.items():
        part = inv.species[t][-1]
        broad = 2 if part in ("ID", "OD") else 3
        features = {a: {k: inv.features(inv.refs[t][a], k) for k in (broad - 1, broad)} for a in assemblies}

        def rank(a, features=features, broad=broad):
            f = features[a]
            return (bool(f[broad - 1]), len(f[broad]), len(f[broad - 1]), a.startswith("GCF_"), a)

        best = max(assemblies, key=rank)
        # Sensitivity scenario: remove the requirement that the same reference
        # retain positives at the strict cutoff. Still one build per species.
        wide = max(assemblies, key=lambda a: rank(a)[1:])
        # Deliberately volume-favoring alternative, fixed across widths.
        biggest = max(assemblies, key=lambda a: (d["minimum"][assemblies[a][broad], 3], rank(a)))
        for k, i in assemblies[best].items():
            all_features = set().union(*(f[k] for f in features.values()))
            rows.append(
                (
                    t,
                    part,
                    k,
                    i,
                    assemblies[wide].get(k, -1),
                    assemblies[biggest].get(k, -1),
                    len(all_features - features[best][k]),
                    len(all_features),
                    len(assemblies),
                )
            )
    return np.array(
        rows,
        dtype=[
            ("taxid", "int64"),
            ("part", "U8"),
            ("tier", "int64"),
            ("i", "int64"),
            ("wide", "int64"),
            ("biggest", "int64"),
            ("missing", "int64"),
            ("classes", "int64"),
            ("refs", "int64"),
        ],
    )


def apply_checks(d, checks):
    """Apply exact spot counts, measured subsets and physical assembly limits.

    An assembly of S sequences can have at most S short terminal windows.
    The primary chromosome lists bound the number of missing bases more tightly.
    """
    est = d["estimate"]
    floor = d["minimum"]
    known = d["known"]
    width = np.array(WIDTHS)
    direct = {r["species"]: r for r in checks["direct"]["results"]}
    limits = np.full((len(est), 3), np.inf)
    for i, (t, a, k) in enumerate(zip(d["taxid"], d["assembly"], d["tier"])):
        if t in direct and a == direct[t]["assembly"]:
            by_width = direct[t]["volumes"]["Union"][str(k)]
            est[i] = floor[i] = np.ravel([by_width[str(w)] for w in width])
            known[i] = 2
        if a in checks["primary"]:
            record = checks["primary"][a]
            observed = np.ravel([record["counts"][str(k)][str(w)] for w in width])
            floor[i] = np.maximum(floor[i], observed)
            cap = np.array(record["ceiling"])
            limits[i] = cap[:, 0] * width - cap[:, 1]
            genome = cap[0, 1]
        elif a in checks["sizes"]:
            genome, scaffolds = checks["sizes"][a]
            limits[i] = scaffolds * (width - 1)
        else:
            continue
        assert np.all(floor[i, 1::2] <= genome)
        est[i] = np.maximum(floor[i], est[i])
        est[i, 1::2] = np.minimum(genome, est[i, 1::2])
        # Include measured windows even when the model underestimated their tokens.
        est[i, 1::2] = np.maximum(est[i, 1::2], floor[i, ::2] * width - limits[i])
        est[i, ::2] = np.minimum(est[i, ::2], (est[i, 1::2] + limits[i]) / width)
    # Positive windows at the strict cutoff are a subset at the broad cutoff.
    # Expanding the grid or relaxing a cutoff cannot decrease the total
    # unfilled space in positive short windows. Never change observed counts.
    strict = np.where((d["taxid"][1:] == d["taxid"][:-1]) & (d["assembly"][1:] == d["assembly"][:-1]))[0]
    broad = strict + 1
    from annotations.window_estimates import consistent

    for _ in range(4):
        est = consistent(est)
        gaps = est[:, ::2] * width - est[:, 1::2]
        # If only example identities are known, reduce inferred padding at
        # shorter widths instead of changing the measured number of windows.
        observed = known == 1
        gaps[observed] = np.minimum.accumulate(gaps[observed, ::-1], axis=1)[:, ::-1]
        est[observed, 1::2] = est[observed, ::2] * width - gaps[observed]
        for j in (1, 2):
            gap = np.maximum(0, gaps[:, j - 1] - gaps[:, j])
            est[:, 2 * j] += np.where(known == 0, gap / width[j], 0)
        deficit = (est[broad, 1::2] - est[strict, 1::2]) / width - (est[broad, ::2] - est[strict, ::2])
        # For observed example counts with unknown lengths, constrain tokens.
        inferred = known[broad] == 0
        est[broad[inferred], ::2] += np.maximum(deficit[inferred], 0)
        for idx in np.flatnonzero((known[broad] == 1) & (deficit > 0).any(axis=1)):
            b = broad[idx]
            est[b, 1::2] = np.maximum(floor[b, 1::2], est[b, 1::2] - width * np.maximum(deficit[idx], 0))
        observed = strict[(known[strict] == 1) & (known[broad] == 1)]
        est[observed, 1::2] = np.maximum(
            est[observed, 1::2],
            est[observed + 1, 1::2] - width * (est[observed + 1, ::2] - est[observed, ::2]),
        )
        est[broad] = np.maximum(est[broad], est[strict])
    est = consistent(est)
    # Equal measured example sets at both cutoffs have equal token totals.
    ix = strict[(known[strict] == 1) & (known[broad] == 1)]
    est[ix, 1::2] = np.maximum(est[ix, 1::2], est[ix + 1, 1::2] - width * (est[ix + 1, ::2] - est[ix, ::2]))
    d["estimate"] = est
    assert np.all(est >= floor - 0.01)
    assert np.allclose(est[known == 2], floor[known == 2])
    assert np.allclose(est[known != 0, ::2], floor[known != 0, ::2])
    assert np.all(est[broad] >= est[strict] - 0.01)
    assert np.all(np.diff(est[:, ::2], axis=1) <= 0.01)
    assert np.all(np.diff(est[:, 1::2], axis=1) >= -0.01)
    assert np.all(est[:, 1::2] <= width * est[:, ::2] + 0.01)


def numbers(a):
    return {str(w): [round(z) for z in row] for w, row in zip(WIDTHS, a.reshape(3, 2))}


def report(d, rows):
    est = np.vstack([d["estimate"], np.zeros(6)])
    out = {}
    for part in PARTS:
        out[part] = {}
        for k in [1, 2] if part in ("ID", "OD") else [2, 3]:
            g = rows[(rows["part"] == part) & (rows["tier"] == k)]
            known = d["known"][g["i"]]
            out[part][str(k)] = {
                "species": len(g),
                "missing": int((g["missing"] > 0).sum()),
                "measured_windows": int((known >= 1).sum()),
                "measured_tokens": int((known == 2).sum()),
                "counts": numbers(est[g["i"]].sum(axis=0)),
                "floor": numbers(d["minimum"][g["i"]].sum(axis=0)),
                "measured": numbers(est[g["i"][known == 2]].sum(axis=0)),
                "breadth": numbers(est[g["wide"]].sum(axis=0)),
                "volume": numbers(est[g["biggest"]].sum(axis=0)),
            }
    return out


def run():
    db = project.connect()
    inv = Inventory(db)
    d = dict(np.load(project.CACHE / "volume-k16.npz"))
    rows = references(inv, d)
    np.savez_compressed(project.CACHE / "volume-references.npz", rows=rows)
    checks = project.config(db, "window_checks")
    for r in checks["direct"]["results"]:
        refs = inv.refs[r["species"]][r["assembly"]]
        assert set(inv.included(refs, 2)) == set(r["releases"])
    apply_checks(d, checks)
    # Compact decision record for local inspection, one row per species and cutoff.
    import pyarrow as pa
    import pyarrow.parquet as pq

    ii = rows["i"]
    table = {
        "ncbi_taxid": rows["taxid"],
        "assembly": d["assembly"][ii],
        "cutoff": rows["tier"],
        "partition": rows["part"],
        "other_reference_only_classes": rows["missing"],
        "counted_windows": d["known"][ii] > 0,
        "counted_tokens": d["known"][ii] == 2,
    }
    for j, width in enumerate(WIDTHS):
        table[f"examples_{width}"] = d["estimate"][ii, 2 * j]
        table[f"tokens_{width}"] = d["estimate"][ii, 2 * j + 1]
    pq.write_table(
        pa.table(table), project.ROOT / "data/support/local/window-estimates.parquet", compression="zstd"
    )
    data = report(d, rows)
    project.write(project.CACHE / "window_counts.json", data)


if __name__ == "__main__":
    run()
