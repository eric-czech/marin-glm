"""Native primate annotation deposits from Shao et al. and their BioProjects."""

import collections
import gzip
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import quote

from annotations.bulk import gff_counts
from annotations.specialist_imports import digest, fetch
from annotations.specialist_imports.native import CACHE, DIR

ABC = "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/"
DIR = DIR / "primates"
ARCH = CACHE.parent / "studies/prim.zip"
REF = "https://doi.org/10.6084/m9.figshare.21692894.v1"
PROVIDER = "Primate Genome Project"


def inventory():
    DIR.mkdir(exist_ok=True)
    out = collections.defaultdict(list)
    for key in ("PRJNA785018", "PRJNA911016"):
        source = (
            ABC
            + "bioproject/"
            + key
            + "/dataset_report?filters.assembly_version=all_assemblies&page_size=100"
        )
        entries = json.loads(fetch(source, DIR / (key + ".json")).read_text())[
            "reports"
        ]
        for d in entries:
            name = d["organism"]["organism_name"]
            if name == "Trachypithecus phayrei crepuscula":
                name = "Trachypithecus crepusculus"
            out[name].append(d)
    return out


def refs(acc):
    path = DIR / (acc + ".json.gz")
    url = ABC + "accession/" + acc + "/sequence_reports?page_size=1000"
    if not path.exists():
        token = ""
        seen = {}
        while True:
            target = url + ("&page_token=" + quote(token) if token else "")
            z = json.loads(
                subprocess.check_output(["curl", "-fsSL", "--retry", "4", target])
            )
            for x in z["reports"]:
                assert x["assembly_accession"] == acc
                k = x["sequence_name"]
                assert k not in seen
                seen[k] = (x["genbank_accession"], int(x["length"]), x["assembly_unit"])
            if not (token := z.get("next_page_token")):
                break
        if "total_count" in z:
            assert len(seen) == z["total_count"]
        path.write_bytes(gzip.compress(json.dumps(seen).encode(), mtime=0))
    return json.loads(gzip.decompress(path.read_bytes())), url


def inspect():
    db = inventory()
    z = zipfile.ZipFile(ARCH)
    check = {}
    for fn in z.namelist():
        if not fn.endswith(".gff"):
            continue
        n = fn.split("/")[-1].split(".")[0].replace("_", " ")
        seen = collections.Counter()
        for line in z.open(fn):
            if line.startswith(b"#") or not line.strip():
                continue
            s, _, f, a, b, *_ = line.decode().split("\t")
            seen[s] = max(seen[s], int(b))
        for row in db[n]:
            acc = row["accession"]
            by, _ = refs(acc)
            same = sum(s in by and b <= by[s][1] for s, b in seen.items())
            print(n, acc, len(by), len(seen), same, flush=True)
            check[acc] = dict(name=n, total=len(seen), matched=same)
    (DIR / "match.json").write_text(json.dumps(check))


