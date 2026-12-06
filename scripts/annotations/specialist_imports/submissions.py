"""Recount the INSDC specialist submissions with additional submitter evidence.

The release-level decisions in the database are editorial judgments. Matching
a model to a row in that submitter's own data does not use overlap with any
independently generated annotation.
"""

import csv
import gzip
import hashlib
import json
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from annotations.bulk import rules
from annotations.specialist_imports import CACHE, digest, fetch
from annotations.tier_counts import summarize

DIR = CACHE / "methods"
HELIAN = "GCA_052426805.1"
ORO = "GCA_059927905.1"
SOLANUM = "GCA_058224885.1"
OCTOPUS = "GCA_951406725.2"
YEAST = "GCA_947243795.1"
Y94 = "GCA_000829775.1"

H_URL = "https://www.heliagene.org/ICSG/downloads/Hdeb2414r1.0-20210622/20210719_Hdeb2414r1.0-20210622_FunctionalAnnotation.zip"
O_URL = "https://pmc-oa-opendata.s3.amazonaws.com/PMC13086240.1/TPJ-126-0-s002.xlsx"
FAMILY_URL = (
    "https://ftp.ebi.ac.uk/pub/databases/Rfam/14.10/database_files/family.txt.gz"
)
OCT_ASM = "GCA_951406725.1_xcOctVulg1.1"
OCT_URL = f"https://ftp.ncbi.nlm.nih.gov/genomes/all/GCA/951/406/725/{OCT_ASM}/{OCT_ASM}_genomic.gff.gz"
DECISIONS = [
    (
        "submit.sno",
        3,
        ["snorna"],
        "The submitter attaches an Rfam accession corresponding to a snoRNA family. The score and filtering threshold for the individual hit are absent.",
    ),
    (
        "submit.lnc.conflict",
        4,
        ["lncrna"],
        "An Rfam family attributed by this submitter is not a long noncoding RNA family. The lncRNA classification conflicts with its own evidence.",
    ),
    (
        "submit.rrna-trna",
        3,
        ["rrna", "trna"],
        "The submitter identifies the EuGene build and an explicit rRNA or tRNA annotation. Individual profile support is not specified.",
    ),
    (
        "oct.lnc",
        2,
        ["lncrna"],
        "Octopus PASA transcript models filtered for length, repeats and coding status. Matched native coordinates on the cited assembly version.",
    ),
    (
        "submit.recombinant",
        2,
        ["cds"],
        "The submitter supplies a DOI documenting characterization of the recombinant protein. This supports coding identity without independently resolving the native boundaries.",
    ),
]

EXTRA = {
    HELIAN: (
        "https://www.heliagene.org/ICSG/downloads/Hdeb2414r1.0-20210622/index.html",
        "ICSG Hdeb2414r1.0-20210622 EuGene build. Exact locus-tag matches to the native InterPro or protein best-hit summary support coding identity.",
    ),
    ORO: (
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC13086240/",
        "INRAE OcIN23r2 (WGS JBFNAC) is O. cernua var. cumana. Match locus tags to InterPro or protein hits in the study’s functional_annotation sheet.",
    ),
    OCTOPUS: (
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC10700109/",
        "CNAG used EVidenceModeler, PASA and length/repeat filters for lncRNA. Only models with matching sequence, strand, locus identifier and coordinates from the paper's assembly version .1 inherit this method.",
    ),
    YEAST: (
        "https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_947243795.1/",
        "The S. uvarum ZP964 submission explicitly identifies DNA similarity to Saccharomyces cerevisiae genes by their systematic Y identifiers.",
    ),
    "GCA_056320455.1": (
        "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1145172/",
        "The painting-isolate project reports transcript evidence for a different fungus. The C. cladosporioides submission contains no attributable structural prediction method.",
    ),
    "GCA_047496595.1": (
        "https://rubber-dandelion-genomics.org/",
        "OSU describes its BRAKER3 build for TarKok 3.0. These coordinates belong to 2.0, which lacks matching method attribution.",
    ),
    "GCA_964270295.1": (
        "https://www.ncbi.nlm.nih.gov/bioproject/PRJEB73720/",
        "Genoscope identifies MTEXT_v1. Published annotation methods for the Inosa and Abuab assemblies apply to different references.",
    ),
    "GCA_036939835.2": (
        "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA825288/",
        "The deposited second-version models lack a linked method. The independent diatom BRAKER set is on version .1 and is represented separately.",
    ),
    "GCA_001305275.1": (
        "https://pubmed.ncbi.nlm.nih.gov/26707807/",
        "The TS63-9 draft genome report links the strain to the deposit. The available submission and abstract omit the model evidence.",
    ),
}


