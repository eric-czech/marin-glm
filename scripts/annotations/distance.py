"""Recompute class-specific gaps while retaining the broader genome-screen results."""

import json, gzip, math
from collections import defaultdict
from class_atlas import tree_pairs
from project import ROOT, config, compact, taxonomy

TT = ROOT / "data/support/local/timetree"


def compare(db, added, *, date):
    species = {
        s["ncbi_taxid"]: dict(s) for s in db.execute("select * from species where reviewed")
    }
    contexts = {t: json.loads(s["context"]) for t, s in species.items()}
    held = {s["ncbi_taxid"]: dict(s) for s in db.execute("select * from holdouts")}
    focal = {t: h for t, h in held.items() if t == h["focal_ncbi_taxid"]}
    names = json.load(gzip.open(TT / "syns.gz"))
    names.update({s["scientific_name"]: t for t, s in species.items()})
    names.update({s["atlas_key"]: t for t, s in species.items() if s["atlas_key"]})
    tree = (TT / "review2.nwk").read_text()
    pairs, placed = tree_pairs(tree, names, set(held))
    # A pruned export may omit a tip present in a prior TimeTree export.
    previous, mapped = tree_pairs((TT / "tree.nwk").read_text(), names, set(held))
    missing = mapped - placed
    for t in held:
        for q in missing:
            pairs[t][q] = previous[t][q]
    placed |= missing
    for t in added:
        contexts[t].update(placed=t in placed, genome=t in placed)
        owners = [
            f for f, h in focal.items() if pairs[f].get(t, math.inf) < h["radius_myr"]
        ]
        if owners:
            # Changes to the genome comparison and focal buffers need explicit adjudication.
            raise ValueError(
                f"New relative {t} must be reserved with {owners} before release"
            )
    for t, h in focal.items():
        intruders = [
            q
            for q, d in pairs[t].items()
            if d < h["radius_myr"]
            and q not in held
            and contexts.get(q, {}).get("genome")
        ]
        if intruders:
            raise ValueError((t, intruders))
    old = json.loads(
        (TT / "annotation-age-v3.js").read_text().split("=", 1)[1].strip().rstrip(";")
    )
    ages = {t: {"Genome": old[str(t)]["Genome"]} for t in held}
    for t in held:
        if any(
            pairs[t].get(q, math.inf) + 0.001 < ages[t]["Genome"]["Genome"][0]
            for q in added
        ):
            raise ValueError(f"Refresh broader genome comparison for {t}")
    grid = defaultdict(set)
    counted = defaultdict(set)
    for row in db.execute("select * from annotation_coverage"):
        tax, feature, best, observed = (
            row["ncbi_taxid"],
            row["feature_id"],
            row["best_tier"],
            row["best_counted_tier"],
        )
        for mode, cutoff in (("T1", 1), ("T12", 2), ("T123", 3)):
            if best and best <= cutoff:
                grid[feature, mode].add(tax)
            if observed and observed <= cutoff:
                counted[feature, mode].add(tax)
    taxonomy_data = taxonomy(db)

    def branch(t):
        return taxonomy_data["clades"][species[t]["clade_id"]]["branch"]

    def lineage(t):
        b = branch(t)
        path = [*taxonomy_data["branches"][b]["ancestors"], b]
        return path[:2] if path[0] == "eukaryotes" else path[:1]

    conf = config(db, "atlas")
    pool = {t for t in placed & species.keys() if contexts[t].get("genome")}
    kept = pool - held.keys()
    conf.update(
        date=date,
        labelPool=len(kept),
        labelUnplaced=sorted(
            t for t, s in contexts.items() if s.get("genome") and t not in placed
        ),
    )
    for unit, d in conf["decisions"].items():
        d["coding"] = sum(
            species[q]["clade_id"] == unit for q in kept & counted["cds", "T123"]
        )
    for t, h in held.items():
        s = contexts[t]
        s["near"] = {"Genome": s["near"]["Genome"]}
        buffer = {
            q
            for q, x in held.items()
            if x["focal_ncbi_taxid"] == h["focal_ncbi_taxid"] and q != x["focal_ncbi_taxid"]
        }
        for f in conf["features"]:
            if t not in grid[f, "T123"]:
                continue
            for mode in ("T1", "T12", "T123"):
                candidates = counted[f, mode] & kept
                restored = candidates | (counted[f, mode] & pool & buffer - {t})
                ds = []
                link = {"k": mode}
                for key, options in [
                    ("donor", candidates),
                    ("before", restored),
                    ("reference", {v for v in candidates if contexts[v].get("ref")}),
                ]:
                    if options:
                        q = min(
                            options,
                            key=lambda q: (
                                round(pairs[t][q], 4),
                                q not in grid[f, "T1"],
                                not contexts[q].get("ref"),
                                q,
                            ),
                        )
                        link[key] = q
                        ds.append(pairs[t][q])
                    else:
                        ds.append(None)
                link["widened"] = ds[0] is not None and ds[1] + 1e-4 < ds[0]
                ages[t].setdefault(f, {})[mode] = ds
                if mode == "T12":
                    initial = ages[t][f]["T1"][0]
                    if (
                        ds[0] is not None
                        and initial is not None
                        and ds[0] + 1e-4 < initial
                    ):
                        link["closer"] = True
                s["near"].setdefault(f, []).append(link)

    def similar(x, y):
        return abs(x - y) <= 5 or max(x, y) <= 1.5 * min(x, y)

    def gap(x, y):
        return abs(math.log1p(x) - math.log1p(y))

    dev = [t for t, h in focal.items() if h["role"] == "ID"]
    for t, h in held.items():
        if h["role"] != "OD":
            continue
        g = ages[t]["Genome"]["Genome"][0]
        for f in conf["features"]:
            for link in contexts[t]["near"].get(f, []):
                k = link["k"]
                for threshold in ("T1", "T12"):
                    if not link.get("donor") or t not in counted[f, threshold]:
                        continue
                    x = ages[t][f][k][0]
                    opts = []
                    for i in dev:
                        if lineage(i) != lineage(t) or i not in counted[f, threshold]:
                            continue
                        y = ages[i].get(f, {}).get(k, [None])[0]
                        if y is None:
                            continue
                        gg = ages[i]["Genome"]["Genome"][0]
                        opts.append(
                            (
                                not similar(x, y),
                                not similar(g, gg),
                                species[t]["clade_id"] != species[i]["clade_id"],
                                branch(t) != branch(i),
                                gap(x, y) + gap(g, gg),
                                i,
                            )
                        )
                    if opts:
                        miss, gm, *_, pick = min(opts)
                        link.setdefault("peers", {})[threshold] = dict(
                            id=pick, matched=not miss, genomeMatched=not gm
                        )
    for t, s in contexts.items():
        db.execute("update species set context=? where ncbi_taxid=?", (compact(s), t))
    db.execute('update detail_settings set value=? where key="atlas"', (compact(conf),))
    return ages
