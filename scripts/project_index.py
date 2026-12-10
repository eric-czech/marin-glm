"""Compile all matrix row memberships from the taxonomy, at species resolution."""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/support/site"


def read(path):
    return json.loads((DATA / path).read_text())


def build_index(coverage, atlas):
    definition = read("project-taxonomy.json")
    with gzip.open(DATA / "project-species.tsv.gz", "rt") as stream:
        species = {int(s["ncbi_taxid"]): s for s in csv.DictReader(stream, delimiter="\t")}
    branches = definition["branches"]
    clades = definition["clades"]
    rules = definition["matrix"]
    picks = {p["ncbi_taxid"]: (p, i) for choices in definition["representatives"].values()
             for i, p in enumerate(choices)}
    rows, broad, details = {}, {}, {}
    by_id = {}
    leaf_ids = {}
    old = {r["id"]: r for r in coverage["presentation"]["views"]["allSpecies"]["rows"]}
    for task in coverage["tasks"]:
        for m in task["mappings"]:
            if m.get("speciesId"):
                lab = leaf_ids.setdefault(m["speciesId"], m["allSpeciesRow"])
                assert lab == m["allSpeciesRow"]

    def make(dest, rid, label, branch, path, lane, sub="", hint="", kind="group"):
        trail = list(dict.fromkeys(x for x in [*path, sub, label] if x))
        return dest.setdefault(rid, dict(id=rid,label=label,branch=branch,trail=trail,
                                         lane=lane,sub=sub,hint=hint,kind=kind,ids=[]))

    def label(t):
        return species[t]["display_name"] or species[t]["scientific_name"]

    def add(t, name, key, row, parent, uid, common, order, alias=""):
        assert t not in by_id
        by_id[t] = row["id"],parent["id"]
        if not key:
            return
        entry = atlas["species"][key]
        assert t == int(entry["ncbi_taxid"]) and entry.get("ref", False) == (t in leaf_ids), (t, key, entry.get("ref"), leaf_ids.get(t))
        row["ids"].append(t)
        parent["ids"].append(t)
        details[t] = dict(name=name,label=common,key=key,clade_id=uid,
                          id=leaf_ids.get(t,"taxid-"+str(t)),order=order,alias=alias)
        entry["row"] = row["id"]
        assert entry["clade_id"] == uid

    members = defaultdict(list)
    for t, s in species.items():
        members[s["clade_id"]].append(t)

    for uid, u in clades.items():
        b = u["branch"]
        path = branches[b]["path"]
        lane = path[-1]
        hint = path[-2] if len(path) > 2 and b not in ("mammals","fishes","birds") else ""
        if b == "amphibians-reptiles":
            lane = "Amphibians & reptiles"
        parent = make(broad,"clade-"+uid,u["label"],b,path,lane,hint=hint)
        parent["clade_id"] = uid
        special = rules["breakouts"].get(uid,[])
        sub = u["label"] if special else ""
        for t in special:
            focus = make(rows,"focus-"+str(t),label(t),b,path,lane,sub,hint,"species")
            focus["clade_id"] = uid
        rest = make(rows,"group-"+uid,rules["remainderLabels"].get(uid,u["label"]),b,path,lane,sub,hint)
        rest["clade_id"] = uid
        rest["breakouts"] = special
        for t in members[uid]:
            row = rows["focus-"+str(t)] if t in special else rest
            p, pos = picks.get(t,({},0))
            key = str(t)
            ev = atlas["species"][key]
            order = [p.get("tier",3),pos if p else -ev.get("tasks",0),t]
            add(t,species[t]["scientific_name"],key,row,parent,uid,label(t),order,p.get("alias",""))

    # A source that specifies a lineage, a non-species target or synthetic DNA
    # remains at that resolution. It never contributes to named species counts.
    misc = {}
    for rid, legacy in old.items():
        if legacy["kind"]=="species" or rid in leaf_ids.values():
            continue
        kind = legacy["kind"]
        lane = "Species unspecified" if kind=="scope" else "Other records"
        label = legacy["label"]
        if kind == "scope":
            scope = legacy["indexPath"][-1]
            branch_id = {"plants": "green-plants", "eukaryota": "eukaryotes"}.get(scope["id"], scope["id"])
            label = branches.get(branch_id, scope)["label"]
        make(misc,rid,label,"unplaced",[lane],lane,kind=kind)
    task_ids = defaultdict(set)
    for task in coverage["tasks"]:
        for m in task["mappings"]:
            t = m.get("speciesId")
            if m["allSpeciesRow"] in misc:
                m["projectRow"] = m["cladeRow"] = m["branchRow"] = m["allSpeciesRow"]
            else:
                assert t in details, m
                m["projectRow"],m["cladeRow"] = by_id[t]
                m["branchRow"] = "branch-" + clades[details[t]["clade_id"]]["branch"]
                task_ids[t].add(task["id"])
    assert len(details)==len(atlas["species"])
    for t,facts in details.items():
        assert atlas["species"][facts["key"]].get("tasks",0)==len(task_ids[t]),t
    for r in [*rows.values(),*broad.values()]:
        r["ids"].sort(key=lambda t: details[t]["order"])
    for v in details.values():
        v.pop("order")
    # Row spans require contiguous groups. Preserve source order within each.
    tail = sorted(misc.values(), key=lambda r: r["kind"] != "scope")
    return dict(rows=[*rows.values(),*tail],clades=[*broad.values(),*tail],
                species=details,ancestors={b:v["ancestors"] for b,v in branches.items()},branches={b:v["path"] for b,v in branches.items()})


