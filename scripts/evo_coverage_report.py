"""Render the Evo report's public bars from the catalogue used by Evaluations."""
from collections import defaultdict
from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_COLLECTIONS = {"evo-original", "evo1-original"}
# Group collections for display. Collection IDs remain attached to each task,
# so a color never creates a new evaluation or source attribution.
GROUPS = {
    "ag": ("alphagenome-original", "alphagenome2-original"),
    "ntv3": ("ntv3-evals",),
    "carbon": ("carbon-evals",),
    "cx": ("carbonx-evals",),
    "ceno": ("ceno-evals",),
    "deepd": ("deepd-evals",),
    "generator": ("generator-evals", "generator2-evals"),
    "aido": ("aido2-evals",),
    "bot": ("botanic1-evals",),
    "pc": ("plantcad2-zero", "plantcad2-ft"),
    "gc": ("genecad",),
    "gm": ("genosm-evals",),
    "loam": ("loam-evals",),
    "gpn": ("gpn-evals",),
    "sai": ("spliceai-evals", "spliceai2-evals"),
    "rna": ("rnagym",),
    "na": ("nabench",),
    "pg": ("proteingym",),
    "nt-original": ("nt-original", "nt-revised"),
    "bend": ("bend", "bend-original"),
    "cer": ("cerberus-original",),
    "pc1": ("plantcad1",),
}


def keyed(rows):
    return {r["id"]: r for r in rows}


def public_assignments(coverage, row_ids, columns):
    """Yield the public membership of each eligible canonical mixed-row cell."""
    for task in coverage["tasks"]:
        for mapping in task["mappings"]:
            row = mapping["projectRow"]
            if row not in row_ids:
                continue
            for feature, origins in mapping["genomic"].items():
                if feature not in columns:
                    continue
                for collection in mapping["collections"]:
                    if collection not in ORIGINAL_COLLECTIONS:
                        yield row, feature, task, mapping, collection, origins


def audit_report(report, expected, group_for):
    """Reject extra or missing cells, tasks, collection credits and species."""
    actual = set()
    for cell in report["cells"]:
        tags = cell["p"]
        for group, matches in cell.get("mapped", {}).items():
            if set(matches) != set(tags.get(group, ())):
                raise ValueError("Report task list disagrees with its source details.")
            for tid, match in matches.items():
                for eid, populations in match["byCollection"].items():
                    if group_for.get(eid, eid) != group:
                        raise ValueError(f"Report collection {eid} assigned to {group}.")
                    for population in populations:
                        actual.add((cell["row"], cell["col"], tid, eid, population))
        if set(tags) != set(cell.get("mapped", {})):
            raise ValueError("Report public bars lack scoped source details.")
    if actual != expected:
        raise ValueError(f"Report disagrees with public coverage: {len(actual-expected)} extra "
                         f"and {len(expected-actual)} missing assignments.")


