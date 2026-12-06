"""Census of species with annotated reference assemblies in the NCBI snapshots."""

import collections
import gzip
import json
import re
from pathlib import Path

import project
from annotations.ncbi_taxa import named_species
from annotations.bulk import CACHE, gff_counts, executable

BASE = CACHE / "ncbi"


def census(viral=False):
    db = project.connect()
    prior = {t for (t,) in db.execute("select ncbi_taxid from species")}
    focus = {t for (t,) in db.execute("select ncbi_taxid from primary_species")}
    seen = {(p, acc) for p, acc in db.execute("select provider_id,assembly_id from releases")}
    names = {}
    import tarfile

    with tarfile.open(BASE / "taxdump.gz") as tax:
        for line in tax.extractfile("names.dmp"):
            if b"\tscientific name\t" not in line:
                continue
            parts = line.split(b"\t|\t", 2)
            names[int(parts[0])] = parts[1].decode()
    candidates = {}
    for source in ("RefSeq",) if viral else ("RefSeq", "GenBank"):
        with gzip.open(BASE / (source.lower() + ".gz"), "rt") as h:
            for line in h:
                if line.startswith("#"):
                    continue
                row = line.rstrip().split("\t")
                if row[13] != "Full" or row[10] != "latest" or not row[34].isdigit() or not int(row[34]):
                    continue
                t = int(row[6])
                name = names.get(t, row[7])
                # Exclude placeholders for unclassified assemblies and MAGs.
                if viral and row[24] != "viral":
                    continue
                if not viral and (row[24] == "viral" or t not in prior and not named_species(name)):
                    continue
                if not row[19].startswith("https://"):
                    continue
                key = (source, t)
                rank = (
                    row[4] == "reference genome",
                    row[11] in ("Complete Genome", "Chromosome"),
                    row[33],
                    int(row[34]),
                    row[0],
                )
                if key not in candidates or rank > candidates[key][0]:
                    candidates[key] = (rank, row)
    selected = []
    for (source, t), (rank, row) in candidates.items():
        if (source, row[0]) in seen and not viral:
            continue
        if source == "GenBank" and ("RefSeq", t) in candidates:
            other = candidates[("RefSeq", t)][1]
            if row[24] in ["bacteria", "archaea"] or row[17] == other[0] and row[31] == other[31]:
                continue
        base = row[19].rstrip("/")
        selected.append(
            dict(
                t=t,
                species=names.get(t, row[7]),
                source=source,
                acc=row[0],
                name=row[15],
                group=row[24],
                bioproject=row[1],
                known=t in focus,
                new=t not in prior,
                producer=row[31] if row[31] != "na" else row[16],
                annotation=row[32],
                date=row[33],
                genes=int(row[34]),
                url=base + "/" + base.split("/")[-1] + "_genomic.gff.gz",
            )
        )
    selected.sort(key=lambda s: (not s["known"], s["source"] != "RefSeq", s["t"]))
    with gzip.open(BASE / ("viral.gz" if viral else "manifest.gz"), "wt") as h:
        for item in selected:
            print(project.compact(item), file=h)
    print(
        len(selected),
        collections.Counter((s["source"], s["group"]) for s in selected),
        "new",
        sum(s["new"] for s in selected),
    )


