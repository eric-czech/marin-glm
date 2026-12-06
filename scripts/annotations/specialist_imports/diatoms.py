"""Nenasheva et al. specialist diatom annotations, keeping their native assembly."""

import gzip
import hashlib
import json
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from annotations.bulk import gff_counts
from annotations.specialist_imports import CACHE, digest, fetch

REF = "https://doi.org/10.1038/s41597-025-05306-z"
DATA = "https://zenodo.org/records/15327098/files/Bacillariophyta_annotations.tar.gz"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/PMC12159174.1/41597_2025_5306_MOESM3_ESM.xlsx"
PROVIDER = "Diatom BRAKER"
RULE = "diatom.build"
METHOD = (
    "Protein-informed BRAKER gene models from Nenasheva et al. on the assembly in Table S3. "
    "The authors used orthogroup information to filter single-exon models. "
    "Individual isoforms and endpoints remain inferred."
)


def references(sheet):
    with zipfile.ZipFile(sheet) as z:
        table = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        strings = [
            "".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]

        def value(c):
            v = c.findtext("{*}v")
            return strings[int(v)] if c.get("t") == "s" else v

        for row in table.findall(".//{*}row")[2:]:
            cols = {c.get("r")[0]: value(c) for c in row if c.get("r")}
            if cols.get("A"):
                yield cols["A"].replace(" ", "_"), (cols["B"], cols.get("D"))


def diatoms():
    folder = CACHE / "methods"
    sheet = fetch(S3, folder / "table3.xlsx")
    source = fetch(DATA, folder / "diatoms.gz")
    sha = digest(source)
    refs = dict(references(sheet))
    done = set()
    with (
        tempfile.TemporaryDirectory(dir=CACHE) as tmp,
        tarfile.open(source, "r|gz") as f,
    ):
        raw = Path(tmp) / "diatom.gff.gz"
        for item in f:
            if not item.name.endswith(".gff3"):
                continue
            name = Path(item.name).stem
            asm, rna = refs[name]
            url = f"https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/{asm}/dataset_report?filters.assembly_version=all_assemblies"
            rpt = json.loads(fetch(url, folder / (asm + "-v.json")).read_text())[
                "reports"
            ][0]
            assert rpt["accession"] == asm
            data = f.extractfile(item).read()
            raw.write_bytes(gzip.compress(data, 2))
            remap = {
                k: RULE
                for k in ["open.origin", "model.ab", "model.homology", "submit.build"]
            }
            counts = gff_counts(raw, PROVIDER, remap=remap, extra_rules={RULE: 2})
            assert "2" in counts["cds"], (name, counts)
            method = METHOD
            if rna:
                method += " Table S3 lists RNA-seq libraries used in this build."
            version = "v6 · " + asm
            release = dict(
                id=hashlib.sha256((DATA + item.name).encode()).hexdigest()[:20],
                ncbi_taxid=rpt["organism"]["tax_id"],
                assembly_id=asm,
                provider_id=PROVIDER,
                name=PROVIDER + " · " + version,
                version=version,
                producer="Nenasheva et al.",
                url=DATA,
                sha256=sha,
                origin_id=None,
                provenance=dict(
                    basis="placements",
                    method=method,
                    project_url=REF,
                    member=item.name,
                    member_sha256=hashlib.sha256(data).hexdigest(),
                    reference_table=S3,
                ),
            )
            done.add(name)
            yield dict(
                release=release,
                counts=counts,
                assembly_name=rpt["assembly_info"]["assembly_name"],
                scientific_name=rpt["organism"]["organism_name"],
            )
    assert len(done) == 49


if __name__ == "__main__":
    (CACHE / "diatoms-decisions.json").write_text(
        json.dumps(
            [
                dict(
                    id=RULE,
                    version=1,
                    tier_id=2,
                    status="assessed",
                    scope={PROVIDER: ["cds", "intron", "5utr", "3utr"]},
                    citation=REF,
                    reason=METHOD,
                )
            ]
        )
    )
    (CACHE / "diatoms-providers.json").write_text(
        json.dumps(
            [
                dict(
                    id=PROVIDER,
                    name=PROVIDER,
                    notes="Nenasheva et al. protein-informed diatom genome annotations, with transcript evidence where available.",
                    reference=REF,
                )
            ]
        )
    )
    with gzip.open(CACHE / "diatoms.partial.gz", "wt") as dest:
        for row in diatoms():
            print(json.dumps(row), file=dest)
    (CACHE / "diatoms.partial.gz").replace(CACHE / "diatoms.jsonl.gz")