def count():
    db = inventory()
    paper = "https://doi.org/10.1126/science.abn6919"
    url = "https://ndownloader.figshare.com/files/38473340"
    sha = digest(ARCH)
    reason = "primate.shift"
    provider = dict(
        id=PROVIDER,
        name=PROVIDER,
        notes="Shao et al. supplied GFFs for 27 primate assemblies. Per-model source, frame and reference checks determine coding and intron support.",
        reference=paper,
    )
    decision = dict(
        id=reason,
        tier_id=4,
        version=1,
        status="assessed",
        scope={PROVIDER: ["cds", "intron"]},
        citation=REF,
        reason="The native Primate Genome Project GeneWise model has a nonzero Shift field. Excluded conservatively for possible frame repair.",
    )
    (CACHE / "primates-providers.json").write_text(json.dumps([provider]))
    (CACHE / "primates-decisions.json").write_text(json.dumps([decision]))
    results = []
    with zipfile.ZipFile(ARCH) as z, tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        path, sizes = (Path(tmp) / f for f in ("model.gff", "sizes"))
        for fn in z.namelist():
            if not fn.endswith(".gff"):
                continue
            name = Path(fn).name.split(".")[0].replace("_", " ")
            row = max(db[name], key=lambda d: d["accession"])
            acc = row["accession"]
            by, target = refs(acc)
            special = ""
            if len(db[name]) > 1:
                assert acc == "GCA_023762875.2"
                prev, _ = refs("GCA_023762875.1")
                assert all(prev[k] == v for k, v in by.items())
                special = " All 4,172 v2 scaffolds share identical accession versions and lengths with v1. Removed scaffolds were excluded."
            raw = z.read(fn)
            extent, models = collections.Counter(), {}
            with path.open("w") as out:
                for l in raw.decode().splitlines():
                    if not l or l.startswith("#"):
                        continue
                    ch, method, feature, l0, h, _, _, _, attr = l.split("\t")[:9]
                    extent[ch] = max(extent[ch], int(h))
                    # One file reuses the same identifier for gene and mRNA.
                    # Transcript and CDS rows carry all structural information.
                    if feature == "gene":
                        continue
                    print(l, file=out)
                    if feature != "mRNA":
                        continue
                    model = re.search(r"\bID=([^;]+)", attr)[1]
                    shift = re.search(r"\bShift=(\d+)", attr)
                    assert method in ("GeneWise", "AUGUSTUS")
                    key = (
                        "model.ab"
                        if method == "AUGUSTUS"
                        else reason
                        if shift and int(shift[1])
                        else "model.homology"
                    )
                    for f in ("cds", "intron"):
                        for origin in ("open.origin", "model.ab", "submit.build"):
                            models[model, f, origin] = key
            rejected = []
            with sizes.open("w") as out:
                for ch, b in extent.items():
                    canonical = re.sub(r"^LG0+(\d+)$", r"\1", ch)
                    if canonical != ch:
                        canonical = "LG" + canonical
                    ref = by.get(ch) or by.get(canonical)
                    if not ref or b > ref[1] or ref[2] != "Primary Assembly":
                        print(ch, b, 1, 1, file=out, sep="\t")
                        rejected.append(ch)
                    else:
                        print(ch, ref[1], 0, 0, file=out, sep="\t")
            assert len(rejected) <= 5, (name, rejected[:6])
            counts = gff_counts(
                path, PROVIDER, model_remap=models, sizes=sizes, extra_rules={reason: 4}
            )
            print(
                acc,
                name,
                len(rejected),
                {t: v["n"] for t, v in counts.get("cds", {}).items()},
                flush=True,
            )
            assert "2" in counts["cds"] and "3" in counts["cds"]
            desc = (
                "Native project assembly. GeneWise models have protein alignment support. AUGUSTUS models are predictions. Nonzero Shift, inconsistent coding frames, and sequences without a matching primary reference and valid extent are excluded. LG names use identical numeric indices with zero padding normalized."
                + special
            )
            release = dict(
                id=hashlib.sha256((PROVIDER + acc).encode()).hexdigest()[:20],
                ncbi_taxid=row["organism"]["tax_id"],
                assembly_id=acc,
                provider_id=PROVIDER,
                name=PROVIDER + " · " + acc,
                version="Shao et al. 2023",
                producer="Shao et al.",
                url=url,
                sha256=hashlib.sha256(raw).hexdigest(),
                origin_id=None,
                provenance=dict(
                    basis="placements",
                    method=desc,
                    project_url=paper,
                    archive_sha256=sha,
                    member=fn,
                    figshare=REF,
                    reference_sizes=target,
                    bioproject=row["assembly_info"]["bioproject_accession"],
                    omitted_sequences=sorted(rejected),
                ),
            )
            results.append(
                dict(
                    release=release,
                    counts=counts,
                    scientific_name=row["organism"]["organism_name"],
                    assembly_name=row["assembly_info"]["assembly_name"],
                )
            )
    assert len(results) == 27
    with gzip.open(CACHE / "primates.jsonl.gz", "wt") as f:
        for row in results:
            print(json.dumps(row), file=f)


if __name__ == "__main__":
    fetch("https://ndownloader.figshare.com/files/38473340", ARCH)
    inspect()
    count()