def helia():
    # Read only the requested member from the public 5.9 GB zip, verifying CRC.
    dest = DIR / "hdeb.summary.tsv.gz"
    if not dest.exists():

        def request(part, size):
            return subprocess.check_output(
                ["curl", "-fsSL", "--range", part, "--max-filesize", str(size), H_URL]
            )

        total = 5911625095
        tail = DIR / "zipmap"
        tail.write_bytes(request("-64000", 64000))
        m = next(
            x
            for x in zipfile.ZipFile(tail).infolist()
            if x.filename.endswith(".summary.tsv")
        )
        off = m.header_offset + total - 64000
        size = m.compress_size + 400
        block = request(f"{off}-{off + size - 1}", size)
        loc = 30 + sum(struct.unpack_from("<HH", block, 26))
        data = zlib.decompress(block[loc : loc + m.compress_size], -15)
        assert zlib.crc32(data) == m.CRC
        dest.write_bytes(gzip.compress(data, mtime=0))
    with gzip.open(dest, "rt") as f:
        ids = {
            r["LOCUS_TAG"].replace("_", ""): (bool(r["IPR"]), bool(r["BEST_HIT"]))
            for r in csv.DictReader(f, delimiter="\t")
        }
    return ids, dict(
        url=H_URL,
        member="Hdeb2414r1.0-20210622.summary.tsv",
        sha256=hashlib.sha256(gzip.decompress(dest.read_bytes())).hexdigest(),
    )


