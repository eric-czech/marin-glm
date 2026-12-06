"""Aggregate the TOGA release of Kirilenko et al. (2023).

Usage with PYTHONPATH=scripts: toga_bulk.py plan, then toga_bulk.py N.
The only native inputs are the provider's assembly tables, BED projections
and orthology classifications. Discard each BED and orthology file once
their joint counts and checksums have been saved.
"""

import collections
import csv
import gzip
import hashlib
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote

import project
from annotations.rna_bulk import mappings, sha, species_of, taxonomy

BASE = "https://genome.senckenberg.de/download/TOGA/"
WORK = project.CACHE / "toga"
REFERENCES = dict(
    human_hg38=9606,
    mouse_mm10=10090,
    chicken_galGal6=9031,
    greenSeaturtle_HLcheMyd2=8469,
    redEaredSlideTurtle_HLtraScrEle1=34903,
    purpleSeaUrchin_HLstrPur5=7668,
    thaleCress_HLParaTha1=3702,
    tobaccoHawkmoth_HLmanSex2=7130,
    pikePerch_HLsanLuc1=283035,
)
BED = "geneAnnotation.bed.gz"
ORTH = "orthologsClassification.tsv.gz"


def curl(url, path=None):
    args = [
        "curl",
        "-fLsS",
        "--retry",
        "4",
        "--retry-connrefused",
        "--connect-timeout",
        "15",
        "--speed-time",
        "60",
        "--speed-limit",
        "2000",
        url,
    ]
    if path:
        args += ["-o", str(path)]
    return subprocess.check_output(args)


def directories(path):
    html = curl(BASE + path).decode()
    return [path + part for part in re.findall('href="([^/?]+/)"', html)]


def listings(prefix):
    dirs = directories(prefix)
    targets = []
    for d in dirs:
        if "__" in d:
            targets.append(d)
        elif "_chains" not in d and "CodonAlignments" not in d:
            for sub in directories(d):
                if "__" in sub:
                    targets.append(sub)
                else:
                    targets.extend(g for g in directories(sub) if "__" in g)
    results = {}
    for d in targets:
        k = unquote(d.rstrip("/").split("__")[-1])
        if k in results:
            raise ValueError("Non-unique assembly alias: " + k)
        results[k] = d
    return results


def plan():
    db = project.connect()
    taken = {unquote(v) for (v,) in db.execute("select url from releases where provider_id='TOGA'")}
    jobs = []
    urls = set()
    unlisted = []
    for reference, donor in REFERENCES.items():
        folder = reference + "_reference/"
        table = WORK / (reference + "_reference.tsv")
        if not table.exists():
            curl(BASE + folder + "overview.table.tsv", table)
        paths = listings(folder)
        rows = list(csv.DictReader(table.open(), delimiter="\t"))
        missing = []
        for r in rows:
            alias = r["Assembly name"]
            if alias not in paths:
                missing.append(alias)
                continue
            url = BASE + paths.pop(alias)
            urls.add(unquote(url + BED))
            if unquote(url + BED) in taken:
                continue
            acc = r["NCBI accession / source"]
            species = int(r["Species Taxonomy ID"])
            jobs.append(
                dict(
                    url=url,
                    alias=alias,
                    reference=reference,
                    donor=donor,
                    tax=species,
                    source=acc,
                    assembly=acc if re.fullmatch(r"GC[AF]_\d+\.\d+", acc) else alias,
                    name=r["Species"],
                    manifest_sha=sha(table),
                )
            )
        if missing:
            raise ValueError(("Missing TOGA assembly folders", missing))
        for alias, rel in paths.items():
            links = set(re.findall(r'href="([^/"]+)"', curl(BASE + rel).decode()))
            if BED in links and ORTH in links:
                native_bed = BED
            elif {"query_annotation.bed.gz", "orthology_classification.tsv.gz"} <= links:
                native_bed = "query_annotation.bed.gz"
            elif not any(x.endswith(".bed.gz") for x in links):
                print("No coordinate export", BASE + rel)
                continue
            else:
                raise ValueError("Unexpected TOGA filenames in " + rel)
            location = unquote(BASE + rel + native_bed)
            urls.add(location)
            if location in taken:
                continue
            name = unquote(rel.strip("/").split("/")[-1]).split("__")[0].replace("_", " ")
            unlisted.append(
                dict(
                    url=BASE + rel,
                    alias=alias,
                    reference=reference,
                    donor=donor,
                    tax=None,
                    source="TOGA",
                    assembly=alias,
                    name=name,
                    modern=native_bed != BED,
                )
            )
        print(reference, len(rows), "missing dirs", missing, "unknown dirs", list(paths), flush=True)
    keys = {j["name"] for j in unlisted}
    unique = collections.defaultdict(set)
    rows = taxonomy().db.execute(
        "SELECT name,id FROM names where name in (" + ",".join("?" for _ in keys) + ")", list(keys)
    )
    for name, t in rows:
        if species_of(t):
            unique[name].add(species_of(t))
    for j in unlisted:
        ids = unique[j["name"]]
        if len(ids) != 1:
            raise ValueError("No unique species for " + j["name"])
        j["tax"] = next(iter(ids))
        jobs.append(j)
    refs = mappings({j["assembly"] for j in jobs})
    missing = []
    for j in jobs:
        native = j["tax"]
        ref = refs.get(j["assembly"])
        t = species_of(ref[0]) if ref else species_of(native)
        if not t:
            missing.append((j["alias"], native))
        else:
            j["taxid"] = t
            j["scientific_name"] = taxonomy().name(t)
            j["assembly_name"] = ref[2] if ref else j["alias"]
    print(
        "New",
        len(jobs),
        "missing tax",
        missing,
        "known",
        len(taken & urls),
        "legacy only",
        len(taken - urls),
    )
    if missing:
        raise ValueError(("No matching species", missing))
    (WORK / "jobs.json").write_text(project.compact(jobs))