def collect(outfile, manifest="manifest", workers=5):
    import concurrent.futures as futures
    import subprocess
    import time
    import tempfile
    from annotations.bulk import rules

    executable()
    rules()
    result = BASE / (outfile + ".gz")
    done = set()
    if result.exists():
        with gzip.open(result, "rt") as src:
            for line in src:
                done.add(json.loads(line)["release"]["assembly_id"])
    staging = BASE / "tmp"
    staging.mkdir(exist_ok=True)
    queue = []
    with gzip.open(BASE / (manifest + ".gz"), "rt") as src:
        for line in src:
            item = json.loads(line)
            if item["acc"] not in done:
                queue.append(item)

    def one(item):
        source, acc, t = item["source"], item["acc"], item["t"]
        url = item["url"]
        with tempfile.TemporaryDirectory(dir=staging) as tmp:
            raw = Path(tmp) / "gff.gz"
            p = subprocess.run(
                ["curl", "-sSfL", "--connect-timeout", "15", "--max-time", "240", url, "-o", raw],
                capture_output=True,
            )
            if p.returncode:
                raise ValueError(p.stderr.decode().strip())
            with gzip.open(raw, "rb") as h:
                head = h.read(10000)
            if not head.startswith(b"##gff-version 3"):
                raise ValueError("Unexpected format")
            bound = re.search(rb"#!genome-build-accession [^\n]*?(GC[AF]_\d+\.\d+)", head)
            if bound and bound.group(1).decode() != acc:
                raise ValueError("Assembly mismatch")
            prov = {"basis": "native GFF3"}
            if item.get("bioproject") and item["bioproject"] != "na":
                prov["projects"] = [item["bioproject"]]
            report = None
            if item["group"] not in ("bacteria", "archaea", "viral"):
                report = Path(tmp) / "report"
                file = url.replace("_genomic.gff.gz", "_assembly_report.txt")
                subprocess.run(
                    ["curl", "-fsSL", "--max-time", "180", file, "-o", report],
                    check=True,
                    capture_output=True,
                )
                prov["inputs"] = {file: project.sha(report)}
            submit = item["producer"]
            producer = (
                "JGI"
                if ("Joint Genome Institute" in submit or "JGI" in submit or "1000 Fungal Genome" in submit)
                else submit
            )
            # Qualified statements must come from this provider's record or release.
            remap = {"open.gnomon": "ref.gnomon"}
            if item["group"] in ("bacteria", "archaea") and (
                "PGAP" in item["annotation"] or b"PGAP" in head
            ):
                remap["open.origin"] = "ref.pgap"
            if source == "RefSeq" and item["group"] == "viral":
                remap[("cds", "open.origin")] = "ref.virus"
            if item.get("study"):
                study = item["study"]
                prov["method"] = study["method"]
                prov["project_url"] = study["url"]
                for f in study.get("features", ("cds", "intron", "5utr", "3utr")):
                    remap[f, "open.origin"] = study["rule"]
                for f, r in study.get("rna_rules", {}).items():
                    remap[f, "open.origin"] = r
                if study.get("donor"):
                    prov["donor"] = study["donor"]
            families = BASE / "families.tsv"
            counts = gff_counts(
                raw,
                source,
                producer,
                "ncbi" if source == "RefSeq" else "submitted",
                verified=BASE / "verified" / str(t),
                remap=remap,
                sizes=report,
                families=families if families.exists() else None,
                extra_rules={"exclude.rna_type": 4, "ref.gnomon": 3, "ref.pgap": 3, "ref.virus": 3},
            )
            rid = source[:2].lower() + acc[4:]
            release = dict(
                id=rid,
                ncbi_taxid=t,
                assembly_id=acc,
                provider_id=source,
                name=item["annotation"],
                version=item["date"],
                producer=submit,
                url=url,
                sha256=project.sha(raw),
                origin_id=rid,
                provenance=prov,
            )
            return dict(
                release=release, counts=counts, scientific_name=item["species"], assembly_name=item["name"]
            )

    # Bound both outstanding requests and in-flight files. Restart by accession.
    with futures.ThreadPoolExecutor(workers) as pool, (BASE / (outfile + ".errors")).open("w") as errors:
        count = fail = 0
        start = time.time()

        def task(i):
            try:
                return one(i)
            except Exception as e:
                return i["acc"] + " " + str(e)

        jobs = {pool.submit(task, i) for i in queue}
        for job in futures.as_completed(jobs):
            val = job.result()
            if isinstance(val, str):
                fail += 1
                print(val, file=errors, flush=True)
            else:
                with result.open("ab") as h:
                    h.write(gzip.compress((project.compact(val) + "\n").encode(), compresslevel=3))
            count += 1
            if count % 100 == 0 or count == len(jobs):
                print(count, len(jobs), fail, int(time.time() - start), flush=True)
