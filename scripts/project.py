"""Read the reviewed snapshot. No collector or network access is part of a site build."""

import base64
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from collections import defaultdict

if __package__:
    from . import taxonomy_metadata
else:
    import taxonomy_metadata

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE = DATA / "support/cache"
RESEARCH = DATA / "support/research"
SITE = DATA / "support/site"
SNAPSHOT = ROOT / os.environ.get("MARIN_CATALOG_SNAPSHOT", "data/project.sqlite.gz")
WORKING = SNAPSHOT.with_suffix("")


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
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 9:
        from reference_catalog import validate_release
        validate_release(db)
    elif version != 8:
        raise ValueError("Unexpected project schema")
    tree = taxonomy(db)
    members = dict(db.execute("select ncbi_taxid,taxon_id from primary_species"))
    taxonomy_metadata.validate(db, tree, members)
    for k, specs in tree["representatives"].items():
        for item in specs:
            if members.get(item["ncbi_taxid"]) != k:
                raise ValueError("Misplaced representative in " + k)
    for k, ids in tree["matrix"]["breakouts"].items():
        if len(ids) != len(set(ids)) or any(members.get(t) != k for t in ids):
            raise ValueError("Invalid breakout in " + k)
    if set(members.values()) != tree["taxa"].keys():
        raise ValueError("The taxonomy and primary species must cover the same taxa")
    if tree["representatives"].keys() != tree["taxa"].keys():
        raise ValueError("Each taxon needs representatives")
    if config(db, "atlas")["decisions"].keys() != tree["taxa"].keys():
        raise ValueError("Taxon coverage differs from the evaluation policy")
    volumes = reference_volumes(db)[1] if version == 9 else config(db, "window_counts")
    for by_tier in volumes.values():
        for entry in by_tier.values():
            if entry.get("by_division", {}).keys() != tree["divisions"].keys():
                raise ValueError("Division coverage differs from the window totals")
    checks = {
        "task species mismatch": """select 1 from task_targets t
           left join species s on s.ncbi_taxid=json_extract(t.metadata_json,'$.speciesId')
           where t.species_ncbi_taxid is not s.ncbi_taxid""",
        "invalid reservation": """select 1 from holdouts h join species s using(ncbi_taxid)
          left join holdouts f on f.ncbi_taxid=h.focal_ncbi_taxid
          where f.ncbi_taxid is null or f.focal_ncbi_taxid<>f.ncbi_taxid
          or h.role<>f.role or h.radius_myr<>f.radius_myr or h.policy_id<>f.policy_id
          or s.timetree_match<>1 or f.selected<>1
          or h.ncbi_taxid not in (select ncbi_taxid from primary_species)
          or h.radius_myr not in (0,5,10) or (h.role='OD' and h.radius_myr=0)""",
        "selection without counted T1 or T2 labels": """select 1 from holdouts h where h.selected
          and not exists(select 1 from annotation_evidence e where e.ncbi_taxid=h.ncbi_taxid
                       and e.tier_id<=2 and e.through_windows>0)""",
        "duplicate focal role in taxon": """select 1 from holdouts join species using(ncbi_taxid)
           where ncbi_taxid=focal_ncbi_taxid group by taxon_id,role having count(*)>1""",
        "focal taxon mismatch": """select 1 from detail_settings d,json_each(d.value,'$.decisions') j
           join species s on s.ncbi_taxid in (json_extract(j.value,'$.ID'), json_extract(j.value,'$.OD'))
           where d.key='atlas' and s.taxon_id<>j.key""",
        "versioned assembly assigned to multiple species": """select r.assembly_id from releases r
          where r.assembly_id glob 'GC[AF]_*.[0-9]*' and exists(
             select 1 from annotation_evidence e where e.release_id=r.id and e.tier_id<=3)
          group by r.assembly_id having count(distinct r.ncbi_taxid)>1""",
        "evidence mismatch": """select 1 from annotation_evidence e join releases r on r.id=e.release_id
          join annotation_decisions a on a.id=e.decision_id join species s on s.ncbi_taxid=e.ncbi_taxid
          where e.ncbi_taxid<>r.ncbi_taxid or a.tier_id IS NOT e.tier_id or (e.tier_id<=3 and (coalesce(regions,0)=0 or coalesce(r.assembly_id,\'\')=\'\')) or regions<0 or windows<0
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
        "unlocated asset": """select 1 from detail_assets where access='local' and path not like 'data/support/local/%' """,
    }
    if __package__:
        from .hub_store import unpack
    else:
        from hub_store import unpack

    for row in db.execute("SELECT * FROM detail_assets WHERE hub_url IS NOT NULL OR access LIKE 'hf-%'"):
        unpack(row)
        if (len(row["sha256"]) != 64 or any(c not in "0123456789abcdef" for c in row["sha256"])
                or row["bytes"] < 0):
            raise ValueError(f"Invalid registered file digest or size: {row['path']}")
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


def add_species_rows(catalogue):
    """Adapt new taxon targets without extending the archived display hierarchy."""
    rows = {r["id"] for r in catalogue["coverage_rows"]}
    for m in catalogue["coverage_mappings"]:
        if m["all_species_row"] in rows:
            continue
        s = json.loads(m["metadata_json"])
        key, root = "taxid-"+str(s["speciesId"]), s["root"]
        fields = dict(id=key,kind="species",label=s["name"], clade=key,
                      indexDivision=[],indexPath=[],displayParent=root,displayPath=[root])
        for view in ("clade","species","allSpecies"):
            ident = view+":"+key
            catalogue["coverage_rows"].append(dict(id=ident, view=view, row_key=key,node_id=root,
                population_ids_json=compact([m["population_id"]]),metadata_json=compact(fields)))
            rows.add(ident)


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
    add_species_rows(d)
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
    """Export the fixed project hierarchy and its separate NCBI mapping."""
    domains = {r["id"]: dict(label=r["label"]) for r in
               db.execute("SELECT * FROM domains ORDER BY sort_order,id")}
    divisions = {r["id"]: dict(domain=r["domain_id"], label=r["label"]) for r in
                 db.execute("SELECT * FROM divisions ORDER BY sort_order,id")}
    branches = {r["id"]: dict(division=r["division_id"], label=r["label"]) for r in
                db.execute("SELECT * FROM branches ORDER BY sort_order,id")}
    taxa = {
        r["id"]: dict(branch=r["branch_id"], label=r["label"], description=r["description"],
                      ncbi_include=[], ncbi_exclude=[])
        for r in db.execute("SELECT * FROM taxa ORDER BY sort_order,id")
    }
    for k, t, action in db.execute(
        "SELECT taxon_id,ncbi_taxid,action FROM detail_ncbi_taxon_rules ORDER BY taxon_id,ncbi_taxid"
    ):
        taxa[k]["ncbi_" + action].append(t)
    return dict(
        schemaVersion=4, version=config(db, "taxonomy_version"), ncbi_snapshot=config(db, "ncbi_snapshot"),
        domains=domains, divisions=divisions, branches=branches, taxa=taxa,
        ncbi_taxa=dict(db.execute("SELECT * FROM detail_ncbi_taxa ORDER BY ncbi_taxid")),
        representatives=config(db, "representative_species"),
        redirects=config(db, "taxonomy_redirects"), matrix=config(db, "matrix_layout"),
        metadata=taxonomy_metadata.export(db),
    )


def classes(db):
    reg = config(db, "classes")
    reg["classes"] = [
        dict(r) for r in db.execute('SELECT * FROM functional_classes ORDER BY "index"')
    ]
    return reg


def map_features(features, rules, confirmed):
    """Return all destination classes and contributing columns for one species and task."""
    named = {c for f in features if rules[f]["kind"] == "direct" for c in rules[f]["classes"]}
    named.update(confirmed)
    mapped = {}
    for f, rule in rules.items():
        if f not in features:
            continue
        for c in rule["classes"]:
            if rule["kind"] in {"combined", "conditional"} and c not in named:
                continue
            mapped.setdefault(c, []).append(f)
    return mapped


def genomic_coverage(db, coverage):
    """Compile class assignments on the existing task and population records."""
    registry = classes(db)
    parents = registry["parents"]
    columns = [
        dict(id=c["id"], label=c["display_name"], group=parents[c["parent_id"]],
             definition=c["definition"])
        for c in registry["classes"] if c["index"] > 0
    ]
    primary = {f["id"] for f in columns}
    columns.extend([
        dict(id="element", label="Other element", group="Other",
             definition="Evaluated genomic structures or features without a supported primary class."),
        dict(id="whole", label="Whole sequence", group="Other",
             definition="Evaluation of whole sequences, broad genomic regions or sequence context."),
    ])
    rules = config(db, "evaluation_feature_map")
    if set(rules) != {f["id"] for f in coverage["features"]}:
        raise ValueError("Every source feature must have a project mapping.")
    for feature, rule in rules.items():
        kind, ids = rule["kind"], rule["classes"]
        if (kind not in {"none", "direct", "related", "conditional", "combined"}
                or (kind == "none") != (not ids) or not set(ids) <= primary):
            raise ValueError(f"Invalid project feature rule: {feature}")

    notes = config(db, "planning_task_notes")
    if notes.keys() - {task["id"] for task in coverage["tasks"]}:
        raise ValueError("Evaluation notes refer to an unknown task.")

    for task in coverage["tasks"]:
        key = task["id"]
        details = notes.get(key, {})
        confirmed = details.get("confirmed", [])
        if confirmed:
            candidates = {c for m in task["mappings"] for f in m["features"]
                          if rules[f]["kind"] in {"conditional", "combined"}
                          for c in rules[f]["classes"]}
            if not details.get("note") or not set(confirmed) <= candidates:
                raise ValueError(f"Invalid subtype evidence: {key}")
        for m in task["mappings"]:
            sample = details.get("testSlices", {}).get(str(m.get("speciesId")))
            # Keep training membership in the catalogue and exclude verified
            # zero-test species from evaluation coverage across all layouts.
            m["evaluated"] = sample is None or sample["positive"] + sample["negative"] > 0
            features = m["features"]
            mapped = map_features(features, rules, confirmed)
            if not mapped:
                broad = {"genome", "context-retrieval", "unspecified"}
                other = [f for f in features if f != "context-retrieval"]
                mapped = {"whole": features} if set(features) <= broad else {"element": other}
            if "context-retrieval" in features and "whole" not in mapped:
                mapped["whole"] = ["context-retrieval"]
            m["genomic"] = mapped if m["evaluated"] else {}
            m["collections"] = sorted({e for a in m.get("trainingAssignments", [])
                                       for e in a["collections"]})
        # Known sequence origins already represent the evaluated constructs.
        if any(m["evaluated"] and m.get("allSpeciesRow") not in (None, "synthetic", "unknown")
               for m in task["mappings"]):
            for m in task["mappings"]:
                if m.get("allSpeciesRow") == "synthetic":
                    m["evaluated"] = False
                    m["genomic"] = {}

    coverage["genomicFeatures"] = columns
    return rules, notes, primary


def planning(db, coverage):
    """Filter the shared genomic assignments to the species and classes in Derived Evaluations."""
    rules, notes, primary = genomic_coverage(db, coverage)
    selected = {str(t) for t, in db.execute("SELECT ncbi_taxid FROM holdouts WHERE selected=1")}
    tasks = {}
    for task in coverage["tasks"]:
        key = task["id"]
        species = defaultdict(lambda: defaultdict(set))
        collections = defaultdict(lambda: defaultdict(set))
        for m in task["mappings"]:
            taxid = str(m.get("speciesId"))
            if taxid not in selected:
                continue
            for feature, origins in m["genomic"].items():
                if feature in primary:
                    species[taxid][feature].update(origins)
                    collections[taxid][feature].update(m["collections"])
        if species:
            tasks[key] = dict(id=key,
                species={t: {f: [s for s in rules if s in src] for f, src in fs.items()} for t, fs in species.items()},
                collections={t: {f: sorted(es) for f, es in fs.items()} for t, fs in collections.items()},
                **notes.get(key, {}))
    run = {}
    for id_, task, t, c in db.execute(
        "SELECT id,task_id,species_ncbi_taxid,planning_feature FROM evaluation_selections"
    ):
        if task not in tasks or c not in tasks[task]["species"].get(str(t), {}):
            raise ValueError(f"Planned evaluation lacks published feature coverage: {id_}")
        run[id_] = c
    return dict(featureMap=rules, tasks=list(tasks.values()), runFeatures=run)


def reference_volumes(db):
    """Reference matrices and window totals must all describe the same release."""
    release = config(db, "reference_release")
    envelope = db.execute("SELECT value FROM detail_settings WHERE key='window_counts'").fetchone()
    if envelope is None:
        raise ValueError("The reference release has no measured window totals")
    envelope = json.loads(envelope[0])
    if envelope.get("referenceRelease") != release or set(envelope.get("groups", {})) != {
        "ID", "OD", "outside", "unmapped"
    }:
        raise ValueError("The measured window totals do not identify the current reference release")
    incomplete = db.execute("""SELECT ncbi_taxid FROM species WHERE primary_assembly_id IS NOT NULL
                                AND json_type(context,'$.reference_features') IS NOT 'object' LIMIT 1""").fetchone()
    if incomplete:
        raise ValueError(f"Missing measured feature counts for reference species {incomplete[0]}")
    if __package__:
        from .hub_store import unpack
    else:
        from hub_store import unpack
    pins = db.cursor()
    pins.row_factory = sqlite3.Row
    for row in pins.execute("""
        WITH files(path,digest) AS (
            SELECT path,sha256 FROM annotation_files
            UNION SELECT sequence_manifest_path,sequence_manifest_sha256 FROM assemblies
                  WHERE sequence_manifest_path IS NOT NULL)
        SELECT f.path,f.digest,a.sha256,a.access,a.hub_url FROM files f
        LEFT JOIN detail_assets a ON a.path=f.path"""):
        if row["digest"] != row["sha256"]:
            raise ValueError(f"Reference file has no matching immutable storage location: {row['path']}")
        if row["access"] == "local" and row["hub_url"] is None:
            continue
        unpack(row)
    return release, envelope["groups"]


def atlas(db):
    a = config(db, "atlas")
    exact = db.execute("PRAGMA user_version").fetchone()[0] == 9
    if exact:
        a["referenceRelease"], a["volumes"] = reference_volumes(db)
    by = {}
    for r in db.execute("""SELECT s.*,p.has_annotations,p.has_evaluations FROM species s
                           JOIN primary_species p USING(ncbi_taxid) ORDER BY ncbi_taxid"""):
        s = json.loads(r["context"] or '{}')
        s.update(ncbi_taxid=r["ncbi_taxid"], taxon_id=r["taxon_id"], features={},
                 placed=bool(r["timetree_match"]), annotated=bool(r["has_annotations"]),
                 ref=bool(r["has_evaluations"]))
        if exact:
            s.pop("reference_omission", None)
            s["referenceFeatures"] = s.pop("reference_features", {})
            s["referenceAssembly"] = r["primary_assembly_id"]
            if r["reference_omission_reason"]:
                s["referenceOmissionReason"] = r["reference_omission_reason"]
        by[r["ncbi_taxid"]] = s
    for r in db.execute("SELECT * FROM holdouts ORDER BY ncbi_taxid"):
        t, owner = r["ncbi_taxid"], r["focal_ncbi_taxid"]
        by[t].update(owner=owner, role=r["role"], selected=bool(r["selected"]))
        if owner == t:
            by[t]["radius"] = int(r["radius_myr"])
        else:
            by[owner].setdefault("buffer", []).append(t)
    a["rules"] = {
        r["id"]: [
            r["reason"],
            r["citation"],
            r["tier_id"],
            r["scope"],
            r["version"],
        ]
        for r in db.execute("select * from annotation_decisions")
    }
    transfers = {}
    for r in db.execute(
        "select t.*,s.scientific_name from detail_transfers t left join species s on s.ncbi_taxid=t.donor_ncbi_taxid"
    ):
        transfers.setdefault((r["release_id"], r["feature_id"]), []).append(
            [r["donor_ncbi_taxid"], r["scientific_name"], r["scope"], r["reference"]]
        )
    a["providers"] = {r["id"]: dict(r) for r in db.execute("select * from providers")}
    a["tiers"] = [
        dict(r, examples=json.loads(r["examples"]))
        for r in db.execute("select * from evidence_tiers order by id")
    ]
    a["provenance"] = {
        r["id"]: json.loads(r["provenance"])
        for r in db.execute("select id,provenance from releases")
    }
    for r in db.execute("""SELECT e.*,r.url,r.name,r.provider_id,r.assembly_id,r.producer,r.version,r.origin_id
                         FROM annotation_evidence e JOIN releases r ON r.id=e.release_id ORDER BY e.id"""):
        if r["ncbi_taxid"] not in by:
            continue
        item = json.loads(r["context"])
        if exact:
            item["accepted"] = r["reference_intervals"]
            # Counts by loss reason are enough for the website. Original hashes stay in SQLite.
            receipt = item.pop("reference_placement", None)
            if receipt and receipt["dropped"]:
                item["dropped"] = receipt["dropped"]
        if r["regions"] is not None:
            item["unit"] = "regions"
        item.update(m=r["name"], u=r["url"])
        for src, key in [("regions", "n"), ("windows", "t"), ("contexts", "full")]:
            if r[src] is not None:
                item[key] = r[src]
        if r["decision_id"]:
            item.update(
                cat="T" + str(r["tier_id"]),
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
    a["species"] = {str(t): s for t, s in by.items()}
    return a


def source_rank(e):
    # Details group by tier, then the number of counted windows and regions.
    return (
        ["T1", "T2", "T3", "T4"].index(e["cat"]),
        "t" not in e,
        -e.get("t", 0),
        -e.get("n", 0),
        e["release"],
    )


def compact_atlas(a):
    """Keep all species and provider-tier combinations visible before drilldown.

    Only selected species need full counts on initial load. Details for the
    rest use versioned, compressed plain scripts so file:// also works.
    """
    directory = SITE / "evidence"
    directory.mkdir(exist_ok=True)
    shards = [dict() for _ in range(128)]
    symbols = {}
    provenance = a.pop("provenance")
    providers = a["providers"]
    for p in providers.values():
        p.update(releases=0, examples={}, ruleCounts={}, taxa=set(), speciesCount=0)
    for t, s in a["species"].items():
        detail = dict(features=s["features"], releases={})
        mini = {}
        seen_rules = set()
        for f, items in detail["features"].items():
            compact_items = []
            accepted = {(e["provider"],e["cat"]) for e in items if (e.get("accepted") or 0)>0}
            for e in items:
                p, rid = e["provider"], e["release"]
                key = (p, e["cat"])
                if "referenceRelease" in a:
                    key = (*key, key in accepted)
                code = symbols.setdefault(key, len(symbols))
                if code not in compact_items:
                    compact_items.append(code)
                meta = detail["releases"]
                if rid not in meta:
                    prov = provenance[rid]
                    for field in ("examples", "redirects"):
                        prov.pop(field, None)
                    meta[rid] = dict(provenance=prov)
                    providers[p]["releases"] += 1
                for k in ("u", "m", "provider", "assembly", "producer", "origin", "version"):
                    if k in e:
                        meta[rid][k] = e.pop(k)
                for k in e["why"]:
                    seen_rules.add((p, k))
                    ex = providers[p]["examples"].setdefault(k, {})
                    if f not in ex or s.get("selected"):
                        ex[f] = int(t)
            mini[f] = compact_items
        # One count per primary species, irrespective of releases, classes or assemblies.
        for p, k in sorted(seen_rules):
            counts = providers[p]["ruleCounts"]
            counts[k] = counts.get(k, 0) + 1
        for p in {p for p, _ in seen_rules}:
            providers[p]["taxa"].add(s["taxon_id"])
            providers[p]["speciesCount"] += 1
            providers[p]["single"] = int(t) if providers[p]["speciesCount"] == 1 else None
        s["features"] = mini
        if s.get("selected"):
            s["detail"] = detail
        else:
            shards[int(t) % len(shards)][t] = detail
    a["providers"] = {k: p for k, p in providers.items() if p["releases"]}
    for p in a["providers"].values():
        p["taxa"] = sorted(p["taxa"])
    for tier in a["tiers"]:
        for case in tier["examples"]:
            p, rule = case["provider"], case["rule"]
            case["count"] = providers[p]["ruleCounts"][rule]
            if a["rules"][rule][2] != tier["id"]:
                raise ValueError(f"Wrong evidence tier for {p} / {rule}")
        tier["examples"].sort(key=lambda case: -case["count"])
    a["symbols"] = [dict(provider=key[0], cat=key[1], **({"accepted":key[2]} if len(key)==3 else {}))
                    for key in symbols]
    a["shards"] = []
    for i, shard in enumerate(shards):
        raw = compact(shard).encode()
        digest = hashlib.sha256(raw).hexdigest()[:16]
        a["shards"].append(digest)
        path = directory / f"{i}.js"
        prefix = f'loadEvidenceShard({i},"{digest}","'
        # zlib varies by OS. If uncompressed bytes match, reuse the stream.
        if path.exists():
            prior = path.read_text()
            if (
                prior.startswith(prefix)
                and gzip.decompress(base64.b64decode(prior[len(prefix) : -4])) == raw
            ):
                continue
        code = base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode()
        path.write_text(prefix + code + '");\n')
    return a


def export_registries(db, a, plan):
    SITE.mkdir(parents=True, exist_ok=True)
    for name, value in [
        ("project-taxonomy", taxonomy(db)),
        ("genomic-classes", classes(db)),
        ("planning-features", plan),
    ]:
        write(SITE / (name + ".json"), value)
    output = io.StringIO()
    fields = ["ncbi_taxid", "scientific_name", "display_name", "taxon_id",
              "has_annotations", "has_evaluations", "timetree_match"]
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(fields)
    writer.writerows(db.execute("""select s.ncbi_taxid,scientific_name,display_name,s.taxon_id,
        p.has_annotations,p.has_evaluations,timetree_match from species s
        join primary_species p using(ncbi_taxid) order by s.ncbi_taxid"""))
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
        writer.writerow("ncbi_taxid species taxon_id role selected focal_ncbi_taxid radius_myr".split())
        writer.writerows(db.execute("""select h.ncbi_taxid,s.scientific_name,s.taxon_id,h.role,
          selected,focal_ncbi_taxid,cast(radius_myr as integer)
          from holdouts h join species s using(ncbi_taxid) order by h.ncbi_taxid"""))


def checkout():
    if WORKING.exists():
        raise FileExistsError(
            "Working copy exists. Preserve or remove it before checkout."
        )
    WORKING.parent.mkdir(parents=True, exist_ok=True)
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
    parser.add_argument("action", choices=["checkout", "commit", "check", "refresh-taxonomy-scope"])
    parser.add_argument("--ncbi", type=Path, default=CACHE/"ncbi/taxa.sqlite",
                        help="Local NCBI taxonomy SQLite for refresh-taxonomy-scope")
    args = parser.parse_args()
    action = args.action
    if action == "checkout":
        checkout()
    elif action == "commit":
        commit()
    elif action == "refresh-taxonomy-scope":
        from annotations.ncbi_taxa import Taxonomy

        if not WORKING.exists():
            raise FileNotFoundError("Run checkout before refreshing taxonomy scope.")
        ncbi = Taxonomy(args.ncbi)
        with connect(WORKING) as working:
            taxonomy_metadata.refresh_ncbi_members(working, ncbi.lineage, ncbi.name)
    else:
        from build import validate_project

        validate_project(connect())
