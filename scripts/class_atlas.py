"""Rebuild the twelve-class atlas from count caches and private TimeTree inputs.

The original reservation and genome-distance decisions are invariant.
Only public donor identities and categorical gap comparisons enter the atlas.
"""

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOCAL = ROOT / "data/support/local/archives"


def load(p):
    return json.loads(p.read_text())


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def tree_pairs(tree, refs, held):
    tokens = iter(re.findall(r"[(),:;]|'[^']*'|[^(),:;\s]+", tree))
    pairs = defaultdict(dict)
    aliases = {
        "Pisum sativum": "Lathyrus oleraceus",
        "Citrus trifoliata": "Poncirus trifoliata",
        "Citrus x clementina": "Citrus clementina",
        "Sinorhizobium meliloti": "Ensifer meliloti",
        "Ostreococcus sp. lucimarinus": "Ostreococcus lucimarinus",
    }
    token = next(tokens)

    def advance():
        nonlocal token
        token = next(tokens, None)

    def walk():
        kids = []
        if token == "(":
            advance()
            kids.append(walk())
            while token == ",":
                advance()
                kids.append(walk())
            assert token == ")"
            advance()
        name = ""
        if token not in (":", ",", ")", ";", None):
            name = token.strip("'").replace("_", " ")
            advance()
        length = 0
        if token == ":":
            advance()
            length = float(token)
            advance()
        if kids:
            height = max(x for x, _ in kids)
            leaves = set().union(*(s for h, s in kids))
            for _, left in kids:
                for t in held & left:
                    vals = pairs[t]
                    for other in leaves - left:
                        if other not in vals or height < vals[other]:
                            vals[other] = round(height, 5)
        else:
            height = 0
            if name not in refs and name not in aliases:
                name = " ".join(name.split()[:2])
            ident = refs.get(aliases.get(name, name))
            leaves = {ident} if ident else set()
        return height + length, leaves

    _, mapped = walk()
    assert held <= mapped, held - mapped
    return pairs, mapped


