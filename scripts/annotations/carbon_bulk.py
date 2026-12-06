"""Count discrete Carbon-A CDS calls by species on one versioned assembly.

Run from the project root with PYTHONPATH=scripts. In separate processes run
carbon_bulk.py N and carbon_bulk.py count M (download and count workers).
Use 'alternates' to locate untested assemblies for species without qualifying
calls. Final summaries require the role check in carbon_bulk_roles.py. No probability, DNA or
protein payloads are retrieved. Only derived counts, checksums and provenance
are retained.
"""

import collections
import gzip
import hashlib
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import project

WORK = project.ROOT / "data/support/cache/rna"
API = "https://huggingface.co/api/buckets/HuggingFaceBio/genbank-annotations/tree/"
BASE = "https://huggingface.co/buckets/HuggingFaceBio/genbank-annotations/resolve/"
DIVISIONS = {
    "fungi",
    "invertebrate",
    "plant",
    "protozoa",
    "vertebrate_other",
    "vertebrate_mammalian",
}
# Amino acid codes for all 64 codons sorted in lexical order.
STANDARD = "KNKNTTTTRSRSIIMIQHQHPPPPRRRRLLLLEDEDAAAAGGGGVVVV*Y*YSSSS*CWCLFLF"


def get(url, output, headers=None):
    args = [
        "curl",
        "-fLsS",
        "--connect-timeout",
        "30",
        "--speed-limit",
        "2000",
        "--speed-time",
        "60",
        "--retry",
        "5",
        "--retry-all-errors",
    ]
    if headers:
        args += ["-D", str(headers)]
    subprocess.run(args + [url, "-o", str(output)], check=True)


def catalogue(path):
    if path.exists():
        return
    url = API + "cds?recursive=true&limit=1000"
    page, header = WORK / "catalogue.json", WORK / "headers"
    with path.with_suffix(".part").open("w") as f:
        while url:
            get(url, page, header)
            for row in json.loads(page.read_text()):
                if row["path"].endswith("/annotations.gff3.gz"):
                    print(json.dumps(row), file=f)
            link = re.search(r'link: <([^>]+)>; rel="next"', header.read_text(), re.I)
            url = link[1] if link else None
    path.with_suffix(".part").replace(path)


def plan(fallback=False):
    source = WORK / "carbon.jsonl"
    catalogue(source)
    data = {v["path"].split("/")[2]: v for v in map(json.loads, source.open())}
    db = project.connect()
    known = {
        r[0]
        for r in db.execute("""select distinct r.ncbi_taxid from releases r
        join annotation_evidence a on a.release_id=r.id where r.provider_id='Carbon-A'
        and a.tier_id<=3 and a.regions>0""")
    }
    if fallback:
        previous = jobs()
        sampled = {j["acc"] for j in previous}
        for f in (WORK / "results").iterdir():
            row = json.loads(f.read_text())
            if any(k in ("2", "3") for v in row["counts"].values() for k in v):
                known.add(row["release"]["ncbi_taxid"])
        data = {k: v for k, v in data.items() if k not in sampled and v["size"] > 42}
    initial = {r[0] for r in db.execute("select ncbi_taxid from species")}
    groups = collections.defaultdict(list)
    levels = ["Complete Genome", "Chromosome", "Scaffold", "Contig"]
    with gzip.open(WORK.parent / "ncbi/genbank.gz", "rt") as f:
        for line in f:
            acc = line.split("\t", 1)[0]
            if acc not in data:
                continue
            r = line.strip().split("\t")
            item = data.pop(acc)
            t = int(r[6])
            if t in known:
                continue
            priority = (
                item["size"] <= 42,
                r[13] != "Full",
                r[4] == "na",
                levels.index(r[11]) if r[11] in levels else 4,
                -item["size"],
                acc,
            )
            groups[t].append((priority, dict(t=t, acc=acc, name=r[7], assembly=r[15], file=item)))
    chosen = [min(items, key=lambda a: a[0])[1] for items in groups.values()]
    # Releases superseded between the Carbon and NCBI snapshots rely on
    # the TaxID and versioned assembly supplied by Carbon-A itself.
    chosen.extend(dict(t=None, acc=acc, file=item) for acc, item in data.items())
    chosen.sort(key=lambda j: (j["t"] not in initial, hashlib.sha1(j["acc"].encode()).digest()))
    if fallback:
        print("Additional assemblies", len(chosen))
        chosen = previous + chosen
    (WORK / "jobs.json").write_text(json.dumps(chosen))
    return chosen


def jobs():
    path = WORK / "jobs.json"
    return json.loads(path.read_text()) if path.is_file() else plan()


def paths(job):
    acc = job["acc"]
    return WORK / "in" / acc, WORK / "results" / acc