def report_payload(payload, atlas):
    source = ROOT / "data/support/research/catalog/evo-coverage-report.json"
    seed = json.loads(source.read_text())
    report, details = seed["data"], seed["row-details"]
    cv = payload["coverage"]
    idx = cv["projectIndex"]
    details["taxonomyMetadata"] = atlas["taxonomy"]["metadata"]
    rows = keyed(idx["rows"])
    collections, documents, citations = (keyed(payload[t]) for t in ("evaluations", "sources", "evidence"))
    tasks, labels = keyed(payload["tasks"]), keyed(cv["features"])
    style = report.pop("providers")
    report["providers"], report["public"] = {}, {}
    group_for = {eid: group for group, ids in GROUPS.items() for eid in ids}
    ordered_columns = keyed(cv["genomicFeatures"])
    report["cols"] = {f: ordered_columns[f]["label"] for f in report["cols"]}
    links = atlas["planning"]["featureMap"]

    cells = {(c["row"], c["col"]): c for c in report["cells"]}
    if not all(c["row"] in rows and c["col"] in report["cols"] for c in cells.values()):
        raise ValueError("Original Evo scope refers to an unknown row or class.")
    if {r for r, _ in cells} != {r["id"] for r in report["rows"]}:
        raise ValueError("The Evo report row set must come from the original Evo audit.")
    supported = {}
    order = {key:i for i,key in enumerate(rows)}
    report["rows"].sort(key=lambda row: order[row["id"]])
    for row in report["rows"]:
        rid = row["id"]
        r = rows[rid]
        row.update(name=r["label"], trail=r["trail"], kind=r["kind"], branch=r["branch"])
        # Species used for annotation counts are exactly those in the public row.
        facts = details["index"][rid]
        path = idx["paths"].get(r["branch"])
        if path:
            domain, division, branch = path["labels"]
            group = path["division"]
            lane = dict(id=group, label=division)
            index_path = [dict(id=r["branch"],label=branch)]
        else:
            domain, group, index_path = "", "unplaced", []
            lane = dict(id=r["lane"],label=r["lane"])
        facts.update(label=r["label"], kind=r["kind"], domain=domain, group=group,
                     displayLabel=" › ".join(dict.fromkeys(r["trail"])),
                     indexDivision=[lane], indexPath=index_path,
                     domainNode=f"domain:{path['domain']}" if path else None,
                     taxonomyNode=(f"species:{r['ids'][0]}" if r["kind"] == "species" else
                                   f"taxon:{r['taxon_id']}" if r.get("taxon_id") else None))
        for f in report["cols"]:
            taxids = [t for t in r["ids"] if any(e.get("cat") in ("T1", "T2")
                      for e in atlas["species"][str(t)]["features"].get(f, ()))]
            if not taxids:
                continue
            key = (rid, f)
            supported[key] = set(taxids)
            c = cells.setdefault(key, dict(row=rid, col=f, e={}, loc={}))
            c["d"] = dict(n=len(taxids), total=len(r["ids"]),
                          examples=[[t, idx["species"][t]["name"]] for t in taxids[:8]])

    for c in cells.values():
        c["p"] = {}
    records = defaultdict(lambda: defaultdict(set))
    expected = set()
    for rid, col, task, m, eid, origins in public_assignments(cv, {r["id"] for r in report["rows"]}, report["cols"]):
        key = (rid, col)
        if key not in cells:
            continue
        tid = task["id"]
        group = group_for.get(eid, eid)
        collection = collections[eid]
        if group not in report["providers"]:
            citation = citations.get(collection["evidence_id"], {})
            doc = documents.get(collection["source_id"], {})
            report["providers"][group] = style.get(group) or dict(
                name=collection["name"], short=collection["name"], g=6,
                url=doc.get("url") or citation.get("url") or "https://eric-czech.github.io/marin-glm/#view=evaluations&mode=collections&suite="+eid,
            )
        # Count source cohorts at their recorded resolution, including an
        # unresolved population. Do not expand a taxon to invented species.
        pop = m["population"] or m["allSpeciesRow"]
        expected.add((rid, col, tid, eid, pop))
        hit = records[key, group, tid]
        hit["fields"].update(labels[f]["label"] for f in origins)
        hit["relations"].update(links[f]["note"] for f in origins if links[f]["kind"]=="related")
        if m.get("speciesId"):
            taxid = m["speciesId"]
            hit["species"].add(idx["species"][taxid]["name"])
            if taxid in supported.get(key, ()):
                hit["shared"].add(idx["species"][taxid]["name"])
        else:
            hit["pops"].add(m["name"])
        if m.get("note"):
            hit["cohorts"].add(f'{m["name"]} — {m["note"].strip()}')
        hit["cols"].add(collection["name"])
        if task["protein"]:
            hit["input"].add("Amino-acid input")
        rec = tasks[tid]
        report["public"].setdefault(tid, dict(name=rec["name"], target=rec["target"],
                                             url=citations[rec["evidence_id"]]["url"]))

    # Store the underlying collection and population pairs for build validation
    # and for an unambiguous bridge back to the public catalogue.
    credited = defaultdict(lambda: defaultdict(set))
    for row, col, tid, eid, pop in sorted(expected):
        credited[(row, col), group_for.get(eid, eid), tid][eid].add(pop)
    for (key, group, tid), match in sorted(records.items()):
        c = cells[key]
        c["p"].setdefault(group, {})[tid] = []
        meta = {k: sorted(match[k]) for k in ("fields","pops","species","shared","cohorts","cols","input","relations")}
        meta["byCollection"] = {eid: sorted(pops) for eid, pops in credited[key,group,tid].items()}
        c.setdefault("mapped", {}).setdefault(group, {})[tid] = meta
    for key in ("dgeb", "dna-foundation", "rna", "bot", "gc"):
        report["providers"].setdefault(key, style[key])
    report["cells"] = list(cells.values())
    audit_report(report, expected, group_for)
    return report, details


def build_evo_report(payload, atlas):
    report, details = report_payload(payload, atlas)
    template = (ROOT / "site/evo-coverage.html").read_text()
    shared = ("taxonomy-metadata.js", "project-index.js")
    template = template.replace("/*__PROJECT_INDEX__*/", "\n".join(
        (ROOT / "site" / name).read_text() for name in shared
    ))
    template = template.replace("/*__TAXONOMY_STYLE__*/", (ROOT / "site/taxonomy-metadata.css").read_text())
    for marker, data in (("DATA", report), ("ROW_DETAILS", details)):
        value = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
        template = template.replace(f"__EVO_COVERAGE_{marker}__", value)
    (ROOT / "reports/evo-evaluation-coverage.html").write_text(template)
