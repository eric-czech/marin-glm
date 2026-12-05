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
    if db.execute("PRAGMA user_version").fetchone()[0] != 5:
        raise ValueError("Unexpected project schema")
    tree = taxonomy(db)
    members = dict(db.execute("select ncbi_taxid,clade_id from species"))
    for k, specs in tree["representatives"].items():
        for item in specs:
            if members.get(item["ncbi_taxid"]) != k:
                raise ValueError("Misplaced representative in " + k)
    for k, ids in tree["matrix"]["breakouts"].items():
        if len(ids) != len(set(ids)) or any(members.get(t) != k for t in ids):
            raise ValueError("Invalid breakout in " + k)
    for key, group in tree["collections"].items():
        if set(group["clades"]) - tree["clades"].keys():
            raise ValueError("Unknown clade in collection " + key)
    checks = {
        "task species mismatch": """select 1 from task_targets t
           left join species s on s.ncbi_taxid=json_extract(t.metadata_json,'$.speciesId')
           where t.species_ncbi_taxid is not s.ncbi_taxid""",
        "invalid reservation": """select 1 from holdouts h join species s using(ncbi_taxid)
          left join holdouts f on f.ncbi_taxid=h.focal_ncbi_taxid
          where f.ncbi_taxid is null or f.focal_ncbi_taxid<>f.ncbi_taxid
          or h.role<>f.role or h.radius_myr<>f.radius_myr or h.policy_id<>f.policy_id
          or json_extract(s.context,'$.placed') is not 1
          or h.radius_myr not in (0,5,10) or (h.role='OD' and h.radius_myr=0)""",
        "invalid supplement": """select 1 from holdouts h, json_each(h.supplemental_features) j
          where h.focal_ncbi_taxid=h.ncbi_taxid or j.value not in (1,2) or not exists
          (select 1 from annotation_evidence e where e.ncbi_taxid=h.ncbi_taxid
           and e.feature_id=j.key and e.tier_id<=j.value
           and e.through_windows>=100 and e.through_contexts>=10)""",
        "duplicate focal role in clade": """select 1 from holdouts join species using(ncbi_taxid)
           where ncbi_taxid=focal_ncbi_taxid group by clade_id,role having count(*)>1""",
        "focal clade mismatch": """select 1 from detail_settings d,json_each(d.value,'$.decisions') j
           join species s on s.ncbi_taxid in (json_extract(j.value,'$.ID'), json_extract(j.value,'$.OD'))
           where d.key='atlas' and s.clade_id<>j.key""",
        "evidence mismatch": """select 1 from annotation_evidence e join releases r on r.id=e.release_id
          join annotation_decisions a on a.id=e.decision_id join species s on s.ncbi_taxid=e.ncbi_taxid
          where e.ncbi_taxid<>r.ncbi_taxid or a.tier_id IS NOT e.tier_id or s.reviewed=0 or regions<0 or windows<0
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
          where (d.ncbi_taxid is null and d.feature_id is null and d.release_id is null)
             or (d.assembly_id is not null and d.ncbi_taxid is null)
             or d.ncbi_taxid<>r.ncbi_taxid or d.assembly_id<>r.assembly_id
             or (d.decision='allow' and r.ncbi_taxid in (select ncbi_taxid from holdouts))""",
        "holdout override": """select 1 from training_decisions t join holdouts h using(ncbi_taxid) where t.decision='allow' """,
        "head override outside eligible tiers": """select 1 from training_decisions d
          join training_policies p on p.id=d.policy_id
          where p.stage='head' and d.decision='allow' and not exists(
            select 1 from annotation_evidence e join releases r on r.id=e.release_id
            where e.tier_id<=p.max_tier and e.windows>0 and r.assembly_id is not null
            and (d.ncbi_taxid is null or d.ncbi_taxid=e.ncbi_taxid) and (d.feature_id is null or d.feature_id=e.feature_id)
            and (d.release_id is null or d.release_id=e.release_id)
            and (d.assembly_id is null or d.assembly_id=r.assembly_id)
            and e.ncbi_taxid not in (select ncbi_taxid from holdouts))""",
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
        db.execute("SELECT value FROM detail_settings WHERE key=?", (key,)).fetchone()[0]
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
    "evidence": "detail_citations",
    "papers": "detail_papers",
    "models": "detail_models",
    "projects": "detail_projects",
    "project_reviews": "detail_project_reviews",
    "populations": "detail_populations",
    "tasks": "tasks",
    "evaluations": "evaluations",
    "evaluation_tasks": "evaluation_tasks",
    "protocols": "detail_protocols",
    "variants": "detail_variants",
    "model_evaluations": "detail_model_runs",
    "data_resources": "detail_resources",
    "coverage_mappings": "task_targets",
    "policy_selections": "evaluation_selections",
    "field_evidence": "detail_field_citations",
    "source_limits": "detail_limitations",
    "source_reviews": "detail_reviews",
    "findings": "detail_findings",
    "categories": "detail_evaluation_categories",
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
                row.pop("species_ncbi_taxid")
                row["clade_row"] = row.pop("source_group_row")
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
    """Export paths from authoritative parent links. Collections never determine ancestry."""
    branches = {}
    leads = config(db, "branch_leads")
    for r in db.execute("SELECT * FROM branches ORDER BY sort_order,id"):
        branches[r["id"]] = dict(parent_id=r["parent_id"], label=r["label"],
                                 leads=leads.get(r["id"], []))
    for k, b in branches.items():
        chain = []
        node = k
        while node is not None:
            if node in chain:
                raise ValueError("Cycle in taxonomy: " + node)
            chain.append(node)
            node = branches[node]["parent_id"]
        b["ancestors"] = chain[:0:-1]
        b["path"] = [branches[i]["label"] for i in reversed(chain)]

    clades = {
        r["id"]: dict(branch=r["branch_id"], label=r["label"], description=r["description"],
                      ncbi_include=[], ncbi_exclude=[])
        for r in db.execute("SELECT * FROM clades ORDER BY sort_order,id")
    }
    for k, t, action in db.execute(
        "SELECT clade_id,ncbi_taxid,action FROM detail_ncbi_clade_rules ORDER BY clade_id,ncbi_taxid"
    ):
        clades[k]["ncbi_" + action].append(t)
    return dict(
        schemaVersion=2, version=config(db, "taxonomy_version"), ncbi_snapshot=config(db, "ncbi_snapshot"),
        branches=branches, clades=clades, collections=config(db, "clade_collections"),
        ncbi_taxa=dict(db.execute("SELECT * FROM detail_ncbi_taxa ORDER BY ncbi_taxid")),
        representatives=config(db, "representative_species"),
        redirects=config(db, "taxonomy_redirects"), matrix=config(db, "matrix_layout"),
    )


def classes(db):
    reg = config(db, "classes")
    reg["classes"] = [
        dict(r) for r in db.execute('SELECT * FROM functional_classes ORDER BY "index"')
    ]
    return reg


def planning(db):
    """Map reviewed outcomes through the Evaluations features present for each selected species."""
    rules = config(db, "evaluation_feature_map")
    classes = {c for c, in db.execute('SELECT id FROM functional_classes WHERE "index">0')}
    for feature, rule in rules.items():
        kind, ids = rule["kind"], rule["classes"]
        if (kind not in {"none", "direct", "related", "conditional", "combined"}
                or (kind == "none") != (not ids) or not set(ids) <= classes):
            raise ValueError(f"Invalid Planning feature rule: {feature}")

    selected = {str(t) for t, in db.execute(
        "SELECT ncbi_taxid FROM holdouts WHERE ncbi_taxid=focal_ncbi_taxid OR supplemental_features<>'{}'"
    )}
    targets = {task: defaultdict(set) for task, in db.execute("SELECT id FROM tasks")}
    for task, taxid, features in db.execute(
        "SELECT DISTINCT task_id,species_ncbi_taxid,feature_ids FROM task_targets"
    ):
        if str(taxid) in selected:
            targets[task][str(taxid)].update(json.loads(features or "[]"))

    tests, seen, eligible = [], set(), set()
    for test in config(db, "planning_tests"):
        members, via = test["members"], test["via"]
        if not members or not set(via) <= rules.keys():
            raise ValueError(f"Missing task or unknown feature in {test['title']}")
        confirmed = set(test.get("confirmed", []))
        candidates = {c for f in via if rules[f]["kind"] in {"combined", "conditional"}
                      for c in rules[f]["classes"]}
        if not confirmed <= candidates or (test.get("reference") and via):
            raise ValueError(f"Invalid feature qualification in {test['title']}")

        species = {}
        for task in members:
            if task in seen or task not in targets:
                raise ValueError(f"Duplicate or unknown Planning task: {task}")
            seen.add(task)
            scoped = targets[task]
            # The test-file audit replaces broader population tags for these binary tasks.
            if "testSlices" in test:
                slices = test["testSlices"]
                if len(members) != 1 or len(via) != 1 or not test.get("release") or any(
                    not s["tag"] or min(s["positive"], s["negative"]) <= 0 for s in slices.values()
                ):
                    raise ValueError(f"Invalid binary test slices: {task}")
                scoped = {t: via for t in selected.intersection(slices)}
            for t in sorted(scoped, key=int):
                entry = species.setdefault(t, {"members": [], "features": {}})
                entry["members"].append(task)
                for f in via:
                    if f not in scoped[t]:
                        continue
                    rule = rules[f]
                    for c in rule["classes"]:
                        if rule["kind"] in {"combined", "conditional"} and c not in confirmed:
                            continue
                        sources = entry["features"].setdefault(c, [])
                        if f not in sources:
                            sources.append(f)
                        eligible.add((task, int(t), c))

        test["species"] = {t: entry for t, entry in species.items() if entry["features"]}
        if test["species"]:
            tests.append(test)
    run = {}
    for id_, task, t, c in db.execute(
        "SELECT id,task_id,species_ncbi_taxid,planning_feature FROM evaluation_selections"
    ):
        if (task, t, c) not in eligible:
            raise ValueError(f"Run list entry lacks published feature coverage: {id_}")
        run[id_] = c
    return dict(featureMap=rules, tests=tests, runFeatures=run)


def atlas(db):
    a = config(db, "atlas")
    by = {}
    species = {}
    for r in db.execute("SELECT * FROM species WHERE reviewed=1 OR ncbi_taxid IN (SELECT ncbi_taxid FROM holdouts) ORDER BY reviewed DESC,atlas_order,ncbi_taxid"):
        s = json.loads(r["context"])
        s.update(ncbi_taxid=r["ncbi_taxid"], features={})
        s["clade_id"] = r["clade_id"]
        by[r["ncbi_taxid"]] = species[r["atlas_key"] or r["scientific_name"]] = s
    for r in db.execute("SELECT * FROM holdouts"):
        s = by[r["ncbi_taxid"]]
        s.update(owner=r["focal_ncbi_taxid"], role=r["role"])
        if json.loads(r["supplemental_features"]):
            s["supplement"] = json.loads(r["supplemental_features"])
        if r["focal_ncbi_taxid"] == r["ncbi_taxid"]:
            s.update(radius=r["radius_myr"], active=bool(r["genome_gap_widened"]))
    outside = {x[key] for s in by.values() for x in s.get("near", {}).get("Genome", [])
               for key in ("donor","before","reference") if key in x and x[key] not in by}
    a["genomeNames"] = {t: db.execute("select scientific_name from species where ncbi_taxid=?", (t,)).fetchone()[0]
                        for t in sorted(outside)}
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
        "select t.*,s.scientific_name from detail_transfers t left join species s on s.ncbi_taxid=t.donor_ncbi_taxid"
    ):
        transfers.setdefault((r["release_id"], r["feature_id"]), []).append(
            [r["donor_ncbi_taxid"], r["scientific_name"], r["scope"]]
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
        by[r["ncbi_taxid"]]["features"].setdefault(r["feature_id"], []).append(item)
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
    fields = ["ncbi_taxid", "scientific_name", "display_name", "clade_id", "evidence", "atlas_key"]
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(fields)
    for r in db.execute(
        "SELECT "
        + ",".join(fields)
        + " FROM species ORDER BY ncbi_taxid"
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
            "ncbi_taxid species clade_id role case focal_ncbi_taxid radius_myr genome_gap_widened supplemental_features".split()
        )
        writer.writerows(
            db.execute("""select h.ncbi_taxid,s.scientific_name,s.clade_id,h.role,
          case when h.supplemental_features<>'{}' then 'supplement'
               when h.ncbi_taxid<>h.focal_ncbi_taxid then 'relative'
               when h.role='OD' and not h.genome_gap_widened then 'distance-only' else 'focal' end,
          h.focal_ncbi_taxid,case when h.radius_myr=cast(h.radius_myr as integer)
                            then cast(h.radius_myr as integer) else h.radius_myr end,h.genome_gap_widened,h.supplemental_features from holdouts h join species s using(ncbi_taxid) order by h.ncbi_taxid""")
        )
    slim = {
        key: {k: v for k, v in s.items() if k in ("ncbi_taxid", "ref", "tasks")}
        for key, s in a["species"].items() if not s.get("screenOnly")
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
