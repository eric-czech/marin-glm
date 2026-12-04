"""One-time reviewed transition from the December 3 inventory to typed evidence.

Refuse to replace a newer snapshot. Subsequent additions use ingest.insert
against an editable checkout and project.commit. Raw inputs are optional for
reading, building or editing the saved inventory.
"""

import gzip, json, re, sys
from ingest import compact, insert, install_rules
import project
from intervals import ROOT, CACHE, digest
from regulatory import FAMILIES
from distance import compare, TT
from overlap import combine
from models import describe

ORIGINAL = "80c40a1ebc68dda944e1c98e95926d78cf9cd77cefb2e02dc4631d5b15c5ce6e"


def read(f):
    return json.loads(f.read_text())


def category(e, f):
    k, s = e["k"], e["s"]
    if s == "remap":
        return "O.foreign"
    if s == "fragment" or s == "cDNA":
        return "O.fragment"
    if s == "proxy":
        return "O.proxy"
    if s == "RNA genome":
        return "O.rna"
    if k in ["SilencerDB", "reported genes", "comparative predictions"]:
        return "O.unlocated"
    if k == "Smar2C2" and "raw data" in e["m"]:
        return "O.raw"
    if k == "Villar" and "turTru1" in e["m"]:
        return "O.dolphin"
    if k == "Villar" and "t" not in e:
        return "O.summary"
    if k in FAMILIES:
        return FAMILIES[k][1]
    if k in ("AUGUSTUS", "Gene model", "viral Promoter", "viral Enhancer"):
        return "P.model"
    if k in ["FAANG", "DANIO-CODE"]:
        return "P.chromatin"
    if k in ["REDfly", "worm reporter", "At STARR", "red-yeast"]:
        return "C.reporter"
    if (
        k in ["RegulonDB", "DBTBS", "Hv-dRNA", "Sa-dRNA", "Tk-dRNA", "Pf-5cap", "YeasTSS"]
        or k.startswith("transcript ends")
        or k in ["SEnd-seq", "halo-ends"]
    ):
        return "C.init" if f == "promoter" else "C.ends"
    raise ValueError(e)


def metadata(t, k, m, u):
    if k == "Villar" and m.startswith("GRCm38.p2 / mm10"):
        return "mm10"
    if k == "Villar" and "candidates, " in m:
        return m.split("candidates, ")[1].split(" · ")[0]
    if k in ("EPD", "Villar", "Smar2C2", "SCREEN", "Ss-STARR") and " · " in m:
        return m.split(" · ")[1]
    if k == "Plant STARR":
        return {
            4577: "B73 RefGen v4",
            4558: "NCBIv3",
            3702: "TAIR10",
            4081: "M82 (preliminary Wang–Lippman assembly)",
        }[t]
    if k == "YeasTSS":
        return m.split(" on ")[-1] if " on " in m else None
    if k == "Villar":
        return m.split(", ")[-1].split(" · ")[0]
    if k == "FANTOM enhancer":
        return "hg19" if t == 9606 else "mm9"
    if k == "FAANG":
        return {9031: "galGal6", 9913: "ARS-UCD1.2", 9823: "Sscrofa11.1"}[t]
    if k == "csRNA":
        return {
            3055: "Chlamydomonas v5.5",
            3218: "Phypa V3",
            3649: "Papaya1.0",
            3702: "TAIR10",
            4513: "ASM32608v1",
            4577: "Zm-B73-REFERENCE-NAM-5.0",
            7227: "dm6",
            88036: "v1.0",
        }[t]
    if k.startswith("transcript ends"):
        return {818: "NC_004663.1", 1718: "ATCC 13032", 4932: "R64-4-1", 1148: "PCC 6803"}.get(t)
    match = re.search(r"GC[FA]_\d+\.\d+", m + u)
    if match:
        return match[0]
    return {
        "Pig repressor": "Sscrofa11.1",
        "At STARR": "TAIR10",
        "Rice STARR": "IRGSP-1.0",
        "Fly silencer": "dm6",
        "RegulonDB": "K-12 MG1655",
        "DBTBS": "168",
        "SEnd-seq": "K-12 MG1655",
        "DANIO-CODE": "GRCz10 / GRCz11",
    }.get(k)