def orobanche():
    path = fetch(O_URL, DIR / "oc.xlsx")
    ids = {}
    with zipfile.ZipFile(path) as z:
        strings = [
            "".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        for _, row in ET.iterparse(z.open("xl/worksheets/sheet4.xml")):
            if not row.tag.endswith("}row"):
                continue
            values = {
                c.get("r")[0]: strings[int(c.findtext("{*}v"))]
                if c.get("t") == "s"
                else c.findtext("{*}v")
                for c in row
                if c.get("r")
            }
            if row.get("r") == "1":
                assert [values[k] for k in ["A", "J", "M"]] == [
                    "GENE_ID",
                    "BEST_HIT",
                    "IPR",
                ]
            elif values.get("A"):
                ids[values["A"].replace("_", "")] = (
                    bool(values.get("M")),
                    bool(values.get("J")),
                )
            row.clear()
    return ids, dict(url=O_URL, sha256=digest(path))


def octopus():
    path = fetch(OCT_URL, DIR / "oct.gff.gz")
    ids = defaultdict(set)
    with gzip.open(path, "rt") as f:
        for l in f:
            c = l.strip().split("\t")
            if len(c) != 9 or c[2] not in {"exon", "lnc_RNA", "CDS"}:
                continue
            match = re.search(
                r"(?:locus_tag=|Parent=(?:rna|gene)-)(OCTVUL_[A-Za-z0-9]+)", c[-1]
            )
            if match:
                ids[(match[1], c[0], c[6], c[2])].add((int(c[3]) - 1, int(c[4])))
    return ids, dict(url=OCT_URL, sha256=digest(path))


def families():
    with gzip.open(
        fetch(FAMILY_URL, DIR / "families.gz"), "rt", encoding="latin-1"
    ) as f:
        return {v[0]: v[18] for l in f if len(v := l.rstrip("\n").split("\t")) >= 19}


def match_octopus(r, ids):
    tag = re.search(r"OCTVUL_[A-Za-z0-9]+", r["record_id"])
    if not tag:
        return False
    key = tag[0], r["sequence"], r["strand"]
    exons = ids[(*key, "exon")]
    for a, b, k in zip(r["start"], r["end"], r["feature"], strict=True):
        if k == "cds" and (a, b) not in ids[(*key, "CDS")]:
            return False
        if k == "lncrna" and (a, b) not in (exons | ids[(*key, "lnc_RNA")]):
            return False
        if k in {"3utr", "5utr"} and not any(c <= a < b <= d for c, d in exons):
            return False
    return True


def reassess(asm, r, models, rfam, props):
    keys = r["decision"]
    if "open.origin" not in keys:
        return keys

    def update(f):
        if asm == OCTOPUS:
            if match_octopus(r, models):
                return "oct.lnc" if f == "lncrna" else "study.align"
            return "open.origin"
        if (
            asm == YEAST
            and f == "cds"
            and re.search("similar to DNA sequence:INSDC:Y[A-P][LR]", r["support"])
        ):
            return "model.align"
        if (
            asm == Y94
            and f == "cds"
            and "experiment=Characterization of recombinant protein [DOI:"
            in r["support"]
        ):
            return "submit.recombinant"
        if asm in {HELIAN, ORO, SOLANUM}:
            m = re.search(r"\bRFAM=(RF\d+)\b", r["support"])
            family = rfam.get(m[1], "") if m else ""
            if family and f == "lncrna" and "lncRNA" not in family:
                return "submit.lnc.conflict"
            if family and f == "snorna" and "snoRNA" in family:
                return "submit.sno"
            if f in {"trna", "rrna"} and asm in {HELIAN, SOLANUM}:
                return "submit.rrna-trna"
            if f in {"cds", "5utr", "3utr", "intron"} and asm in {HELIAN, ORO}:
                key = (
                    (r["parent"] or r["record_id"])
                    .removeprefix("gene-")
                    .replace("_", "")
                )
                domain, hit = models.get(key, (False, False))
                if f == "cds" and (domain or hit):
                    return "model.homology"
                if f != "cds" and domain:
                    return "plant.infer"
                if asm == HELIAN:
                    return "submit.build"
        if props and f in {"cds", "3utr", "5utr", "intron"}:
            return props["rule"]
        return "open.origin"

    choices = {f: update(f) for f in set(r["feature"])}
    return [
        choices[f] if v == "open.origin" else v
        for v, f in zip(keys, r["feature"], strict=True)
    ]


def submissions(ledgers):
    methods = json.loads((CACHE / "submitter-methods.json").read_text())
    candidates = json.loads((CACHE / "genbank.json").read_text())
    extra = {k: t for k, t, _, _ in DECISIONS}
    rfam = families()
    for asm, r in candidates.items():
        name = r.pop("scientific_name")
        pr = json.loads(r["provenance"])
        props = methods.get(asm)
        if props:
            pr.update(project_url=props["url"], method=props["method"])
        else:
            pr["project_url"], pr["method"] = EXTRA[asm]
        models = None
        if asm in {HELIAN, ORO, OCTOPUS}:
            models, added = {HELIAN: helia, ORO: orobanche, OCTOPUS: octopus}[asm]()
            pr["companion"] = added
        if asm in {HELIAN, ORO, SOLANUM}:
            pr["family_definitions"] = FAMILY_URL
        r["provenance"] = pr
        table = pq.read_table(ledgers / (r["id"] + ".parquet"))
        cols = []
        for chunk in table.to_batches(max_chunksize=8192):
            cols.append(
                pa.array(
                    [reassess(asm, d, models, rfam, props) for d in chunk.to_pylist()]
                )
            )
        table = table.set_column(
            table.column_names.index("decision"), "decision", pa.chunked_array(cols)
        )
        counts = summarize(table, rules() | extra)
        print(
            asm,
            name,
            [f for f, c in counts.items() if set(c) & {"1", "2", "3"}],
            flush=True,
        )
        yield dict(
            replace=r["id"],
            release=r,
            scientific_name=name,
            assembly_name=asm,
            counts=counts,
        )


if __name__ == "__main__":
    (CACHE / "genbank-decisions.json").write_text(
        json.dumps(
            [
                dict(
                    id=k,
                    version=1,
                    tier_id=t,
                    status="assessed",
                    scope={"GenBank": f},
                    reason=why,
                    citation="",
                )
                for k, t, f, why in DECISIONS
            ]
        )
    )
    with gzip.open(CACHE / "genbank.partial.gz", "wt") as f:
        for r in submissions(Path(sys.argv[1])):
            print(json.dumps(r), file=f)
    (CACHE / "genbank.partial.gz").replace(CACHE / "genbank.jsonl.gz")