def rebuild(cache, old_ages):
    a = load(cache / "original.json")
    S = a["species"]
    rec = {s["ncbi_taxid"]: s for s in S.values()}
    held = {t for t, s in rec.items() if s.get("owner")}
    reg = load(DATA / "support/site/genomic-classes.json")
    features = a["features"] = [c["id"] for c in reg["classes"][1:]]
    taxonomy = load(DATA / "support/site/project-taxonomy.json")

    def branch(t):
        return taxonomy["clades"][rec[t]["clade_id"]]["branch"]

    def division(t):
        return (
            taxonomy["branches"][branch(t)]["path"][:2]
            if taxonomy["branches"][branch(t)]["path"][0] == "Eukaryotes"
            else taxonomy["branches"][branch(t)]["path"][:1]
        )

    def native(t, f):
        return {e["k"] for e in rec[t]["features"].get(f, []) if e["s"] == "native"}

    ages = {int(t): {"Genome": d["Genome"]} for t, d in old_ages.items()}
    regdata = defaultdict(list)
    for p in sorted((cache / "reg").glob("*.json")):
        for name, feature, e in load(p):
            regdata[name].append((feature, e))
    # Never transfer an unsplit count to either of its new children.
    for name, s in S.items():
        old = s.get("features", {})
        new = defaultdict(list)
        file = cache / "counts" / (str(s["ncbi_taxid"]) + ".json")
        if file.exists():
            doc = load(file)
            for f, (r, w, b) in doc["counts"].items():
                origin = "RefSeq" if s["acc"].startswith("GCF") else "GenBank"
                new[f].append(
                    dict(
                        m=origin + " · " + s["acc"] + " · GFF3",
                        u=doc["url"],
                        k="Gene model",
                        s="native",
                        n=r,
                        t=w,
                        full=b,
                        unit="regions",
                        bound=doc["bound"],
                    )
                )
        for f, source in regdata[name]:
            e = dict(source)
            if e["k"] in ("Phytozome", "Ensembl", "GENCODE"):
                e["k"] = "Gene model"
            new[f].append(e)
        for key in ("CDS", "Promoter", "Enhancer", "UTR"):
            for e in old.get(key, []):
                fam = e["k"]
                if key == "UTR":
                    if fam == "UTR model" or fam == "viral UTR":
                        continue
                    ids = (
                        ["5utr", "3utr"]
                        if fam in ("SEnd-seq", "halo-ends", "transcript ends Saccharomyces cerevisiae")
                        else ["5utr"]
                    )
                else:
                    ids = [key.lower()]
                for f in ids:
                    if key == "CDS" and fam == "CDS model":
                        if new[f] or "feature_table" in e["u"]:
                            continue
                        fam = "Gene model"
                    if any(
                        x["k"] == fam and (x["u"] == e["u"] or fam in ("EPD", "SCREEN", "Smar2C2"))
                        for x in new[f]
                    ):
                        continue
                    e2 = {k: v for k, v in e.items() if k not in ("b", "t", "full", "bound")}
                    e2["k"] = fam
                    if fam == "PPD":
                        e2["m"] = e2["m"].replace("Recover native coordinates for long windows.", "Fragment release.")
                    if name == "Glycine max" and fam == "Smar2C2":
                        e2["m"] = "Smar2C2 · Wm82.a4.v1 · raw data only in GEO"
                    new[f].append(e2)
        if name in ("Canis lupus", "Bubalus bubalis", "Rattus norvegicus"):
            new["silencer"].append(
                dict(
                    s="subset",
                    k="SilencerDB",
                    m="SilencerDB · isolated literature records",
                    u="https://academic.oup.com/nar/article/49/D1/D221/5921294",
                )
            )
        # Stable primary source within species and class. Never sum over builds.
        priority = {"EPD": 0, "Ss-STARR": 0, "Plant STARR": 0, "SCREEN": 1, "Villar": 2}
        for f, es in new.items():
            es.sort(
                key=lambda e: (
                    e["s"] != "native",
                    "t" not in e,
                    priority.get(e["k"], 3),
                    e.get("n") is None,
                )
            )
        s["features"] = {f: new[f] for f in features if new[f]}
        if s.get("owner"):
            s["near"] = {"Genome": s["near"]["Genome"]}
    refs = {n: s["ncbi_taxid"] for n, s in S.items() if s.get("placed")}
    pairs, mapped = tree_pairs((cache / "tree.nwk").read_text(), refs, held)
    a["labelPool"] = sum(bool(rec[t].get("genome")) for t in mapped - held)
    a["labelUnplaced"] = sorted(set(refs.values()) - mapped)
    donors = defaultdict(set)
    for t in mapped:
        if not rec[t].get("genome"):
            continue
        for f in features:
            for fam in native(t, f):
                donors[f, fam].add(t)
    for t in held:
        s = rec[t]
        for f in features:
            for fam in sorted(native(t, f)):
                candidates = donors[f, fam] & pairs[t].keys()
                kept = candidates - held
                restored = kept | {
                    v for v in candidates & held if rec[v]["owner"] == s["owner"] and v != s["owner"]
                }
                link = {"k": fam}
                ds = []
                for prop, options in [
                    ("donor", kept),
                    ("before", restored),
                    ("reference", {v for v in kept if rec[v].get("ref")}),
                ]:
                    if options:
                        pick = min(
                            options,
                            key=lambda v: (
                                round(pairs[t][v], 4),
                                not rec[v].get("ref"),
                                not rec[v].get("acc", "").startswith("GCF"),
                                v,
                            ),
                        )
                        link[prop] = pick
                        ds.append(pairs[t][pick])
                    else:
                        ds.append(None)
                link["widened"] = ds[0] is not None and ds[1] + 1e-4 < ds[0]
                ages[t].setdefault(f, {})[fam] = ds
                s["near"].setdefault(f, []).append(link)
    ids = [t for t in held if rec[t]["owner"] == t and rec[t]["role"] == "ID"]

    def similar(x, y):
        return abs(x - y) <= 5 or max(x, y) <= 1.5 * min(x, y)

    def gap(x, y):
        return abs(math.log1p(x) - math.log1p(y))

    for t in held:
        s = rec[t]
        if s["role"] != "OD":
            continue
        for f in features:
            for link in s["near"].get(f, []):
                if not link.get("donor"):
                    continue
                fam = link["k"]
                dist = ages[t][f][fam][0]
                genome = ages[t]["Genome"]["Genome"][0]
                candidates = []
                for i in ids:
                    if division(i) != division(t):
                        continue
                    d = ages[i].get(f, {}).get(fam, [None])[0]
                    if d is None:
                        continue
                    g = ages[i]["Genome"]["Genome"][0]
                    candidates.append(
                        (
                            not similar(d, dist),
                            not similar(g, genome),
                            rec[i]["clade_id"] != s["clade_id"],
                            branch(i) != branch(t),
                            gap(dist, d) + gap(genome, g),
                            i,
                        )
                    )
                if candidates:
                    miss, gm, *_, i = min(candidates)
                    link.update(id=i, matched=not miss, genomeMatched=not gm)
    return a, ages


if __name__ == "__main__":
    base = Path(sys.argv[1])
    old = json.loads(Path(sys.argv[2]).read_text().removeprefix("window.annotationAges=").rstrip(";\n"))
    a, ages = rebuild(base, old)
    LOCAL.mkdir(exist_ok=True, parents=True)
    (LOCAL / "annotation-age-v3.js").write_text("window.annotationAges=" + compact(ages) + ";\n")
    # Keep a reviewable per-species diff and a compact, self-contained site.
    lines = ",\n".join(compact(name) + ":" + compact(data) for name, data in a["species"].items())
    a["species"] = "__SPECIES__"
    (DATA / "support/cache/annotation-atlas.json").write_text(
        compact(a).replace('"__SPECIES__"', "{\n" + lines + "\n}") + "\n"
    )
