"""Append assessed releases to a working copy. Classification precedes counting.

No default tier is inferred from a provider, a method prefix or a missing
match. Records use registered, immutable decision IDs. Never update in place.
"""

from project import compact, put, ROOT, sha


def insert_evidence(db, release, counts, rules=None):
    if rules is None:
        rules = dict(db.execute("select id,tier_id from annotation_decisions"))
    if not counts:
        raise ValueError("A release requires at least one documented assessment")
    for feature, groups in counts.items():
        for key, v in groups.items():
            tier = int(key) or 4
            why = v["why"]
            if not why or any(k not in rules or rules[k] != tier for k in why):
                raise ValueError("Unregistered or conflicting decision")
            if tier <= 3 and (not release.get("assembly_id") or not v.get("n")):
                raise ValueError("Positive evidence requires reference-linked coordinates")
            first = max(why, key=lambda k: why[k] or 0)
            via = v.get("through") or (None, None, None)
            ctx = {
                k: v[k]
                for k in (
                    "why",
                    "examples",
                    "bound",
                    "unit",
                    "method",
                    "note",
                    "reported",
                )
                if v.get(k) or (k == "reported" and v.get(k) == 0)
            }
            put(
                db,
                "annotation_evidence",
                dict(
                    ncbi_taxid=release["ncbi_taxid"],
                    release_id=release["id"],
                    feature_id=feature,
                    tier_id=tier,
                    decision_id=first,
                    records=v.get("records"),
                    regions=v.get("n"),
                    windows=v.get("t"),
                    contexts=v.get("full"),
                    through_regions=via[0],
                    through_windows=via[1],
                    through_contexts=via[2],
                    context=compact(ctx),
                ),
            )


def append_release(db, release, path):
    """Add a reviewed local ledger atomically. The caller refreshes distances before publication."""
    from pathlib import Path
    import pyarrow.parquet as pq
    from annotations.tier_counts import summarize

    path = (ROOT / Path(path)).resolve(strict=True)
    path.relative_to(ROOT / "data/support/local")
    rules = dict(db.execute("select id,tier_id from annotation_decisions"))
    counts = summarize(pq.read_table(path), rules)
    import json

    scopes = {k: json.loads(v) for k, v in db.execute("select id,scope from annotation_decisions")}
    for feature, groups in counts.items():
        for v in groups.values():
            if any(feature not in scopes[r].get(release["provider_id"], []) for r in v["why"]):
                raise ValueError("Rule outside reviewed provider and feature scope")
    if not release.get("provenance") or not release.get("assembly_id"):
        raise ValueError("A local ledger requires provenance and a coordinate reference")
    db.execute("SAVEPOINT ingest_release")
    try:
        put(db, "releases", release)
        insert_evidence(db, release, counts)
        put(
            db,
            "detail_assets",
            dict(
                path=path.relative_to(ROOT).as_posix(),
                sha256=sha(path),
                bytes=path.stat().st_size,
                release_id=release["id"],
                access="local",
            ),
        )
    except Exception:
        db.execute("ROLLBACK TO ingest_release")
        raise
    finally:
        db.execute("RELEASE ingest_release")