def fetch(job):
    folder, result = paths(job)
    if (result.is_file() and not job.get("recount")) or (folder / "complete").is_file():
        return
    while sum(1 for _ in (WORK / "in").iterdir()) > 350:
        time.sleep(3)
    folder.mkdir(exist_ok=True)
    url = BASE + job["file"]["path"]
    get(url.replace("annotations.gff3.gz", "metadata.json"), folder / "metadata")
    m = json.loads((folder / "metadata").read_text())
    assert m["genbank_accession"] == job["acc"]
    sha = next(v["sha256"] for v in m["files"] if v["name"] == "annotations.gff3.gz")
    raw = folder / "calls.gz"
    get(url, raw)
    assert (
        raw.stat().st_size == job["file"]["size"] and hashlib.sha256(raw.read_bytes()).hexdigest() == sha
    )
    (folder / "complete").touch()


def downloads(workers):
    for name in ("in", "results"):
        (WORK / name).mkdir(exist_ok=True)
    items = jobs()
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(fetch, j): j for j in items}
        for i, r in enumerate(as_completed(futures)):
            try:
                r.result()
            except Exception as e:
                print("failed", futures[r]["acc"], e, flush=True)
            if (i + 1) % 100 == 0:
                print(i + 1, len(items), flush=True)
    (WORK / "downloaded").touch()


def calculate(job):
    import shutil

    from annotations.bulk import gff_counts

    folder, output = paths(job)
    metadata = folder / "metadata"
    m = json.loads(metadata.read_bytes())
    acc = m["genbank_accession"]
    file = job["file"]
    division = file["path"].split("/")[1]
    p = m["postprocessing"]
    code = p["genetic_code"]
    standard = (
        "".join(code[c] for c in sorted(code)) == STANDARD and not p["genetic_code_confidence_warning"]
    )
    scope = standard and division in DIVISIONS
    sizes = folder / "sizes"
    with sizes.open("w") as stream:
        for contig in m["contigs"]:
            seq = contig["accession"]
            print(
                seq,
                contig["annotated_length_bp"],
                0,
                int(seq in job.get("organelles", ())),
                sep="\t",
                file=stream,
            )
    calls = folder / "calls.gz"
    remap = {} if scope else {"carbon.pass": "carbon.scope", "carbon.below": "carbon.scope"}
    counts = gff_counts(
        calls,
        provider="Carbon-A",
        producer="HuggingFaceBio",
        family="carbon",
        sizes=sizes,
        remap=remap,
    )
    rid = "carbon." + acc
    origin = BASE + file["path"]
    release = dict(
        id=rid,
        provider_id="Carbon-A",
        ncbi_taxid=job["t"] or int(m["taxid"]),
        assembly_id=acc,
        name="Carbon-A · " + acc + " · discrete CDS calls",
        producer="HuggingFaceBio",
        url=origin,
        version=p["revision"],
        sha256=hashlib.sha256(calls.read_bytes()).hexdigest(),
        origin_id=rid,
        provenance={
            "basis": "placements",
            "division": division,
            "genetic_code": 1 if standard else "outside standard-code benchmark",
            "inputs": {
                origin.replace("annotations.gff3.gz", "metadata.json"): hashlib.sha256(
                    metadata.read_bytes()
                ).hexdigest()
            },
        },
    )
    if job.get("organelles"):
        release["provenance"]["non_nuclear"] = sorted(set(job["organelles"]))
        release["provenance"]["reference_roles"] = job.get(
            "roles_url",
            f"https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/{acc}/sequence_reports",
        )
    data = dict(
        release=release,
        counts=counts,
        scientific_name=job.get("name", m["organism_name"]),
        assembly_name=job.get("assembly", acc),
    )
    tmp = output.with_name(output.name + ".tmp")
    tmp.write_text(project.compact(data))
    tmp.replace(output)
    shutil.rmtree(folder)


def collect(workers):
    from concurrent.futures import ProcessPoolExecutor

    item = {j["acc"]: j for j in jobs()}
    failed = set()
    with ProcessPoolExecutor(workers) as pool:
        while True:
            pending = [
                f.name
                for f in (WORK / "in").iterdir()
                if (f / "complete").exists() and f.name not in failed
            ]
            if not pending:
                if (WORK / "downloaded").exists():
                    break
                time.sleep(2)
                continue
            todo = {pool.submit(calculate, item[k]): k for k in pending}
            for r in as_completed(todo):
                try:
                    r.result()
                except Exception as exc:
                    print("failed", todo[r], repr(exc), flush=True)
                    failed.add(todo[r])
            print(
                "counted",
                sum(1 for _ in (WORK / "results").iterdir()),
                "failures",
                len(failed),
                flush=True,
            )
    failed |= {k for k in item if not (WORK / "results" / k).is_file()}
    if failed:
        raise ValueError(sorted(failed))
    existing = {
        k
        for (k,) in project.connect().execute(
            "select assembly_id from releases where provider_id='Carbon-A'"
        )
    }
    output = WORK / "carbon.tmp"
    with gzip.open(output, "wt") as out:
        for f in sorted((WORK / "results" / k) for k in item):
            line = f.read_text()
            if f.name not in existing and json.loads(line)["counts"]:
                print(line, file=out)
    output.replace(WORK / "carbon.jsonl.gz")


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "alternates":
        plan(fallback=True)
    elif sys.argv[1] == "count":
        collect(int(sys.argv[2]))
    else:
        (WORK / "downloaded").unlink(missing_ok=True)
        downloads(int(sys.argv[1]))
