"""Check NCBI assembly roles independently of evidence strength.

Run without arguments, then with 'confirm', 'archive', and a worker count.
The first three steps gather organelle accessions. The last applies these
exclusions to all affected assemblies and writes carbon.jsonl.gz anew.
"""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from annotations.carbon_bulk import WORK, jobs

API = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/"


def read(q):
    for i in range(6):
        data = subprocess.run(["curl", "-fLsS", "--max-time", "120", API + q], capture_output=True)
        if data.returncode == 0:
            return json.loads(data.stdout)
        time.sleep(2**i)
    raise ValueError("NCBI report unavailable: " + q)


def check():
    samples = {j["acc"] for j in jobs()}
    path = WORK / "assembly-roles.jsonl"
    if path.exists():
        samples.difference_update(k[0] for k in map(json.loads, path.open()) if k[1] is not None)
    samples = sorted(samples)
    with path.open("a") as out:
        for start in range(0, len(samples), 100):
            ids = samples[start : start + 100]
            rows = read(
                ",".join(ids) + "/dataset_report?page_size=200&filters.assembly_version=all_assemblies"
            )
            assert not rows.get("next_page_token")
            index = {r["accession"]: r for r in rows.get("reports", [])}
            for acc in ids:
                r = index.get(acc)
                print(
                    json.dumps([acc, r.get("organelle_info", []) if r else None]),
                    file=out,
                    flush=True,
                )
            time.sleep(0.35)


def refs(sample, all_roles=False):
    acc, items = sample
    q = acc + "/sequence_reports?page_size=1000"
    if not all_roles:
        q += "&chromosomes=MT&chromosomes=Pltd&chromosomes=Pt&chromosomes=Mt&chromosomes=API&chromosomes=mtDNA"
    token = ""
    out = []
    while True:
        data = read(q + token)
        out.extend(
            (r["genbank_accession"], r["length"])
            for r in data.get("reports", [])
            if r.get("assembly_unit") == "non-nuclear" and r.get("genbank_accession")
        )
        if not data.get("next_page_token"):
            break
        import urllib.parse

        token = "&page_token=" + urllib.parse.quote(data["next_page_token"])
        time.sleep(0.4)
    return acc, out


def accessions():
    path = WORK / "organelle-refs.jsonl"
    done = {k for k, v in map(json.loads, path.open())} if path.exists() else set()
    pending = [
        (k, v) for k, v in map(json.loads, (WORK / "assembly-roles.jsonl").open()) if v and k not in done
    ]
    with path.open("a") as out:
        for sample in pending:
            print(json.dumps(refs(sample)), file=out, flush=True)
            time.sleep(0.25)


def confirm():
    path = WORK / "complete-refs.jsonl"
    complete = dict(map(json.loads, path.open())) if path.exists() else {}
    subsets = dict(map(json.loads, (WORK / "organelle-refs.jsonl").open()))
    expected = dict(map(json.loads, (WORK / "assembly-roles.jsonl").open()))
    with path.open("a") as out:
        for acc, items in sorted(subsets.items()):
            summary = expected[acc] or []
            missing_length = sum(int(v.get("total_seq_length", 0)) for v in summary) > sum(
                x[1] for x in items
            )
            if acc in complete or (len(items) >= len(summary) and not missing_length):
                continue
            print(json.dumps(refs((acc, summary), all_roles=True)), file=out, flush=True)
            time.sleep(0.25)


def archive():
    # Superseded assemblies sometimes have metadata but no row-level reports
    # in Datasets. The historical FTP assembly report has the role and length.
    import re

    expected = dict(map(json.loads, (WORK / "assembly-roles.jsonl").open()))
    path = WORK / "archive-refs.jsonl"
    done = set(row[0] for row in map(json.loads, path.open())) if path.exists() else set()
    with path.open("a") as f:
        for acc, names in map(json.loads, (WORK / "complete-refs.jsonl").open()):
            target = sum(int(v.get("total_seq_length", 0)) for v in expected[acc])
            if acc in done or (names and sum(n for k, n in names) >= target):
                continue
            prefix, base = acc.split("_")
            root = (
                "https://ftp.ncbi.nlm.nih.gov/genomes/all/"
                + "/".join((prefix, base[:3], base[3:6], base[6:9]))
                + "/"
            )
            cmd = ["curl", "-fsSL", "--retry", "4", "--retry-all-errors"]
            listing = subprocess.check_output(cmd + [root], text=True)
            m = re.search('href="(' + re.escape(acc) + '_[^"/]+)/"', listing)
            if not m:
                print("No historical assembly", acc)
                continue
            url = root + m[1] + "/" + m[1] + "_assembly_report.txt"
            report = subprocess.check_output(cmd + [url], text=True)
            names = []
            for line in report.splitlines():
                r = line.split("\t")
                if len(r) > 8 and r[7] == "non-nuclear":
                    names.append((r[4], int(r[8])))
            if not names or sum(v for _, v in names) < target:
                print("Incomplete reference roles", acc, names, target)
            print(json.dumps([acc, names, url]), file=f, flush=True)


def recount(workers):
    from annotations.bulk import executable, rules
    from annotations.carbon_bulk import calculate, collect, fetch, paths

    rules()
    executable()
    known = dict(map(json.loads, (WORK / "organelle-refs.jsonl").open()))
    if (WORK / "complete-refs.jsonl").exists():
        known.update(map(json.loads, (WORK / "complete-refs.jsonl").open()))
    archive_urls = {}
    if (WORK / "archive-refs.jsonl").exists():
        for acc, names, url in map(json.loads, (WORK / "archive-refs.jsonl").open()):
            known[acc] = names
            archive_urls[acc] = url

    def update(job):
        names = {k for k, n in known.get(job["acc"], ())}
        if names:
            _, dest = paths(job)
            previous = json.loads(dest.read_bytes())
            if previous["counts"] and names != set(
                previous["release"]["provenance"].get("non_nuclear", ())
            ):
                job.update(recount=True, organelles=names)
                if job["acc"] in archive_urls:
                    job["roles_url"] = archive_urls[job["acc"]]
                fetch(job)
                calculate(job)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(update, jobs()))
    collect(1)


if __name__ == "__main__":
    if sys.argv[1:] == ["confirm"]:
        confirm()
    elif sys.argv[1:] == ["archive"]:
        archive()
    elif len(sys.argv) > 1:
        recount(int(sys.argv[1]))
    else:
        check()
        accessions()
