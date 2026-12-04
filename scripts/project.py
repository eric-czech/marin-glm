"""Read the reviewed snapshot. No collector or network access is part of a site build."""

import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE = DATA / "support/cache"
RESEARCH = DATA / "support/research"
SITE = DATA / "support/site"
SNAPSHOT = DATA / "project.sqlite.gz"
WORKING = DATA / "project.sqlite"


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def load(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def connect(path=None):
    if path is None:
        db = sqlite3.connect(":memory:")
        db.deserialize(gzip.decompress(SNAPSHOT.read_bytes()))
    else:
        db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def validate(db):
    if (
        db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Invalid project database")
    if db.execute("PRAGMA user_version").fetchone()[0] != 3:
        raise ValueError("Unexpected project schema")
    checks = {
        "evidence mismatch": """select 1 from annotation_evidence e join releases r on r.id=e.release_id
          join annotation_decisions a on a.id=e.decision_id join species s on s.taxid=e.taxid
          where e.taxid<>r.taxid or a.tier_id IS NOT e.tier_id or s.reviewed=0 or regions<0 or windows<0
          or contexts<0 or (windows is not null and r.assembly_id is null)
          or ((e.tier_id IS NULL or e.tier_id=4) and (windows is not null or contexts is not null))""",
        "unclassified evidence": """select 1 from annotation_evidence e, json_each(e.context,'$.why') j
          left join annotation_decisions a on a.id=j.key where a.id is null or a.tier_id IS NOT e.tier_id""",
        "invalid cumulative counts": """select 1 from annotation_evidence e
          where records<0 or ((windows is null)<>(through_windows is null))
          or through_windows<windows or through_regions<regions or through_contexts<contexts
          or (tier_id=1 and (windows is not through_windows or contexts is not through_contexts))
          or through_windows > (select sum(x.windows) from annotation_evidence x
            where x.release_id=e.release_id and x.feature_id=e.feature_id and x.tier_id<=e.tier_id)""",
        "decision outside reviewed scope": """select 1 from annotation_evidence e
          join releases r on r.id=e.release_id, json_each(e.context,'$.why') w
          join annotation_decisions a on a.id=w.key
          where not exists (select 1 from json_each(a.scope) p,json_each(p.value) f
              where p.key=r.provider_id and f.value=e.feature_id)""",
        "nonmonotone coverage": """select 1 from annotation_evidence e join annotation_evidence f
           on e.release_id=f.release_id and e.feature_id=f.feature_id and e.tier_id<f.tier_id
           where e.through_regions>f.through_regions or e.through_windows>f.through_windows
              or e.through_contexts>f.through_contexts""",
        "invalid registry": "select 1 where (select count(*) from evidence_tiers)<>4",
        "release missing evidence": "select 1 from releases r where not exists (select 1 from annotation_evidence where release_id=r.id)",
        "missing evidence basis": """select 1 from annotation_evidence e
          where not exists(select 1 from json_each(e.context,'$.why') where key=e.decision_id)""",
        "invalid training scope": """select 1 from training_decisions d
          left join releases r on r.id=d.release_id
          where (d.taxid is null and d.feature_id is null and d.release_id is null)
             or (d.assembly_id is not null and d.taxid is null)
             or d.taxid<>r.taxid or d.assembly_id<>r.assembly_id
             or (d.decision='allow' and r.taxid in (select taxid from holdouts))""",
        "holdout override": """select 1 from training_decisions t join holdouts h using(taxid) where t.decision='allow' """,
        "head override outside eligible tiers": """select 1 from training_decisions d
          join training_policies p on p.id=d.policy_id
          where p.stage='head' and d.decision='allow' and not exists(
            select 1 from annotation_evidence e join releases r on r.id=e.release_id
            where e.tier_id<=p.max_tier and e.windows>0 and r.assembly_id is not null
            and (d.taxid is null or d.taxid=e.taxid) and (d.feature_id is null or d.feature_id=e.feature_id)
            and (d.release_id is null or d.release_id=e.release_id)
            and (d.assembly_id is null or d.assembly_id=r.assembly_id)
            and e.taxid not in (select taxid from holdouts))""",
        "unlocated asset": """select 1 from detail_assets where access='local' and path not like 'data/support/local/%' """,
    }
    for name, sql in checks.items():
        if db.execute(sql + " LIMIT 1").fetchone():
            raise ValueError(name)


def put(db, table, row):
    db.execute(
        "INSERT INTO "
        + table
        + " ("
        + ",".join('"' + k + '"' for k in row)
        + ") VALUES ("
        + ",".join("?" for k in row)
        + ")",
        list(row.values()),
    )


def publish(db, expected):
    db.commit()
    validate(db)
    before = sha(SNAPSHOT) if SNAPSHOT.exists() else None
    if before != expected:
        raise ValueError("Snapshot changed. Reapply the changes to the latest version.")
    db.execute("VACUUM")
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        dest = Path(tmp) / "snapshot.gz"
        dest.write_bytes(gzip.compress(db.serialize(), mtime=0))
        os.replace(dest, SNAPSHOT)


def config(db, key):
    return json.loads(
        db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()[0]
    )


# The web adapter expands nested records only in memory, to retain all existing
# catalog validations and presentation code. Order matters for cited releases.
FOLDS = {
    "models": [
        "model_summaries:id",
        "model_properties:model_id",
        "model_collection_evaluations:model_id",
    ],
    "projects": ["project_summaries:id"],
    "project_reviews": [
        "project_review_papers:review_id",
        "project_review_evaluations:review_id",
        "project_adoptions:review_id",
    ],
    "tasks": [
        "task_outputs:task_id",
        "task_populations:task_id",
        "task_feature_scopes:task_id",
        "task_categories:task_id",
        "task_resources:task_id",
        "counts:task_id",
    ],
    "protocols": [
        "protocol_metrics:protocol_id",
        "protocol_categories:protocol_id",
        "protocol_field_reviews:protocol_id",
        "protocol_training_components:protocol_id",
        "protocol_collections:protocol_id",
    ],
    "evaluations": ["evaluation_resources:evaluation_id"],
}
TABLES = {
    "sources": "detail_documents",
    "evidence": "citations",
    "papers": "papers",
    "models": "models",
    "projects": "projects",
    "project_reviews": "detail_project_reviews",
    "populations": "detail_populations",
    "tasks": "tasks",
    "evaluations": "evaluations",
    "evaluation_tasks": "evaluation_tasks",
    "protocols": "protocols",
    "variants": "detail_variants",
    "model_evaluations": "detail_model_runs",
    "data_resources": "detail_resources",
    "coverage_mappings": "task_targets",
    "policy_selections": "evaluation_selections",
    "field_evidence": "detail_field_citations",
    "source_limits": "detail_limitations",
    "source_reviews": "detail_reviews",
    "findings": "detail_findings",
    "categories": "evaluation_categories",
}
LAYOUT = ("coverage_notes", "coverage_settings", "coverage_rows", "coverage_nodes")
TRACKS = ("assay_tracks", "task_tracks")
SPLITS = [
    ("examples", "comparisons", "comparison_id"),
    ("audit_files", "audits", "audit_id"),
    ("partitions", "audits", "audit_id"),
    ("comparisons", "audits", "audit_id"),
    ("audit_tasks", "audits", "audit_id"),
    ("design_evidence", "designs", "design_id"),
    ("design_evaluations", "designs", "design_id"),
    ("design_protocols", "designs", "design_id"),
    ("design_strategies", "designs", "design_id"),
    ("protocol_strategies", "strategies", "strategy_id"),
    ("synthesis_evidence", "synthesis_paragraphs", "paragraph_id"),
    ("synthesis_paragraphs", "synthesis_sections", "section_id"),
    ("synthesis_summary_evidence", "synthesis_sections", "section_id"),
]


def nest(records, child, parent, key):
    by = {r["id"]: r for r in records[parent]}
    for i, row in enumerate(records.pop(child)):
        by[row.pop(key)].setdefault(child, []).append(dict(ordinal=i, **row))


def unnest(records, child, parent, key):
    rows = {}
    for group in records[parent]:
        for row in group.pop(child, []):
            row[key] = group["id"]
            ordinal = row.pop("ordinal")
            if ordinal in rows:
                raise ValueError(f"Duplicate ordinal in {child}: {ordinal}")
            rows[ordinal] = row
    records[child] = [rows[i] for i in sorted(rows)]


def catalog(db, tracks=False):
    d = config(db, "catalog_vocabulary")
    for old, new in TABLES.items():
        d[old] = [
            dict(r) for r in db.execute("SELECT * FROM " + new + " ORDER BY rowid")
        ]
        for row in d[old]:
            if old == "coverage_mappings":
                row.pop("species_taxid")
                row.pop("feature_ids")
            if old == "tasks":
                row.pop("track_count")
            if old == "policy_selections":
                row.pop("planning_feature")
            for spec in FOLDS.get(old, []):
                key = spec.split(":")[0]
                row[key] = json.loads(row[key])
        for spec in FOLDS.get(old, []):
            child, key = spec.split(":")
            unnest(d, child, old, key)
    d.update(load(RESEARCH / "catalog/row-context.json"))
    splits = {
        k: load(RESEARCH / "splits" / (k + ".json"))
        for k in ("designs", "strategies", "audits", "synthesis_sections")
    }
    for child, parent, key in reversed(SPLITS):
        unnest(splits, child, parent, key)
    d.update({"split_" + k: v for k, v in splits.items()})
    for table in TRACKS:
        if tracks:
            import pyarrow.parquet as pq

            path = RESEARCH / "catalog" / (table + ".parquet")
            d[table] = pq.read_table(path).to_pylist()
        else:
            d[table] = []
    return d


def taxonomy(db):
    taxonomy = config(db, "taxonomy")
    for key in ("branches", "groups", "units"):
        taxonomy[key] = {
            r["id"]: json.loads(r["definition"])
            for r in db.execute(
                "SELECT * FROM taxon_groups WHERE level=? ORDER BY rowid", (key,)
            )
        }
    return taxonomy


def classes(db):
    reg = config(db, "classes")
    reg["classes"] = [
        dict(r) for r in db.execute('SELECT * FROM functional_classes ORDER BY "index"')
    ]
    return reg


def planning(db):
    return dict(
        columns=config(db, "planning_columns"),
        tasks=dict(
            db.execute(
                "SELECT task_id,planning_feature FROM evaluation_selections ORDER BY rowid"
            )
        ),
    )


def atlas(db):
    a = config(db, "atlas")
    by = {}
    species = {}
    for r in db.execute("SELECT * FROM species WHERE reviewed=1 ORDER BY atlas_order"):
        s = json.loads(r["context"])
        s.update(tax=r["taxid"], features={})
        if r["unit"]:
            s["unit"] = r["unit"]
        by[r["taxid"]] = species[r["atlas_key"] or r["scientific_name"]] = s
    for r in db.execute("SELECT * FROM holdouts"):
        s = by[r["taxid"]]
        s.update(owner=r["focal_taxid"], role=r["role"])
        if r["focal_taxid"] == r["taxid"]:
            s.update(radius=r["radius_myr"], active=bool(r["genome_gap_widened"]))
    a["rules"] = {
        r["id"]: [
            r["reason"],
            r["citation"],
            r["tier_id"],
            r["scope"],
            r["version"],
            r["status"],
        ]
        for r in db.execute("select * from annotation_decisions")
    }
    transfers = {}
    for r in db.execute(
        "select t.*,s.scientific_name from detail_transfers t left join species s on s.taxid=t.donor_taxid"
    ):
        transfers.setdefault((r["release_id"], r["feature_id"]), []).append(
            [r["donor_taxid"], r["scientific_name"], r["scope"]]
        )
    a["providers"] = {r["id"]: dict(r) for r in db.execute("select * from providers")}
    a["tiers"] = [
        dict(r) for r in db.execute("select * from evidence_tiers order by id")
    ]
    a["policies"] = {
        r["stage"]: dict(r) for r in db.execute("select * from training_policies")
    }
    a["provenance"] = {
        r["id"]: json.loads(r["provenance"])
        for r in db.execute("select id,provenance from releases")
    }
    for r in db.execute("""SELECT e.*,r.url,r.name,r.provider_id,r.assembly_id,r.producer,r.version,r.origin_id
                         FROM annotation_evidence e JOIN releases r ON r.id=e.release_id ORDER BY e.id"""):
        item = json.loads(r["context"])
        if r["regions"] is not None:
            item["unit"] = "regions"
        item.update(m=r["name"], u=r["url"])
        for src, key in [("regions", "n"), ("windows", "t"), ("contexts", "full")]:
            if r[src] is not None:
                item[key] = r[src]
        if r["decision_id"]:
            item.update(
                cat="T" + str(r["tier_id"]) if r["tier_id"] else "Open",
                provider=r["provider_id"],
                release=r["release_id"],
                assembly=r["assembly_id"],
                producer=r["producer"],
                rule=r["decision_id"],
                version=r["version"],
            )
            key = (r["release_id"], r["feature_id"])
            if key in transfers:
                item["transfer"] = transfers[key]
            if r["records"] is not None:
                item["records"] = r["records"]
            if r["through_windows"] is not None:
                item["through"] = [
                    r["through_regions"],
                    r["through_windows"],
                    r["through_contexts"],
                ]
            if r["origin_id"] != r["release_id"]:
                item["origin"] = r["origin_id"]
        by[r["taxid"]]["features"].setdefault(r["feature_id"], []).append(item)
    for s in by.values():
        for items in s["features"].values():
            if all("cat" in item for item in items):
                items.sort(key=source_rank)
    a["species"] = species
    return a


def source_rank(e):
    # Category first. Prefer counted labels, then direct reference models over
    # projections or secondary predictions, then the broadest single release.
    return (
        ["T1", "T2", "T3", "T4", "Open"].index(e["cat"]),
        "t" not in e,
        e["provider"] in {"Carbon-A", "TOGA"},
        -e.get("t", 0),
        -e.get("n", 0),
        e["release"],
    )


def compact_atlas(a):
    # Intern repeated release metadata in the public payload only.
    shared = {}
    for s in a["species"].values():
        for items in s["features"].values():
            for e in items:
                fields = (
                    "u",
                    "m",
                    "provider",
                    "assembly",
                    "producer",
                    "origin",
                    "version",
                )
                meta = {k: e.pop(k) for k in fields if k in e}
                shared[e["release"]] = meta
                e.pop("inputs", None)
    a["releases"] = shared
    return a


def export_registries(db, a):
    SITE.mkdir(parents=True, exist_ok=True)
    for name, value in [
        ("project-taxonomy", taxonomy(db)),
        ("genomic-classes", classes(db)),
        ("planning-features", planning(db)),
    ]:
        write(SITE / (name + ".json"), value)
    output = io.StringIO()
    fields = ["taxid", "scientific_name", "unit", "evidence", "atlas_key"]
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(fields)
    for r in db.execute(
        "SELECT "
        + ",".join(fields)
        + " FROM species WHERE unit IS NOT NULL ORDER BY taxid"
    ):
        writer.writerow(r)
    # Stable gzip header across supported Python versions and OSes.
    path = SITE / "project-species.tsv.gz"
    content = output.getvalue().encode()
    if not path.exists() or gzip.decompress(path.read_bytes()) != content:
        with (
            path.open("wb") as f,
            gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as gz,
        ):
            gz.write(content)
    with (SITE / "species-reservations.tsv").open("w") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(
            "taxid species unit role case focal_taxid radius_myr genome_gap_widened".split()
        )
        writer.writerows(
            db.execute("""select h.taxid,s.scientific_name,s.unit,h.role,
          case when h.taxid<>h.focal_taxid then 'relative'
               when h.role='OD' and not h.genome_gap_widened then 'distance-only' else 'focal' end,
          h.focal_taxid,case when h.radius_myr=cast(h.radius_myr as integer)
                            then cast(h.radius_myr as integer) else h.radius_myr end,h.genome_gap_widened from holdouts h join species s using(taxid) order by h.taxid""")
        )
    slim = {
        key: {k: v for k, v in s.items() if k in ("tax", "ref", "tasks")}
        for key, s in a["species"].items()
    }
    (SITE / "reviewed-species.json").write_text(compact(dict(species=slim)) + "\n")


def checkout():
    if WORKING.exists():
        raise FileExistsError(
            "Working copy exists. Preserve or remove it before checkout."
        )
    WORKING.write_bytes(gzip.decompress(SNAPSHOT.read_bytes()))
    WORKING.with_suffix(".sqlite.base").write_text(sha(SNAPSHOT))


def commit():
    from build import validate_project

    expected = WORKING.with_suffix(".sqlite.base").read_text()
    db = connect(WORKING)
    validate_project(db)
    publish(db, expected)
    WORKING.with_suffix(".sqlite.base").write_text(sha(SNAPSHOT))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["checkout", "commit", "check"])
    action = parser.parse_args().action
    if action == "checkout":
        checkout()
    elif action == "commit":
        commit()
    else:
        from build import validate_project

        validate_project(connect())
