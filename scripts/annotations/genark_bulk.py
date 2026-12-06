"""UCSC's de novo gene models on GenArk assemblies. Never use lifted tracks as independent evidence."""

import concurrent.futures
import gzip
import re
import subprocess
import tempfile
from pathlib import Path

import project
from annotations.bulk import CACHE, executable, rules, gff_counts

BASE = CACHE / "genark"


def get(url, path):
    p = subprocess.run(
        [
            "curl",
            "-fLsS",
            "--connect-timeout",
            "20",
            "--max-time",
            "300",
            "-o",
            str(path),
            "-w",
            "%{http_code}",
            url,
        ],
        capture_output=True,
    )
    if p.returncode and p.stdout == b"404":
        return False
    p.check_returncode()
    return True


def assess(row):
    acc, asm, spec, _, tax, clade = row[:6]
    if not re.fullmatch(r"GC[AF]_\d{9}\.\d+", acc):
        raise ValueError("bad assembly")
    mirror = "https://genome-browser.s3.amazonaws.com/"
    root = mirror + "hubs/" + "/".join([acc[:3], acc[4:7], acc[7:10], acc[10:13], acc]) + "/"
    with tempfile.TemporaryDirectory(dir=BASE) as d:
        raw = Path(d) / "raw"
        prefix = root.removeprefix(mirror) + "genes/"
        if not get(mirror + "?list-type=2&prefix=" + prefix, raw):
            raise ValueError("no listing")
        from xml.etree import ElementTree as ET

        tree = ET.parse(raw)
        match = next(
            (v for v in tree.findall("{*}Contents") if v.findtext("{*}Key").endswith(".augustus.gtf.gz")),
            None,
        )
        if match is None:
            return
        url = mirror + match.findtext("{*}Key")
        if not get(url, raw):
            raise ValueError("missing listed GTF")
        if raw.stat().st_size != int(match.findtext("{*}Size")):
            raise ValueError("Incomplete GTF")
        if not raw.stat().st_size:
            return
        sizes = Path(d) / "sizes"
        if not get(root + acc + "_assembly_report.txt", sizes):
            raise ValueError("no assembly report")
        with gzip.open(raw, "rb") as h:
            header = h.read(2048)
            if not header:
                return
            if b"\tAUGUSTUS\t" not in header:
                raise ValueError("unexpected GTF")
        c = gff_counts(raw, "GenArk AUGUSTUS", "UCSC", "gtf", sizes=sizes, remap={"open.origin": "model.ab"})
        rid = "au" + acc[2:]
        return dict(
            release=dict(
                id=rid,
                provider_id="GenArk AUGUSTUS",
                ncbi_taxid=int(tax),
                assembly_id=acc,
                name=asm + " · AUGUSTUS",
                producer="UCSC GenArk",
                url=url,
                version=acc,
                sha256=project.sha(raw),
                origin_id=rid,
                provenance={
                    "basis": "native AUGUSTUS GTF",
                    "inputs": {root + acc + "_assembly_report.txt": project.sha(sizes)},
                },
            ),
            counts=c,
            scientific_name=spec,
            assembly_name=asm,
        )


def main():
    executable()
    rules()
    rows = {}
    db = project.connect()
    primary = {t for (t,) in db.execute("select ncbi_taxid from primary_species")}
    for line in (BASE / "assemblyList").open(errors="replace"):
        if line.startswith("#"):
            continue
        row = line.rstrip().split("\t")
        acc, asm, n, _, tax, group = row[:6]
        if group.endswith("(L)") or group in ("bacteria", "archaea", "viral") or not tax.isdigit():
            continue
        # GenArk runs AUGUSTUS on GCA assemblies without a supplied annotation.
        rows.setdefault(int(tax), []).append(row)
    done = BASE / "done.txt"
    seen = set(map(int, done.read_text().splitlines())) if done.exists() else set()
    work = sorted(rows.keys() - seen, key=lambda t: (t not in primary, t))

    def one(t):
        options = sorted(rows[t], key=lambda row: (row[0].startswith("GCA"), row[0]), reverse=True)
        for row in options:
            v = assess(row)
            if v:
                return v

    with (
        concurrent.futures.ThreadPoolExecutor(4) as pool,
        (BASE / "errors.txt").open("w") as errors,
        done.open("a") as marks,
    ):
        jobs = {pool.submit(one, t): t for t in work}
        for i, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            t = jobs[job]
            try:
                item = job.result()
                if item:
                    with (BASE / "out.gz").open("ab") as h:
                        h.write(gzip.compress((project.compact(item) + "\n").encode(), compresslevel=3))
                print(t, file=marks, flush=True)
            except Exception as e:
                print(t, e, file=errors, flush=True)
            if i % 100 == 0:
                print(i, len(work), flush=True)


if __name__ == "__main__":
    main()
