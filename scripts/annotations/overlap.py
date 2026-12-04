"""Optional counts across providers on an identical, versioned reference.

A union measures coverage only. It never assigns a decision or changes the
primary, single-release counts. No liftovers or unverified chromosome aliases.
"""

from collections import defaultdict
import re
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from project import compact, ROOT
from tier_counts import unpack, summarize


def groups(db):
    keys = defaultdict(lambda: defaultdict(set))
    for r in db.execute("""select r.ncbi_taxid,r.assembly_id,e.feature_id,r.id,x.path
       from annotation_evidence e join releases r on r.id=e.release_id
       join detail_assets x on x.release_id=r.id where tier_id<=3 and windows>0
       and not coalesce(json_extract(e.context,'$.bound'),0)"""):
        t, a, f, rid, path = r
        if re.fullmatch(
            r"GC[AF]_\d+\.\d+|(?:hg|mm|rn|bosTau|susScr|canFam|rheMac|danRer|dm)\d+", a
        ):
            keys[t, a][f].add((rid, path))
    return [
        (key, {f: sorted(ds) for f, ds in feats.items() if len(ds) > 1})
        for key, feats in keys.items()
        if any(len(ds) > 1 for ds in feats.values())
    ]


def reference_union(job, tiers):
    (t, a), groups = job
    files = {path: rid for entries in groups.values() for rid, path in entries}
    frames = defaultdict(dict)
    for path, rid in files.items():
        table = pq.read_table(ROOT / path, use_threads=False)
        u = unpack(table)
        feat, fs = u["feature"]
        rule, rs = u["basis"]
        codes = np.asarray([tiers[k] or 0 for k in rs], np.int8)[rule]
        seq = u["seq"]
        strands = (
            table["strand"].combine_chunks().dictionary_encode().dictionary.to_pylist()
        )
        for f, ds in groups.items():
            if (rid, path) not in ds:
                continue
            keep = np.flatnonzero((feat == fs.index(f)) & (codes >= 1) & (codes <= 3))
            if np.any(u["lower"][keep]):
                continue
            nr = seq[keep]
            known = {u["names"][k] for k in np.unique(nr)}
            # Accept accession-based references and named UCSC chromosomes with
            # identical spelling only. Mixed namespaces cannot be safely added.
            if a.startswith(("GCF_", "GCA_")):
                if any(not re.fullmatch(r"[A-Z][A-Z_0-9]*\.\d+", c) for c in known):
                    continue
            elif any(not c.startswith("chr") for c in known):
                continue
            part = {k: u[k][keep] for k in ("start", "end", "length")}

            def decode(values, idx):
                return pa.array(values).take(pa.array(idx))

            part.update(
                lower_bound=u["lower"][keep].astype(np.int8),
                strand=decode(strands, u["strand"][keep]),
                sequence=decode(u["names"], nr),
                feature=pa.repeat(f, len(keep)),
                basis=decode(rs, rule[keep]),
            )
            frames[f][rid] = pa.table(part).cast(
                pa.schema(
                    [
                        (
                            k,
                            pa.int64()
                            if k in ("start", "end", "length", "lower_bound")
                            else pa.string(),
                        )
                        for k in part
                    ]
                )
            )
    out = {}
    for f, parts in frames.items():
        if len(parts) < 2:
            continue
        all_rows = pa.concat_tables(list(parts.values()))
        sizes = (
            all_rows.select(["sequence", "length"])
            .group_by("sequence")
            .aggregate([("length", "count_distinct")])
        )
        if max(sizes["length_count_distinct"].to_pylist()) != 1:
            continue
        tallies = summarize(all_rows, tiers)[f]
        out[f] = dict(
            assembly=a,
            releases=sorted(parts),
            through={n: d["through"] for n, d in tallies.items()},
        )
    return t, out


def combine(db):
    tiers = dict(db.execute("select id,tier_id from annotation_decisions"))
    result = defaultdict(lambda: defaultdict(list))
    for job in groups(db):
        tax, counts = reference_union(job, tiers)
        for f, values in counts.items():
            result[tax][f].append(values)
    db.execute(
        "update species set context=json_remove(context,'$.cross') where reviewed"
    )
    db.executemany(
        "update species set context=json_set(context,'$.cross',json(?)) where ncbi_taxid=?",
        ((compact(v), t) for t, v in result.items()),
    )
