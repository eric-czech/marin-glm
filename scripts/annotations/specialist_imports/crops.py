"""Primary plant releases with native structural annotation outside major catalogs."""

import gzip
import json
import re
from collections import Counter

from annotations.specialist_imports import digest, fetch
from annotations.specialist_imports.native import CACHE, DIR, GWH, Taxonomy, counted

SPUD = "SpudDB"
MUSA = "Ornamental Musa genomes"
CYM = "Lemongrass genome"
CUMIN = "CuminGRdb"
REF = {
    SPUD: "https://spuddb.uga.edu/S_candolleanum_v1_0_download.shtml",
    MUSA: "https://pmc.ncbi.nlm.nih.gov/articles/PMC11101321/",
    CYM: "https://pmc.ncbi.nlm.nih.gov/articles/PMC11312390/",
    CUMIN: "https://database.cdfd.org.in/cumingrdb/",
}
PROVIDERS = [
    dict(id=k, name=k, notes=n, reference=REF[k])
    for k, n in (
        (SPUD, "Native potato genome annotations from the University of Georgia."),
        (MUSA, "Chromosome-level M. ornata and M. velutina annotations."),
        (CYM, "Cymbopogon flexuosus SG-01 annotations for both phased haplotypes."),
        (
            CUMIN,
            "GC-3 cumin gene annotations from the Centre for DNA Fingerprinting and Diagnostics.",
        ),
    )
]


def cumin(tax, url, path):
    domains = set()
    with open(
        fetch(
            "https://zenodo.org/api/records/22015054/files/Cuminum_cyminum_functional_annotation.tsv/content",
            DIR / "cumin.tsv",
        )
    ) as f:
        header = next(f)
        assert header.rstrip().split("\t")[-1] == "InterPro_Signatures"
        for line in f:
            cols = line.rstrip("\n").split("\t")
            if re.search(r"\b(?:PF|IPR|PTHR)\d", cols[-1]):
                domains.add(tuple(cols[1:5]))
    keys = {}
    pasa = set()
    with open(path) as f:
        for line in f:
            if line.startswith("# PASA_UPDATE:"):
                pasa.add(line.split()[2].rstrip(","))
            if "\tmRNA\t" not in line:
                continue
            seq, _, _, start, end, _, strand, _, attrs = line.rstrip().split("\t")[:9]
            tx = re.search(r"\bID=([^;]+)", attrs)[1]
            keys[tx] = seq, start, end, strand
    frequency = Counter(keys.values())
    models = {}
    for tx, pos in keys.items():
        if tx in pasa:
            for feat in ("cds", "intron", "5utr", "3utr"):
                models[tx, feat, "open.origin"] = "study.align"
        elif frequency[pos] == 1 and pos in domains:
            models[tx, "cds", "open.origin"] = "model.homology"
    assert len(models) > 18000
    m = "EVM models. PASA_UPDATE records identify transcript-supported revisions. Otherwise a uniquely matched contig, strand and transcript extent with a Pfam, InterPro or PANTHER signature supports only the CDS."
    row = counted(
        52462,
        tax.name(52462),
        "Cumin GC-3",
        "GC-3",
        CUMIN,
        CUMIN,
        url,
        path,
        m,
        REF[CUMIN],
        "submit.build",
        models=models,
    )
    row["release"]["provenance"].update(
        evidence_sha256=digest(DIR / "cumin.tsv"),
        evidence_url="https://zenodo.org/records/22015054/files/Cuminum_cyminum_functional_annotation.tsv",
    )
    return row


def entries(tax):
    import hashlib

    for name, url, md5 in [
        [
            "Musa_ornata.gff3",
            "https://ndownloader.figshare.com/files/44764039",
            "ca28899475a3138836393a2673166302",
        ],
        [
            "Musa_velutina.gff3",
            "https://ndownloader.figshare.com/files/44764042",
            "03050c3b69ccece45a19c8147d711766",
        ],
        [
            "hap1.genome.gff",
            "https://ndownloader.figshare.com/files/63957735",
            "c86ae5084f8867b89b5ea9dd849f1b31",
        ],
        [
            "hap2v1.genome.gff",
            "https://ndownloader.figshare.com/files/63957741",
            "b8b539b753973490618b8612e37cb447",
        ],
        [
            "Cuminum_cyminum_structural_gene_annotation.gff3",
            "https://zenodo.org/api/records/22015054/files/Cuminum_cyminum_structural_gene_annotation.gff3/content",
            "6c9b5ec846839b35ebccb19b41c2a4c8",
        ],
    ]:
        with fetch(url, DIR / name).open("rb") as src:
            assert hashlib.file_digest(src, "md5").hexdigest() == md5
        if name.startswith("Cumin"):
            yield cumin(tax, url, DIR / name)
            continue
        if name.startswith("Musa"):
            provider = MUSA
            t = 160690 if "ornata" in name else 228181
            asm = "Mo 2024" if t == 160690 else "Mv 2024"
            method = "The submitting project ran funannotate with transcript and protein homology evidence, including model updates after the initial predictions."
        else:
            t = 79835
            provider = CYM
            asm = "SG-01 " + name.split(".")[0]
            method = "The submitting project combined GeMoMa protein homology, RNA-seq and ab initio predictions and modeled transcript ends with PASA. Coordinates apply to the named haplotype."
        yield counted(
            t,
            tax.name(t),
            asm,
            asm,
            provider,
            provider,
            url,
            DIR / name,
            method,
            REF[provider],
        )
    t = 315336
    yield counted(
        t,
        tax.name(t),
        "Scand v1",
        "Scand v1 HC",
        SPUD,
        "Buell Lab",
        "https://spuddb.uga.edu/data/S_candolleanum_v1_0/S_candolleanum_v1.0.gene_models.hc.gff3.gz",
        DIR / "spud.gz",
        "Study-designated high-confidence gene models on Scand v1. The HC assignment is at the model level. Specific Pfam matches and matched expression are not both available here.",
        REF[SPUD],
        "spud.hc",
    )
    t = 52545
    asm = "GWHAZTO00000000"
    yield counted(
        t,
        tax.name(t),
        asm,
        "PPR1",
        GWH,
        "Yu et al.",
        "https://download.cncb.ac.cn/gwh/Plants/Oryza_PPR1_GWHAZTO00000000/GWHAZTO00000000.gff.gz",
        DIR / "altagz",
        "PPR1 is Oryza alta. EVM combined gene structure evidence including protein, transcript and de novo predictions.",
        "https://doi.org/10.1016/j.cell.2021.01.013",
    )


def collect():
    tax = Taxonomy(CACHE.parent / "ncbi/taxa.sqlite")
    with gzip.open(CACHE / "crops.partial.gz", "wt") as f:
        for r in entries(tax):
            print(
                r["assembly_name"],
                r["scientific_name"],
                {k: v["n"] for k, v in r["counts"]["cds"].items()},
                flush=True,
            )
            print(json.dumps(r), file=f)
    (CACHE / "crops.partial.gz").replace(CACHE / "crops.jsonl.gz")
    (CACHE / "crops-providers.json").write_text(json.dumps(PROVIDERS))


if __name__ == "__main__":
    collect()
