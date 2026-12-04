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
        species = {int(s["taxid"]): s for s in csv.DictReader(stream, delimiter="\t")}
    branches = definition["branches"]
    units = definition["units"]
    rules = definition["matrix"]
    picks = {p["taxid"]: (p, i) for choices in definition["representatives"].values()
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
        p, _ = picks.get(t, ({},0))
        return p.get("label") or p.get("alias") or species[t]["scientific_name"]

    def add(t, name, key, row, parent, uid, common, order, alias=""):
        assert t not in by_id
        by_id[t] = row["id"],parent["id"]
        if not key:
            return
        entry = atlas["species"][key]
        assert t == int(entry["tax"]) and entry.get("ref", False) == (t in leaf_ids), (t, key, entry.get("ref"), leaf_ids.get(t))
        row["ids"].append(t)
        parent["ids"].append(t)
        details[t] = dict(name=name,label=common,key=key,unit=uid,
                          id=leaf_ids.get(t,"taxid-"+str(t)),order=order,alias=alias)
        entry["row"] = row["id"]
        entry["unit"] = uid

    members = defaultdict(list)
    for t, s in species.items():
        members[s["unit"]].append(t)

    for uid, u in units.items():
        b = u["branch"]
        path = branches[b]["path"]
        sub = rules["subgroups"].get(uid,"")
        lane, hint = path[-1],""
        if lane == u["label"] and len(path)>1:
            lane = path[-2]
        if b == "amphibians-reptiles":
            lane = "Amphibians & reptiles"
        if b in ("arthropods","other-eukaryotes"):
            hint = path[-2]
        if lane in ("Monocots","Eudicots"):
            hint = "Flowering plants"
        if lane in ("Asterids","Rosids"):
            hint = "Eudicots"
        if b == "fungi":
            if " / " in u["label"]:
                sub = u["label"].split(" / ")[0]
            elif uid in ("other-ascomycetes","other-basidiomycetes"):
                sub = u["label"].split()[-1].capitalize()
        if b in rules["branchRollups"]:
            lane = path[0]
            sub = "Proteobacteria" if b == "proteobacteria" else ""
        parent = make(broad,"unit-"+uid,u["label"],b,path,path[-1] if len(path)>1 and path[-1]!=u["label"] else lane)
        special = rules["breakouts"].get(uid,[])
        for t in special:
            make(rows,"focus-"+str(t),label(t),b,path,lane,sub,hint,"species")
        if b in rules["branchRollups"]:
            rest = make(rows,"pool-"+b,rules["branchRollups"][b] if b!="archaea" else "All archaea",b,path,lane,sub,hint)
        else:
            rest = make(rows,"group-"+uid,rules["remainderLabels"].get(uid,u["label"].split(" / ")[-1]),b,path,lane,sub,hint)
        for t in members[uid]:
            row = rows["focus-"+str(t)] if t in special else rest
            p, pos = picks.get(t,({},0))
            key = species[t]["atlas_key"]
            if not key and species[t]["scientific_name"] in atlas["species"]:
                key = species[t]["scientific_name"]
            ev = atlas["species"].get(key,{})
            order = [p.get("tier",3),pos if p else -ev.get("tasks",0),t]
            add(t,species[t]["scientific_name"],key,row,parent,uid,label(t),order,p.get("alias",""))
            row["screen"] = row.get("screen",0) + ("G" in species[t]["evidence"])
    # The E. coli breakout follows the rest of its branch in taxonomy order.
    cols = list(rows)
    cols.remove("focus-562")
    cols.insert(cols.index("pool-proteobacteria"),"focus-562")
    rows = {rid:rows[rid] for rid in cols}

    for v in definition["viralReferences"]:
        title = v["genome"] + " viruses"
        rid = "viral-"+v["genome"].lower()
        r = make(rows,rid,title,"viruses",["Viruses"],"Viruses")
        g = make(broad,rid,title,"viruses",["Viruses"],"Viruses")
        t = v["taxid"]
        add(t,v["atlasKey"],v["atlasKey"],r,g,rid,v["label"],[1,0,t])

    # A source that specifies a lineage, a non-species target or synthetic DNA
    # remains at that resolution. It never contributes to named species counts.
    misc = {}
    for rid, legacy in old.items():
        if legacy["kind"]=="species":
            continue
        kind = legacy["kind"]
        lineage = [n["label"] for n in legacy["indexPath"]]
        lane = "Species unspecified" if kind=="scope" else "Other records"
        label = lineage[-1] if kind=="scope" else legacy["label"]
        label = "Eukaryotes" if label=="Eukaryota" else label
        make(misc,rid,label,"unplaced",[lane],lane,kind=kind)
    task_ids = defaultdict(set)
    for task in coverage["tasks"]:
        for m in task["mappings"]:
            t = m.get("speciesId")
            if m["allSpeciesRow"] in misc:
                m["projectRow"] = m["unitRow"] = m["allSpeciesRow"]
            else:
                assert t in details, m
                m["projectRow"],m["unitRow"] = by_id[t]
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
    return dict(rows=[*rows.values(),*tail],units=[*broad.values(),*tail],
                species=details,branches={b:v["path"] for b,v in branches.items()})


def check_slices(payload, atlas):
    """Fail closed if the published and derived evaluation policies drift."""
    records = {int(s["tax"]): s for s in atlas["species"].values()}
    tasks = {t["id"]: t for t in payload["coverage"]["tasks"]}
    for s in payload["policy_selections"]:
        tid = s["species_taxid"]
        rec = records.get(tid, {})
        if (rec.get("owner") != tid or rec.get("role") != s["distribution"]
                or rec["role"] == "OD" and not rec["active"]):
            raise ValueError("Published species role disagrees with atlas: " + s["id"])
        if not any(a["protocol"] == s["protocol_id"] and s["evaluation_id"] in a["collections"]
                   for m in tasks[s["task_id"]]["mappings"] if m.get("speciesId") == tid
                   for a in m["trainingAssignments"]):
            raise ValueError("Missing species-specific protocol assignment: " + s["id"])
