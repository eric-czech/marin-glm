"""Aggregate specialist plant reference annotations linked to their producing studies."""

import concurrent.futures
import gzip
import hashlib
import json
import subprocess
import time

from annotations.bulk import gff_counts
from annotations.ncbi_taxa import Taxonomy
from annotations.specialist_imports import CACHE, digest, fetch

DIR = CACHE / "methods"
GWH = "Genome Warehouse"
PROVIDERS = {
    GWH: dict(
        id=GWH,
        name="Genome Warehouse (CNCB)",
        notes="Native project GFFs. Methods and assembly identifiers come from the deposited project and its publication.",
        reference="https://ngdc.cncb.ac.cn/gwh/",
    )
}


def member_path(url, member, name):
    """Download only on cache miss. Keep the annotation, discard its archive."""
    import tarfile
    import zipfile
    from pathlib import Path
    from tempfile import TemporaryDirectory

    path = DIR / name
    if not path.exists():
        DIR.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=DIR) as temp:
            arc = fetch(url, Path(temp) / "input")
            raw = Path(temp) / "models"
            if url.endswith(".zip"):
                with zipfile.ZipFile(arc) as z:
                    raw.write_bytes(z.read(member))
            else:
                with tarfile.open(arc) as t:
                    raw.write_bytes(t.extractfile(member).read())
            raw.replace(path)
    return path


def counted(
    taxid,
    species,
    assembly,
    version,
    provider,
    producer,
    url,
    path,
    method,
    paper,
    rule="study.align",
    models=None,
):
    source_keys = ["open.origin", "model.ab", "submit.build"]
    fetch(url, path)
    remap = {
        (f, k): "plant.infer" if rule == "spud.hc" and f != "cds" else rule
        for f in ("cds", "intron", "5utr", "3utr")
        for k in source_keys
    }
    counts = gff_counts(path, provider, remap=remap, model_remap=models)
    assert {"2", "3"}.intersection(counts.get("cds", {})), (species, str(counts)[:220])
    key = f"{provider}/{assembly}/{url}"
    release = dict(
        id=hashlib.sha256(key.encode()).hexdigest()[:20],
        ncbi_taxid=taxid,
        assembly_id=assembly,
        provider_id=provider,
        name=provider + " · " + version,
        version=version,
        producer=producer,
        url=url,
        sha256=digest(path),
        origin_id=None,
        provenance=dict(basis="placements", method=method, project_url=paper),
    )
    return dict(
        release=release, counts=counts, scientific_name=species, assembly_name=assembly
    )


APPLE = "https://ngdc.cncb.ac.cn/gwh/gsa/ajax/getAssembliesListByBioProjectAccession/PRJCA015452"
APPLE_REF = "https://doi.org/10.1038/s41588-025-02166-6"
APPLE_METHOD = (
    "Malus pan-genome project PRJCA015452. The authors supplied aligned RNA-seq as evidence for "
    "BRAKER v2.1.6 gene prediction (Supplementary Note 6). Haplotype assemblies are counted separately."
)


def inventory():
    tax = Taxonomy(CACHE.parent / "ncbi" / "taxa.sqlite")
    m = {
        r[1].replace(" x ", " "): r[0]
        for r in tax.db.execute(
            "select id,name from names where name like 'Malus %' or name like 'Eriolobus %'"
        )
    }
    data = json.loads(fetch(APPLE, DIR / "mal.json").read_text())
    for d in data["assembliesList"]:
        url = next(
            v["link"]
            for v in d["downloadLinks"]["downloadLinksList"]
            if v["label"] == "GFF"
        )
        words = url.split("/Plants/")[1].replace("_x_", "_").split("_")
        organism = " ".join(words[:2])
        t = m[organism]
        yield dict(
            taxid=t,
            species=tax.name(t),
            assembly=d["accession"],
            version=d["accession"],
            provider=GWH,
            producer="Malus pan-genome project",
            url=url,
            method=APPLE_METHOD,
            paper=APPLE_REF,
        )


def work(r):
    dest = DIR / "native" / (r["assembly"] + ".json")
    if dest.exists():
        return
    raw = dest.with_suffix(".gff.gz.part")
    for attempt in range(100):
        # CNCB often tears down a large transfer. Resume and require a
        # complete gzip stream before considering any data for counting.
        rc = subprocess.run(
            [
                "curl",
                "-fsSL",
                "--connect-timeout",
                "20",
                "--max-time",
                "65",
                "-C",
                "-",
                "-o",
                str(raw),
                r["url"],
            ]
        ).returncode
        if not rc:
            subprocess.run(["gzip", "-t", str(raw)], check=True)
            entry = counted(path=raw, **r)
            dest.write_text(json.dumps(entry))
            raw.unlink()
            print(r["assembly"], r["species"], list(entry["counts"]), flush=True)
            return
        time.sleep(min(attempt + 1, 30))
    raise RuntimeError(r["url"])


def collect():
    rows = list(inventory())
    (DIR / "native").mkdir(exist_ok=True, parents=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(work, rows))
    (CACHE / "native-providers.json").write_text(json.dumps(list(PROVIDERS.values())))
    with gzip.open(CACHE / "native.partial.gz", "wt") as f:
        for r in rows:
            print((DIR / "native" / (r["assembly"] + ".json")).read_text(), file=f)
    (CACHE / "native.partial.gz").replace(CACHE / "native.jsonl.gz")


if __name__ == "__main__":
    collect()
