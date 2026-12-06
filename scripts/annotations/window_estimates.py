"""Estimate per-species positive-window unions from the frozen provider inventory."""

import json
import sys
from collections import defaultdict

import numpy as np
import project
from annotations.data_windows import WIDTHS

PARTS = ("ID", "OD", "outside", "unmapped")
GROUPS = ("animals", "green-plants", "fungi", "other-eukaryotes", "bacteria", "archaea", "viruses")
KINDS = {"cds": 0, "intron": 1, "5utr": 2, "3utr": 2, "promoter": 3, "enhancer": 3, "silencer": 3}
# Primary chromosome aliases only. The counts never sum alternative builds.
ALIASES = {
    9606: ["GCF_000001405.40", "GCA_000001405.29", "GRCh38", "hg38"],
    10090: ["GCF_000001635.27", "GCA_000001635.9", "GRCm39", "mm39"],
}


def canonical(db):
    """Link explicit local aliases and paired GCA/GCF IDs with matching build names."""
    names = defaultdict(dict)
    for t, a, name in db.execute("select ncbi_taxid,id,name from assemblies"):
        names[t][a] = name
    pairs = defaultdict(list)
    for t, a, b in db.execute("""select ncbi_taxid,assembly_id,json_extract(provenance,'$.assembly_alias')
            from releases where json_type(provenance,'$.assembly_alias')='text'"""):
        pairs[t].append((a, b))
    result = {}
    for t, assemblies in names.items():
        parent = {a: a for a in assemblies}

        def root(a, parent=parent):
            while parent[a] != a:
                a = parent[a]
            return a

        def link(a, b, parent=parent, root=root):
            if a not in parent or b not in parent:
                return
            x, y = sorted(
                [root(a), root(b)], key=lambda r: (not r.startswith("GCF_"), not r.startswith("GCA_"), r)
            )
            parent[y] = x

        by_name = defaultdict(list)
        for a, name in assemblies.items():
            if name:
                by_name[name].append(a)
        for name, ids in by_name.items():
            gc = [a for a in ids if a.startswith(("GCA_", "GCF_"))]
            if len(gc) == 2 and gc[0][:3] != gc[1][:3] and gc[0][4:13] == gc[1][4:13]:
                link(*gc)
            if len({root(a) for a in ids if a != name}) == 1:
                link(name, next(a for a in ids if a != name))
        for a, b in pairs[t]:
            link(a, b)
        for b in ALIASES.get(t, []):
            link(ALIASES[t][0], b)
        result[t] = {a: root(a) for a in parent}
    return result


class Inventory:
    def __init__(self, db):
        self.species = {
            t: (clade, group, role or ("outside" if placed else "unmapped"))
            for t, clade, group, role, placed in db.execute("""
           SELECT s.ncbi_taxid,s.clade_id,b.id,h.role,s.timetree_match
           FROM primary_species p JOIN species s USING(ncbi_taxid)
           JOIN branch_clades c ON s.clade_id=c.clade_id JOIN branches b ON c.branch_id=b.id
           LEFT JOIN holdouts h ON h.ncbi_taxid=s.ncbi_taxid
           WHERE b.parent_id='eukaryotes' OR (b.parent_id IS NULL AND b.id!='eukaryotes')""")
        }
        self.refs = defaultdict(lambda: defaultdict(list))
        self.taxa = {}
        self.calls = defaultdict(dict)
        self.providers = {}
        names = canonical(db)
        for r, t, a, p in db.execute(
            "select id,ncbi_taxid,assembly_id,provider_id from releases order by id"
        ):
            if t in self.species and a is not None:
                self.taxa[r] = t
                self.providers[r] = p
                self.refs[t][names[t][a]].append(r)
        for r, f, k, n, w, c in db.execute("""SELECT release_id, feature_id,tier_id,through_regions,
                through_windows,through_contexts FROM annotation_evidence
                WHERE tier_id<=3 AND regions>0 ORDER BY tier_id"""):
            # Each row's cumulative count already includes stronger tiers.
            for i in range(k, 4):
                self.calls[r, i][f] = (n, w, c)

    def included(self, refs, k):
        return tuple(r for r in refs if self.calls.get((r, k)))

    def features(self, refs, k):
        return set().union(*(self.calls.get((r, k), {}) for r in refs))


