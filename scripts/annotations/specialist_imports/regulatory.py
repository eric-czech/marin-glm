"""Recount coordinate-backed specialist regulatory releases.

Only aggregate coverage and provider attribution leave the cache.
"""

import collections
import gzip
import hashlib
import json
import zipfile

import pyarrow as pa
from annotations.bulk import rules
from annotations.intervals import FIELDS
from annotations.specialist_imports import CACHE, digest, fetch
from annotations.tier_counts import summarize


def release(
    taxid,
    assembly,
    name,
    provider,
    producer,
    source,
    version,
    path,
    rows,
    decision,
    method,
    paper,
    sizes=None,
):
    # Max observed endpoint per sequence gives conservative complete-window counts.
    records = [
        (seq, sizes[seq] if sizes else b, 0 if sizes else 1, f, a, b, strand, k)
        for seq, a, b, strand, f, k in rows
    ]
    counts = summarize(
        pa.Table.from_arrays(list(zip(*records)), names=FIELDS), rules() | decision
    )
    key = f"{taxid}/{assembly}/{version}/{source}"
    out = dict(
        id=hashlib.sha256(key.encode()).hexdigest()[:20],
        provider_id=provider,
        ncbi_taxid=taxid,
        assembly_id=assembly,
        version=version,
        name=provider + " · " + version,
        producer=producer,
        url=source,
        sha256=digest(path),
        origin_id=None,
        provenance=dict(basis="placements", method=method, project_url=paper),
    )
    return dict(
        release=out, counts=counts, scientific_name=name, assembly_name=assembly
    )


YEAST_URL = "https://pmc-oa-opendata.s3.amazonaws.com/PMC7849388.1/supp_gr.264325.120_Supplemental_Datasets.zip"
YEAST = {
    "S. cerevisiae": (4932, "R64-2-1", "Saccharomyces cerevisiae"),
    "S. paradoxus": (27291, "N17 (Fay lab)", "Saccharomyces paradoxus"),
    "S. mikatae": (114525, "YGOB S. mikatae v7-Aug2012", "Saccharomyces mikatae"),
    "S. bayanus": (230603, "GCA_000167035.1", "Saccharomyces uvarum"),
    "N. castellii": (27288, "GCF_000237345.1", "Naumovozyma castellii"),
    "L. kluyveri": (4934, "YGOB L. kluyveri v7-Aug2012", "Lachancea kluyveri"),
    "K. waltii": (4914, "YGOB K. waltii v7-Aug2012", "Lachancea waltii"),
    "K. lactis": (28985, "GCF_000002515.1", "Kluyveromyces lactis"),
    "C. albicans": (5476, "GCF_000182965.3", "Candida albicans"),
    "Y. lipolytica": (4952, "GCF_000002525.2", "Yarrowia lipolytica"),
    "Sch. pombe": (4896, "ASM294v2", "Schizosaccharomyces pombe"),
    "Sch. japonicus": (4897, "GCA_000149845.2", "Schizosaccharomyces japonicus"),
}
CROSS = "yeast.transfer"
YEAST_PAPER = "https://doi.org/10.1101/gr.264325.120"
DECISIONS = [
    dict(
        id=CROSS,
        version=1,
        tier_id=4,
        status="assessed",
        scope={"YeasTSS": ["promoter"]},
        reason="Culture IFO 11022 is S. × bayanus but the reported coordinates are on S. uvarum CLIB 533. The assay cannot establish initiation on the latter.",
        citation=YEAST_PAPER,
    )
]


def yeasts():
    path = fetch(YEAST_URL, CACHE / YEAST_URL.split("/")[-1])
    groups = collections.defaultdict(list)
    with zipfile.ZipFile(path) as z:
        for line in z.read("Dataset/Dataset S13.txt").splitlines()[4:]:
            s, num, ch, start, end, left, right, width, strand, dom, tpm = (
                line.decode().split("\t")[:11]
            )
            assert 1 <= int(start) <= int(left) <= int(right) <= int(end)
            assert int(right) - int(left) + 1 == int(width) and float(tpm) >= 1
            key = "C.init"
            if ch in {"NC_006077.1", "NC_002659.1", "AB325691", "MTR", "MT", "chrM"}:
                key = "O.nonprimary"
            if s == "S. bayanus":
                key = CROSS
            groups[s].append((ch, int(left) - 1, int(right), strand, "promoter", key))
    assert set(groups) == set(YEAST)
    for s, rows in groups.items():
        method = "Lin et al. qualified core promoters by CAGE. Each interval is the 10th–90th percentile span of one supplied start-site cluster in Dataset S13. Reference names follow Table S1 and sequence identifiers in S1–S13."
        if s == "K. lactis":
            method += " S13 uses K. lactis RefSeq contigs NC_006037–42. Table S1 misprints the L. kluyveri accession for this sample."
        if s == "S. bayanus":
            method += " S. × bayanus IFO 11022, TaxID 4931, was mapped onto S. uvarum. Excluded from native evidence."
        yield release(
            *YEAST[s],
            "YeasTSS",
            "Lin et al.",
            YEAST_URL,
            "Lin et al. 2021 · S13",
            path,
            rows,
            {CROSS: 4},
            method,
            YEAST_PAPER,
        )


if __name__ == "__main__":
    with gzip.open(CACHE / "yeasts.jsonl.gz", "wt") as f:
        for row in yeasts():
            print(json.dumps(row), file=f)
    (CACHE / "yeast-decisions.json").write_text(json.dumps(DECISIONS))