def provider_name(k):
    if k in FAMILIES:
        return FAMILIES[k][0]
    if k.startswith("transcript ends"):
        return k[16:].strip() + " transcript map"
    return {
        "halo-ends": "Haloarchaeal transcript ends",
        "Hv-dRNA": "H. volcanii start map",
        "Sa-dRNA": "Streptomyces start map",
        "Tk-dRNA": "T. kodakarensis start map",
        "Pf-5cap": "Plasmodium 5′ cap atlas",
        "red-yeast": "Red yeast reporter panel",
        "worm reporter": "C. elegans DHS reporter panel",
        "viral Promoter": "RefSeq",
        "viral Enhancer": "RefSeq",
        "Promoter model": "RefSeq",
        "Enhancer model": "Fly STARR",
        "At STARR": "Arabidopsis STARR-seq",
        "AUGUSTUS": "GenArk AUGUSTUS",
        "reported genes": "Genome project summary",
        "comparative predictions": "Red algae comparison",
    }.get(k, k)


def preserved(db, original):
    fresh = {}
    for path in sorted((CACHE / "regulatory").glob("*.json")):
        for d in read(path):
            for f in d["stats"]:
                fresh[
                    d["species"],
                    d["family"],
                    f,
                    d["label"] if d["family"].startswith("transcript ends") else "",
                ] = d
    other = {}
    for name, s in original["species"].items():
        t = s["tax"]
        for f, rows in s["features"].items():
            for e in rows:
                k, m, u = e["k"], e["m"], e["u"]
                if k in ("Gene model", "transcript ends Synechocystis sp. PCC 6803", "Sa-dRNA", "Tk-dRNA"):
                    continue
                code = category(e, f)
                pk = (name, k, f, m if k.startswith("transcript ends") else "")
                if code[0] != "O" and pk in fresh:
                    d = fresh.pop(pk)
                    d.update(tax=t, assembly=metadata(t, k, m, u))
                    if k.startswith("transcript ends"):
                        d["label"] += (
                            " · " + {"5utr": "5′ UTR", "3utr": "3′ UTR", "promoter": "Start sites"}[f]
                        )
                    insert(db, d)
                    continue
                provider = provider_name(k)
                asm = metadata(t, k, m, u) if code != "O.foreign" else None
                key = t, provider, asm, m, u
                record = other.setdefault(
                    key, dict(tax=t, provider=provider, label=m, url=u, assembly=asm, stats={})
                )
                values = {
                    q: e[q]
                    for q in ("n", "t", "full", "unit", "bound")
                    if q in e and (q not in ("t", "full") or code[0] != "O")
                }
                values["why"] = {code: values.get("n")}
                record["stats"][f] = {code[0]: values}
    for d in other.values():
        insert(db, d)
    # Table 1 reports state observations across tissues, not unique loci.
    insert(
        db,
        dict(
            tax=8022,
            provider="FAANG",
            assembly="GCF_013265735.2",
            url="https://pmc.ncbi.nlm.nih.gov/articles/PMC11629980/",
            label="Rainbow trout · active TSS and strong enhancer states · Table 1",
            stats={
                f: {"P": dict(n=n, unit="tissue-state observations", why={"P.chromatin": n})}
                for f, n in [("enhancer", 651095), ("promoter", 496173)]
            },
        ),
    )