def profile(inv, refs, k, t):
    """Use complete hits at 2,048/131,072 bp as predictors, never add their counts."""
    _, group, _ = inv.species[t]
    cells = defaultdict(set)
    for r in refs:
        for f, v in inv.calls[r, k].items():
            cells[f].add(v)
    rows = [v for s in cells.values() for v in s]
    n, w, c = map(max, zip(*rows))
    # 64 short tiles fit in a complete context, 63 in any partial tail.
    # Excess hits therefore force additional positive contigs.
    tails = [max(0, (u - 64 * v + 62) // 63) for _, u, v in rows]
    large = max(1, max(v + p for (_, _, v), p in zip(rows, tails)))
    small = max(large, (w + 3) // 4)
    million = max((large + 7) // 8, max(tails))
    lo_tokens = max(1, 2048 * w, 131072 * c)
    floor = [small, max(1, 2048 * w, c * 8192), large, lo_tokens, million, lo_tokens]
    # Summary of coverage by type and relative amount of repeated evidence.
    # Identical count profiles cannot inflate breadth or source multiplicity.
    span = lambda row: max(row[1], row[2], 1)
    by_type = [0] * 5
    repeats = 0
    for f, s in cells.items():
        size = max(map(span, s))
        by_type[KINDS.get(f, 4)] += size
        repeats += sum(map(span, s)) - size
    scale = max(w, c, 1)
    log = np.log1p
    x = [
        0.45 * log(scale),
        0.8 * np.log((n + 1) / (w + 1)),
        1.2 * np.log((64 * c + 1) / (w + 1)),
        0.65 * log(repeats / scale),
        *(1.7 * log(z / scale) for z in by_type),
        *(1.15 * (g == group) for g in GROUPS),
    ]
    return x, floor


def compile_sample(inv, path):
    measured = {}
    training = []
    seen = set()
    for row in map(json.loads, path.open()):
        refs = tuple(sorted(row["releases"]))
        k = row["tier"]
        if inv.included(refs, k) != refs:
            raise ValueError(refs)
        t = inv.taxa[refs[0]]
        x, base = profile(inv, refs, k, t)
        y = np.array(row["counts"]).ravel()
        exact = row["exact"]
        if np.any(y < base):
            raise ValueError((refs, k, y, base))
        measured[refs, k] = (y, exact)
        key = (t, tuple(x), tuple(y), exact)
        if key not in seen:
            training.append((t, inv.species[t][0], x, base, y, exact, len(refs)))
            seen.add(key)
    return measured, training


def regress(sample, X, base, k=16):
    """Distance-weighted mean of measured multiples of the complete-tile minima."""
    from scipy.spatial import cKDTree

    output = np.zeros_like(base, dtype=float)
    # A lower-bound contig length still gives an exact number of positive tiles.
    for j in (0, 1):
        tr = [v for v in sample if not j or v[5]]
        tree = cKDTree([v[2] for v in tr])
        anchor = np.maximum([v[3] for v in tr], [1, 2048] * 3)
        ratio = np.array([v[4][j::2] for v in tr]) / anchor[:, j::2]
        for first in range(0, len(X), 8192):
            chunk = slice(first, first + 8192)
            d, neighbors = tree.query(X[chunk], k=k, workers=3)
            w = 1 / (0.01 + d * d)
            factors = (ratio[neighbors] * w[:, :, None]).sum(axis=1) / w.sum(axis=1)[:, None]
            output[chunk, j::2] = factors * np.maximum(base[chunk, j::2], 2048 if j else 1)
    return np.maximum(output, base)


def consistent(values):
    """Wider windows cover at least as many bases, with no more examples."""
    a = values.copy()
    for i in (1, 2):
        a[:, 2 * i + 1] = np.maximum(a[:, 2 * i + 1], a[:, 2 * i - 1])
    for i in (2, 1, 0):
        a[:, 2 * i] = np.maximum(a[:, 2 * i], a[:, 2 * i + 1] / WIDTHS[i])
        if i:
            a[:, 2 * i - 2] = np.maximum(a[:, 2 * i - 2], a[:, 2 * i])
    for i in (1, 2):
        a[:, 2 * i] = np.maximum(a[:, 2 * i], a[:, 2 * i - 2] * WIDTHS[i - 1] / WIDTHS[i])
    return a


def validate(tr):
    folds = {name: i % 8 for i, name in enumerate(sorted({a[1] for a in tr}))}
    predictions, targets, meta = [], [], []
    for i in range(8):
        test = [s for s in tr if folds[s[1]] == i]
        train = [s for s in tr if folds[s[1]] != i]
        X = np.array([v[2] for v in test])
        base = np.array([v[3] for v in test])
        predictions.extend(consistent(regress(train, X, base)))
        targets.extend([v[4] for v in test])
        meta.extend([(v[0], v[5], v[6]) for v in test])
    np.savez_compressed(
        project.CACHE / "volume-validation.npz", observed=targets, predicted=predictions, meta=meta
    )


def estimates(inv, measured, tr, k=16):
    keys, X, lo = [], [], []
    for t, assemblies in inv.refs.items():
        broad = 2 if inv.species[t][-1] in ("ID", "OD") else 3
        for assembly, all_refs in assemblies.items():
            for level in (broad - 1, broad):
                refs = inv.included(all_refs, level)
                if not refs:
                    continue
                x, b = profile(inv, refs, level, t)
                X.append(x)
                lo.append(b)
                keys.append((t, assembly, level, refs))
    lo = np.array(lo)
    estimate = consistent(regress(tr, np.array(X), lo, k=k))
    known = np.zeros(len(keys), dtype=int)
    batches = defaultdict(list)
    for (sources, level), entry in measured.items():
        batches[inv.taxa[sources[0]], level].append((set(sources), entry))
    for i, (t, a, level, refs) in enumerate(keys):
        if inv.species[t][1] == "viruses":
            # No local viral calibration. Dense, single-contig approximation:
            # assume half of one short tile beyond the measured base count.
            bases = lo[i, 3] + 1024
            estimate[i] = [z for width in WIDTHS for z in ((bases + width - 1) // width, bases)]
        members = set(refs)
        exact = None
        for subset, entry in batches.get((t, level), ()):
            if subset <= members:
                y, complete = entry
                lo[i] = np.maximum(lo[i], y)
                if subset == members:
                    exact = entry
        estimate[i] = np.maximum(lo[i], estimate[i])
        if exact:
            y, complete = exact
            known[i] = 2 if complete else 1
            estimate[i, ::2] = y[::2]
            if complete:
                estimate[i, 1::2] = y[1::2]
            else:
                estimate[i, 1::2] = np.minimum(y[::2] * WIDTHS, estimate[i, 1::2])
    estimate = consistent(estimate)
    # A stricter subset cannot be larger than its parent. Preserve exact counts.
    for i in range(len(keys) - 1):
        if keys[i][:2] != keys[i + 1][:2]:
            continue
        for j in (0, 1):
            strict = estimate[i, j::2]
            broad = estimate[i + 1, j::2]
            if known[i + 1] > j:
                np.minimum(strict, broad, out=strict)
            else:
                np.maximum(broad, strict, out=broad)
    estimate = consistent(estimate)
    np.savez_compressed(
        project.CACHE / f"volume-k{k}.npz",
        taxid=[v[0] for v in keys],
        assembly=[v[1] for v in keys],
        tier=[v[2] for v in keys],
        estimate=estimate,
        minimum=lo,
        known=known,
    )


def run():
    db = project.connect()
    inv = Inventory(db)
    measured, tr = compile_sample(inv, project.CACHE / "window-sample.jsonl")
    print(len(tr), "profiles from", len({v[0] for v in tr}), "species", flush=True)
    validate(tr)
    for k in map(int, sys.argv[1:] or ["16"]):
        estimates(inv, measured, tr, k)


if __name__ == "__main__":
    run()