def run(workers):
    from annotations.bulk import parse_counts, rules
    from annotations.rna_bulk import nonnuclear_roles

    jobs = project.load(WORK / "jobs.json")
    folder = WORK / "results"
    folder.mkdir(exist_ok=True)
    cmd = WORK / "counter"
    src = Path(__file__).with_suffix(".cpp")
    subprocess.run(["c++", "-std=c++17", "-O3", src, "-lz", "-o", cmd], check=True)
    policy = WORK / "rules.tsv"
    # Withhold ambiguous and non-orthologous placements together.
    with policy.open("w") as out:
        for r, n in rules().items():
            print(r, n or 4, sep="\t", file=out)
    organelles = WORK / "non-nuclear.tsv"
    organelles.write_text("\n".join(sorted(nonnuclear_roles())) + "\n")

    def identifier(job):
        return "toga." + hashlib.sha256(job["url"].encode()).hexdigest()[:15]

    def one(job):
        url = job["url"]
        rid = identifier(job)
        final = folder / rid
        if final.exists():
            return
        bed, orth = (
            ("query_annotation.bed.gz", "orthology_classification.tsv.gz")
            if job.get("modern")
            else (BED, ORTH)
        )
        with tempfile.TemporaryDirectory(dir=WORK) as d:
            tmp = Path(d)
            curl(url + bed, tmp / "bed")
            curl(url + orth, tmp / "orth")
            rows = subprocess.check_output(
                [cmd, tmp / "bed", tmp / "orth", policy, organelles], text=True
            )
            counts = parse_counts(rows)
            inputs = {url + orth: sha(tmp / "orth")}
            if job.get("manifest_sha"):
                inputs[BASE + job["reference"] + "_reference/overview.table.tsv"] = job["manifest_sha"]
            pv = dict(
                basis="placements",
                inputs=inputs,
                donor_id=job["donor"],
                donor_reference=job["reference"],
                assembly_alias=job["alias"],
                assembly_source=job["source"],
            )
            if job["taxid"] != job["tax"]:
                pv.update(original_taxid=job["tax"], original_name=job["name"])
            if not job.get("manifest_sha"):
                pv["name_source"] = job["name"]
            rel = dict(
                id=rid,
                ncbi_taxid=job["taxid"],
                assembly_id=job["assembly"],
                provider_id="TOGA",
                name=f"TOGA · {job['alias']} · {job['reference']} projections",
                producer="Hiller Lab",
                version=None,
                url=url + bed,
                sha256=sha(tmp / "bed"),
                origin_id=rid,
                provenance=pv,
            )
            obj = dict(
                release=rel,
                scientific_name=job["scientific_name"],
                assembly_name=job["assembly_name"],
                counts=counts,
            )
            (tmp / "output").write_text(project.compact(obj))
            (tmp / "output").replace(final)

    jobs.sort(key=lambda j: hashlib.sha256(j["url"].encode()).digest())
    failures = []
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(one, r): r for r in jobs}
        for i, result in enumerate(as_completed(futures), 1):
            try:
                result.result()
            except Exception as exc:
                job = futures[result]
                failures.append(job["url"])
                print(job["url"], str(exc), flush=True)
            if i % 100 == 0:
                print(i, "of", len(jobs), flush=True)
    if failures:
        raise ValueError(f"{len(failures)} TOGA inputs missing")
    temp = WORK / "toga.tmp"
    with gzip.open(temp, "wt") as out:
        for path in sorted(folder / identifier(j) for j in jobs):
            print(path.read_text(), file=out)
    temp.replace(WORK / "toga.jsonl.gz")


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    if sys.argv[1] == "plan":
        plan()
    else:
        run(int(sys.argv[1]))