def main():
    if digest(project.SNAPSHOT) != ORIGINAL:
        raise RuntimeError("One-time migration only. Snapshot has changed.")
    db = project.connect()
    original = project.atlas(db)
    for table in ("annotation_evidence", "releases", "providers", "annotation_decisions"):
        db.execute("delete from " + table)
    schema = (project.DATA / "schema.sql").read_text()
    db.executescript(
        "DROP VIEW annotation_coverage; DROP TABLE annotation_evidence; PRAGMA user_version=2;"
        + schema[
            schema.index("CREATE TABLE annotation_evidence") : schema.index("CREATE TABLE detail_transfers")
        ]
        + schema[schema.index("CREATE VIEW annotation_coverage") : schema.index("-- Published evaluations")]
    )
    install_rules(db)
    status = ROOT / "data/support/local/annotations/refseq-status.tsv.gz"
    project.put(
        db,
        "detail_assets",
        dict(
            path=status.relative_to(ROOT).as_posix(),
            sha256=digest(status),
            bytes=status.stat().st_size,
            access="local",
            external_url="https://ftp.ncbi.nlm.nih.gov/gene/DATA/gene2refseq.gz",
        ),
    )
    added = {}
    for i, d in enumerate(read(CACHE / "extend.json"), 3000):
        if any("C" in c for c in read(CACHE / f"models/{i}.json")["stats"].values()):
            added[d["tax"]] = d
    added[50954] = dict(name="Talpa occidentalis", acc="GCA_014898055.3", build="MPIMG_talOcc4v2.1")
    for i, (tax, d) in enumerate(sorted(added.items()), len(original["species"])):
        ctx = {k: d[k] for k in ("acc", "annotation", "build") if d.get(k)}
        db.execute(
            "update species set reviewed=1,atlas_order=?,atlas_key=scientific_name,context=? where taxid=? and reviewed=0",
            (i, compact(ctx), tax),
        )
        db.execute("insert or ignore into assemblies values(?,?,?)", (tax, d["acc"], d["build"]))
    roster = {r[0] for r in db.execute("select taxid from species where reviewed")}
    preserved(db, original)
    carbon = set()
    missing = []
    for family, base in [
        ("models", 0),
        ("carbon", 2000),
        ("extend", 3000),
        ("extraCarbon", 4000),
        ("pombase", 5000),
    ]:
        for i, j in enumerate(read(CACHE / (family + ".json")), base):
            if j["tax"] not in roster:
                continue
            dfile = CACHE / f"models/{i}.json"
            if dfile.exists():
                d = read(dfile)
            elif j.get("format") == "carbon" and dfile.with_suffix(".gz").exists():
                f = dfile.with_suffix(".gz")
                with gzip.open(f, "rt") as raw:
                    if any(x.strip() and not x.startswith("#") for x in raw):
                        raise ValueError(i)
                d = dict(**j, sha256=digest(f), stats={"cds": {"O": {"why": {"O.empty": None}}}})
            else:
                missing.append((i, j["name"]))
                continue
            d["provider"] = d["label"].split(" · ")[0]
            if d["provider"] == "Phytozome":
                d["version"] = d["assembly"]
            if d["provider"].startswith("Ensembl"):
                d["provider"] = "Ensembl"
                d["assembly"] = describe(j)[1]
                version = re.search(r"geneset/([0-9_]+)|release-(\d+)", j["url"])
                if version:
                    d["version"] = version[1] or version[2]
            if d["provider"] == "Carbon-A":
                carbon.add(d["tax"])
                for v in d["stats"].values():
                    if "P" in v:
                        v["P"]["why"] = {"P.carbon": v["P"]["n"]}
            if d["producer"] == "TAIR / Araport":
                d["origin"] = "araport11"
            kind = describe(j)[0] if family == "models" else ""
            new = (
                "P." + kind
                if kind in {"helminths", "timema"}
                else "P.jgi"
                if d.get("producer") == "JGI"
                else None
            )
            if new:
                for v in d["stats"].values():
                    if "P" in v:
                        v["P"]["why"] = {new: v["P"]["n"]}
            if i == 195:
                d["producer"] = "NCBI / EcoCyc"
            if d["tax"] == 4896 and d["provider"] in ["RefSeq", "PomBase"]:
                d["origin"] = "pombase-972"
            insert(db, d)
    if missing:
        print("Missing", missing, flush=True)
    for s in original["species"].values():
        if s.get("carbon") and s["tax"] not in carbon:
            insert(
                db,
                dict(
                    provider="Carbon-A",
                    tax=s["tax"],
                    assembly=s["carbon"],
                    label="Carbon-A coverage index",
                    url="https://huggingface.co/spaces/HuggingFaceBio/carbon-a-database-explorer/blob/main/data/coverage.json",
                    stats={"cds": {"O": {"why": {"O.missing": None}}}},
                ),
            )
    for f in sorted((CACHE / "special/results").glob("*.json")):
        d = read(f)
        if d["tax"] in roster:
            insert(db, d)
    combine(db)
    ages = compare(db, added, date="2026-12-04")
    project.validate(db)
    (TT / "annotation-ages.js").write_text("window.annotationAges=" + compact(ages) + ";\n")
    if "--commit" in sys.argv:
        if missing:
            raise ValueError("Incomplete reference refresh")
        project.publish(db, ORIGINAL)
    else:
        db.commit()
        (CACHE / "preview.sqlite").write_bytes(db.serialize())
    print(
        len(roster),
        "reviewed,",
        db.execute("select count(*) from annotation_evidence").fetchone()[0],
        "evidence rows",
    )


if __name__ == "__main__":
    main()
