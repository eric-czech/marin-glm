"""The original FlyBase export retains gene ontology terms absent from its Ensembl mirror."""

import gzip
import json
import tempfile
from pathlib import Path

import project
from annotations.bulk import gff_counts
from annotations.ensembl import ROOT, fetch, ident

LINK = "https://s3ftp.flybase.org/genomes/Drosophila_melanogaster/dmel_r6.69_FB2026_03/gff/dmel-all-no-analysis-r6.69.gff.gz"
CITATION = "https://flybase.org/reports/FBrf0229216"
METHOD = (
    "Direct FlyBase expert gene models. SO:0002127 and its antisense subtype SO:0002182 "
    "identify long noncoding RNA genes. Only transcript exons supply that label. "
    "Older Ensembl FlyBase imports can represent the same models."
)
PROVIDER = "FlyBase"
RULE = "fly.manual"


def format_genes(src, dst):
    allowed = {
        "gene",
        "pseudogene",
        "CDS",
        "exon",
        "mRNA",
        "ncRNA",
        "rRNA",
        "tRNA",
        "snRNA",
        "snoRNA",
        "three_prime_UTR",
        "five_prime_UTR",
    }
    with gzip.open(src, "rt") as h, gzip.open(dst, "wt", compresslevel=1) as out:
        if not h.readline().startswith("##gff-version 3") or "id=7227" not in h.readline():
            raise ValueError("FlyBase export or species mismatch")
        out.write("##gff-version 3\n")
        for line in h:
            if line.startswith("##FASTA"):
                break
            if line.startswith("##sequence-region "):
                out.write(line)
            if "\tFlyBase\t" not in line:
                continue
            parts = line.strip().split("\t")
            if len(parts) != 9 or parts[2] not in allowed:
                continue
            if parts[0] == "mitochondrion_genome":
                continue
            if parts[2] == "gene":
                if "SO:0000336" in parts[8]:
                    parts[2] = "pseudogene"
                if "SO:0002127" in parts[8] or "SO:0002182" in parts[8]:
                    parts[8] += ";biotype=lncRNA"
            out.write("\t".join(parts) + "\n")


def collect():
    raw = ROOT / "fly.gz"
    fetch(LINK, raw)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        filtered = Path(tmp) / "calls.gff3.gz"
        format_genes(raw, filtered)
        counts = gff_counts(filtered, PROVIDER, remap={"open.origin": RULE}, extra_rules={RULE: 1})
    k = ident({"url": LINK})
    release = {
        "id": k,
        "ncbi_taxid": 7227,
        "provider_id": PROVIDER,
        "assembly_id": "GCA_000001215.4",
        "url": LINK,
        "version": "FB2026_03",
        "sha256": project.sha(raw),
        "name": "FlyBase · Dmel r6.69",
        "producer": PROVIDER,
        "origin_id": k,
        "provenance": {
            "basis": "native GFF3",
            "method": METHOD,
            "project_url": "https://flybase.org/docs/releasenotes",
        },
    }
    provider = {"id": PROVIDER, "name": PROVIDER, "notes": METHOD, "reference": CITATION}
    decision = {
        "id": RULE,
        "version": 1,
        "status": "assessed",
        "tier_id": 1,
        "scope": {PROVIDER: sorted(counts)},
        "reason": METHOD,
        "citation": CITATION,
    }
    if not counts["lncrna"]["1"]["n"]:
        raise ValueError("No valid lncRNA gene models")
    with gzip.open(ROOT / "flybase.gz", "wt") as out:
        out.write(
            project.compact(
                {
                    "release": release,
                    "counts": counts,
                    "scientific_name": "Drosophila melanogaster",
                    "assembly_name": "Release 6",
                }
            )
            + "\n"
        )
    (ROOT / "fly-providers.json").write_text(json.dumps([provider]))
    (ROOT / "fly-decisions.json").write_text(json.dumps([decision]))
    raw.unlink()


if __name__ == "__main__":
    collect()