def check_slices(payload, atlas):
    """Fail closed if the published and derived evaluation policies drift."""
    records = {int(s["ncbi_taxid"]): s for s in atlas["species"].values()}
    tasks = {t["id"]: t for t in payload["coverage"]["tasks"]}
    for s in payload["policy_selections"]:
        tid = s["species_ncbi_taxid"]
        rec = records.get(tid, {})
        if not rec.get("selected") or rec.get("role") != s["distribution"]:
            raise ValueError("Published species role disagrees with atlas: " + s["id"])
        if not any(a["protocol"] == s["protocol_id"] and s["evaluation_id"] in a["collections"]
                   for m in tasks[s["task_id"]]["mappings"] if m.get("speciesId") == tid
                   for a in m["trainingAssignments"]):
            raise ValueError("Missing species-specific protocol assignment: " + s["id"])



def check_genomic_coverage(coverage, atlas):
    """Validate all species, class and collection assignments in Derived Evaluations."""
    index = coverage["projectIndex"]
    rows = {r["id"]: set(r["ids"]) for r in index["rows"]}
    clades = {r["id"]: set(r["ids"]) for r in index["clades"]}
    selected = {int(t) for t, s in atlas["species"].items() if s.get("selected")}
    primary = set(atlas["features"])
    expected = defaultdict(lambda: (set(), set()))
    for task in coverage["tasks"]:
        for m in task["mappings"]:
            t = m.get("speciesId")
            if t in index["species"] and (t not in rows[m["projectRow"]] or t not in clades[m["cladeRow"]]):
                raise ValueError(f"Evaluation taxonomy disagreement: {task['id']} / {t}")
            if not m["evaluated"] and m["genomic"]:
                raise ValueError(f"Non-evaluated population has a coverage assignment: {task['id']} / {t}")
            if t not in selected:
                continue
            for feature, origins in m["genomic"].items():
                if feature in primary:
                    fs, collections = expected[task["id"], str(t), feature]
                    fs.update(origins)
                    collections.update(m["collections"])
    derived = {}
    for task in atlas["planning"]["tasks"]:
        for t, classes in task["species"].items():
            for feature, origins in classes.items():
                derived[task["id"], t, feature] = (set(origins), set(task["collections"][t][feature]))
    if derived != dict(expected):
        raise ValueError("Derived evaluations disagree with public genomic assignments.")
