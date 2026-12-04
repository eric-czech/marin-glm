"""Summarize locally staged reference annotations and split mixed releases."""

import json, re, subprocess, sys
from multiprocessing import get_context
from intervals import CACHE, load_tsv, save, counts, digest


def describe(d):
    u = d["url"]
    label = d["label"].split(" · ")[0]
    filename = u.split("/")[-1]
    submission = (d.get("annotation") or "").removeprefix("Annotation submitted by ")
    producer = ""
    if "ncbi.nlm" in u:
        assembly = d["acc"]
        fam = "ncbi" if label == "RefSeq" or "Pipeline" in submission else "submitted"
        producer = {
            "Dictyostelium discoideum": "dictyBase",
            "Saccharomyces cerevisiae": "SGD",
            "Arabidopsis thaliana": "TAIR / Araport",
        }.get(d["name"], "")
        if not producer and ("Joint Genome Institute" in submission or "JGI" in submission):
            producer = "JGI"
        if not producer and (d.get("annotation") or "").startswith("Annotation submitted by "):
            producer = submission
        if producer == "1000 Fungal Genome Project":
            producer = "JGI"
        if producer == "WTSI" and assembly in {
            "GCA_900617775.1",
            "GCA_900618025.1",
            "GCA_900618005.1",
            "GCA_900618435.1",
        }:
            fam = "helminths"
        if producer == "University of Lausanne" and d["name"].startswith("Timema "):
            fam = "timema"
        if not producer and label == "RefSeq":
            producer = "NCBI"
    elif "phytozome" in u:
        # Preserve reference-specific coordinate namespaces even if chromosomes have generic names.
        assembly = filename.split(".gene.")[0]
        producer = "TAIR / Araport" if "Araport" in filename else "Phytozome release"
        fam = "plant"
    else:
        assembly = re.sub(r"\.\d+\.(gff3|gtf)\.gz$", "", filename.split(".", 1)[1])
        accession = re.search(r"GC[AF]_\d+\.\d+", u)
        if accession:
            assembly = accession.group()
        fam = "gtf" if filename.endswith(".gtf.gz") else "ensembl"
    return d.get("format", fam), d.get("assembly", assembly), d.get("producer", producer)


def run(args):
    i, d = args
    base = CACHE / "models"
    dest = base / f"{i}.json"
    if dest.exists():
        return
    raw = base / f"{i}.gz"
    temp = base / f"{i}.tsv"
    try:
        fmt, assembly, producer = describe(d)
        with temp.open("wb") as out:
            subprocess.run(
                [CACHE / "gff", raw, base / f"{i}.txt", CACHE / "verified" / str(d["tax"]), fmt, producer],
                stdout=out,
                check=True,
            )
        table = load_tsv(temp)
        stats = counts(table)
        sha = digest(raw)
        name = d["label"].split(" · ")[0].replace(" ", "-").lower()
        asset = save(table, f"{name}/{d['tax']}/{sha[:16]}.parquet")
        record = dict(
            **{k: d[k] for k in ("url", "label", "tax")},
            producer=producer,
            assembly=assembly,
            stats=stats,
            asset=asset,
            sha256=sha,
            annotation=d.get("annotation") if "ncbi.nlm" in d["url"] else None,
        )
        dest.with_suffix(".tmp").write_text(json.dumps(record))
        dest.with_suffix(".tmp").replace(dest)
        if i % 40 == 0:
            print(i, flush=True)
    except Exception as e:
        print("FAIL", i, d["name"], str(e), flush=True)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    base = CACHE / "models"
    jobs = json.loads((CACHE / ((sys.argv[2] if len(sys.argv) > 2 else "models") + ".json")).read_text())
    with get_context("spawn").Pool(int(sys.argv[1]), maxtasksperchild=60) as pool:
        list(
            pool.imap_unordered(
                run,
                [
                    (i, j)
                    for i, j in enumerate(jobs, int(sys.argv[3]) if len(sys.argv) > 3 else 0)
                    if (base / f"{i}.gz").exists() and not (base / f"{i}.json").exists()
                ],
            )
        )
