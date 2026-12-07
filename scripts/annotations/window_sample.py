"""Measure local interval unions for calibration. Never downloads files."""

import json
from collections import defaultdict

import numpy as np
import project
import pyarrow.parquet as pq
from annotations.data_windows import WIDTHS, count_windows
from annotations.tier_counts import unpack


def read_sources(assets, tiers):
    records, sizes, limits = {}, {}, {}
    for rid, path, digest, redirects in assets:
        path = project.ROOT / path
        if project.sha(path) != digest:
            raise ValueError(f"Asset mismatch {path}")
        d = unpack(pq.read_table(path, use_threads=False))
        reason, names = d["basis"]
        levels = [tiers[redirects.get(k, k).replace("open.", "exclude.")] for k in names]
        codes = np.array(levels)[reason]
        keep = codes < 4
        if not keep.any():
            continue
        seq, lo, hi, length, bound = (d[k][keep] for k in ("seq", "start", "end", "length", "lower"))
        n = len(d["names"])
        extent, actual = np.zeros(n, dtype=int), np.zeros(n, dtype=int)
        np.maximum.at(extent, seq, length)
        np.maximum.at(actual, seq[bound == 0], length[bound == 0])
        if np.any((actual[seq] != length) & (bound == 0)):
            raise ValueError(f"Inconsistent lengths {rid}")
        records[rid] = (d["names"], seq, lo, hi, codes[keep])
        sizes[rid] = dict(zip(d["names"], actual))
        limits[rid] = {s: l for s, l in zip(d["names"], extent) if l}
    return records, sizes, limits


def measure(rids, records, sizes, limits):
    length, actual = defaultdict(int), {}
    for r in rids:
        for name, n in limits[r].items():
            length[name] = max(length[name], n)
            if l := sizes[r][name]:
                if actual.get(name, l) != l:
                    return
                actual[name] = l
    # Without a sequence crosswalk, reject apparent unions of differently named contigs.
    if not any(len(limits[r]) == len(length) for r in rids):
        return
    if any(length[n] > l for n, l in actual.items()):
        return
    names = {k: i for i, k in enumerate(length)}
    parts = []
    for r in rids:
        sid, seq, lo, hi, code = records[r]
        ids = np.array([names.get(k, -1) for k in sid])
        parts.append((ids[seq], lo, hi, code))
    arrays = [np.concatenate(a) for a in zip(*parts)]
    result = count_windows(list(length.values()), *arrays)
    # The example counts are exact even if a contig length is a lower bound.
    # Such token counts are minima and are not used as measured token targets.
    known = np.array([k in actual for k in length])[arrays[0]]
    for k, y in result.items():
        if not y[WIDTHS[0]][0]:
            continue
        used = [r for r in rids if np.any(records[r][-1] <= k)]
        yield {
            "releases": used,
            "tier": k,
            "exact": bool(np.all(known[arrays[-1] <= k])),
            "counts": [y[w] for w in WIDTHS],
        }


def sample(db, path):
    sources = defaultdict(list)
    for t, a, rid, p, h, prov in db.execute("""
        SELECT r.ncbi_taxid,r.assembly_id,r.id,d.path,d.sha256,r.provenance
        FROM releases r JOIN detail_assets d ON r.id=d.release_id
        WHERE (d.path LIKE 'data/support/local/evidence/%' OR d.path LIKE 'data/support/local/annotations/%') AND EXISTS (SELECT 1 FROM annotation_evidence e WHERE e.release_id=r.id AND tier_id<=3)
        ORDER BY r.ncbi_taxid,r.id"""):
        sources[t, a].append((rid, p, h, json.loads(prov).get("redirects", {})))
    tiers = dict(db.execute("select id,tier_id from annotation_decisions"))
    with path.open("w") as out:
        for assets in sources.values():
            data = read_sources(assets, tiers)
            rids = list(data[0])
            batches = [[r] for r in rids]
            if len(rids) > 1:
                batches.append(rids)
            for batch in batches:
                for row in measure(batch, *data):
                    print(project.compact(row), file=out)


if __name__ == "__main__":
    sample(project.connect(), project.CACHE / "window-sample.jsonl")
