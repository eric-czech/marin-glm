"""Cross-provider tile unions only for an exact reference and verifiable sequence lengths."""

import json, re
from collections import defaultdict
import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
from intervals import ROOT


def combine(db):
    db.execute(
        "update species set context=json_remove(context,'$.cross') where json_type(context,'$.cross') is not null"
    )
    groups = defaultdict(dict)
    for row in db.execute("""select e.taxid,feature_id,assembly_id,r.id,provider_id,category,path
                             from annotation_evidence e join releases r on r.id=e.release_id
                             join detail_assets a on a.release_id=r.id
                             where category!='Other' and assembly_id is not null"""):
        tax, feature, asm, rid, p, cat, path = row
        ent = groups[tax, feature, asm].setdefault(rid, (p, path, set()))
        ent[2].add(cat)
    for (tax, f, asm), entries in groups.items():
        sources = list(entries.values())
        if len({s[0] for s in sources}) < 2 or len(set.union(*(s[2] for s in sources))) < 2:
            continue
        if not re.fullmatch(r"GC[FA]_\d+\.\d+|hg\d+|mm\d+|bosTau\d+|canFam\d+", asm):
            continue
        result = union(asm, f, [s[1] for s in sources])
        if result is None:
            continue
        obj = json.loads(db.execute("select context from species where taxid=?", (tax,)).fetchone()[0])
        obj.setdefault("cross", {}).setdefault(f, []).append(
            {"assembly": asm, "releases": sorted(entries), "mix": result}
        )
        db.execute(
            "update species set context=? where taxid=?", (json.dumps(obj, separators=(",", ":")), tax)
        )


def union(asm, feature, paths):
    # Exact NCBI sequence.version tokens or UCSC chromosome aliases on the very
    # same build. Never combine different assemblies or guess an unknown length.
    batches = []
    lengths = {}
    seen = set()
    for path in paths:
        t = pq.read_table(ROOT / path, filters=[("feature", "=", feature)])
        t = t.filter(pc.invert(pc.starts_with(t["basis"], "O.")))
        d = pc.dictionary_encode(t["sequence"].combine_chunks())
        names = d.dictionary.to_pylist()
        if not asm.startswith(("GCF_", "GCA_")):
            names = [x.removeprefix("chr") if re.fullmatch("chr([0-9]+|X|Y)", x) else x for x in names]
        idx = d.indices.to_numpy()
        known = t["lower_bound"].to_numpy() == 0
        n = t["length"].to_numpy()
        for j, c in enumerate(names):
            seen.add(c)
            actual = np.unique(n[(idx == j) & known])
            if len(actual) > 1:
                return
            if len(actual):
                if c in lengths and lengths[c] != actual[0]:
                    return
                lengths[c] = actual[0]
        batches.append(
            (
                names,
                idx,
                t["start"].to_numpy(),
                t["end"].to_numpy(),
                pc.starts_with(t["basis"], "C.").to_numpy(),
            )
        )
    if seen - lengths.keys():
        return
    # Difference arrays for coverage, indexed by complete windows per sequence.
    sums = [0, 0, 0]
    for c, n in lengths.items():
        bins = int(n) // 2048
        delta = np.zeros((2, bins + 1), dtype=np.int64)
        for names, idx, starts, ends, is_c in batches:
            if c not in names:
                continue
            sel = idx == names.index(c)
            if np.any(ends[sel] > n):
                return
            k = is_c[sel].astype(int)
            np.add.at(delta, (k, np.minimum(starts[sel] // 2048, bins)), 1)
            np.add.at(delta, (k, np.minimum((ends[sel] - 1) // 2048 + 1, bins)), -1)
        predicted, curated = delta[:, :-1].cumsum(axis=1) > 0
        for i, m in enumerate([curated & ~predicted, curated & predicted, predicted & ~curated]):
            sums[i] += int(m.sum())
    return sums
