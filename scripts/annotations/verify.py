"""Recount the private Parquet inventory against the reviewed SQLite snapshot.

Run from the project root. No network access, working-copy edits or downloads.
"""

import argparse
import json
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project import connect, validate, sha, ROOT
from tier_counts import summarize


def check(args):
    base, path, digest, tiers, redirects, rows = args
    file = base / path
    if sha(file) != digest:
        raise ValueError(f"Changed asset {path}")
    counts = summarize(pq.read_table(file, use_threads=False), tiers, examples=False, redirects=redirects)
    # Ledger IDs are immutable. Stored decisions use today's explicit T4
    # names. Keep distinct historical groups at T4 separate for the recount.
    found = {}
    for f, levels in counts.items():
        for k, v in levels.items():
            why = {name.replace("open.", "exclude."): n for name, n in v["why"].items()}
            v["why"] = why
            found[f, int(k) or 4, tuple(sorted(why))] = v
    for row in rows:
        ctx = json.loads(row["context"])
        v = found.pop((row["feature_id"], row["tier_id"], tuple(sorted(ctx["why"]))))
        got = (
            v["records"],
            v["n"],
            v.get("t"),
            v.get("full"),
            *v.get("through", (None,) * 3),
            v["why"],
            bool(v.get("bound")),
        )
        want = (
            *(
                row[k]
                for k in (
                    "records",
                    "regions",
                    "windows",
                    "contexts",
                    "through_regions",
                    "through_windows",
                    "through_contexts",
                )
            ),
            ctx["why"],
            bool(ctx.get("bound")),
        )
        if got != want:
            raise ValueError(f"Incorrect summary in {path} for {row['feature_id']}: {got} vs {want}")
    if found:
        raise ValueError(f"Missing summaries in {path}")
    return len(rows)


def verify(db, jobs, base=ROOT):
    validate(db)
    tiers = dict(db.execute("select id,tier_id from annotation_decisions"))
    tiers.update({"open." + k[8:]: 0 for k in list(tiers) if k.startswith("exclude.")})
    tasks = []
    for path, rid, digest in db.execute(
        "select path,release_id,sha256 from detail_assets where release_id is not null and (path LIKE 'data/support/local/evidence/%' OR path LIKE 'data/support/local/annotations/%') order by bytes desc"
    ):
        rows = [dict(r) for r in db.execute("select * from annotation_evidence where release_id=?", (rid,))]
        meta = db.execute("select provenance from releases where id=?", (rid,)).fetchone()[0]
        tasks.append((base, path, digest, tiers, json.loads(meta).get("redirects", {}), rows))
    with ProcessPoolExecutor(jobs) as ex:
        total = sum(ex.map(check, tasks))
    print(f"Verified {total:,} summaries against {len(tasks):,} release assets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="Root of the checkout holding the private assets"
    )
    opt = parser.parse_args()
    if opt.db and not opt.db.is_file():
        parser.error("Missing database")
    verify(connect(opt.db), opt.jobs, opt.root)
