"""Count selected native land plant releases with assembly-specific provenance.

FernBase archives are cached gzipped locally, and hornwort ZIP members are
extracted to raw GFFs. The release digest identifies the original GFF bytes
or the provider's compressed input, never local compression metadata.
"""

import gzip
import hashlib
import json
import re

from annotations.ncbi_taxa import Taxonomy
from annotations.specialist_imports import fetch
from annotations.specialist_imports.native import CACHE, DIR, GWH, counted, member_path

MAR, FERN, HORN, TREE = "MarpolBase", "FernBase", "Hornworts UZH", "TreeGenes"
REF = {
    MAR: "https://marchantia.info/about_genome/",
    FERN: "https://fernbase.org/ftp/",
    HORN: "https://www.hornworts.uzh.ch/en/download.html",
    TREE: "https://treegenesdb.org/FTP/Genomes/",
}
P = [
    dict(id=k, name=k, notes=n, reference=REF[k])
    for k, n in (
        (
            MAR,
            "Marchantia polymorpha strain-specific and combined reference gene models.",
        ),
        (
            FERN,
            "Fern community reference annotations. The study and method apply to each release separately.",
        ),
        (
            HORN,
            "Native Anthoceros models from the University of Zurich hornwort genome project.",
        ),
        (
            TREE,
            "Conifer genome models and matching gene-level EnTAP hit tables where available.",
        ),
    )
]
PMC = "https://pmc.ncbi.nlm.nih.gov/articles/"
ALIGN, BUILD = "study.align", "submit.build"
FERNS = {
    "Adiantum_capillus-veneris": (
        13818,
        "Adc",
        "https://doi.org/10.1038/s41477-022-01222-x",
        BUILD,
        "EVM models.",
    ),
    "Alsophila_spinulosa": (
        204586,
        "AlS v3.1",
        "https://fernbase.org/ftp/Alsophila_spinulosa/",
        BUILD,
        "GETA models. An explicit nonzero IntronSupport numerator in the native mRNA identifies models with alignment support.",
    ),
    "Azolla_caroliniana": (
        39631,
        "azca",
        PMC + "PMC12400808/",
        ALIGN,
        "BRAKER3 with transcript and protein evidence.",
    ),
    "Lygodium_microphyllum": (
        148566,
        "v1.1.9",
        PMC + "PMC12501142/",
        ALIGN,
        "BRAKER3 with nine tissues.",
    ),
    "Marsilea_vestita": (
        59764,
        "Mvestita v2 (no UTR)",
        "https://doi.org/10.1111/nph.18652",
        BUILD,
        "MAKER gene models.",
    ),
    "Pteridium_aquilinum": (
        32101,
        "pt_aq",
        REF[FERN] + "Pteridium_aquilinum/",
        BUILD,
        "EASEL gene models.",
    ),
    "Salvinia_cucullata_v2": (
        32188,
        "sacu v2",
        "https://doi.org/10.1073/pnas.2602084123",
        BUILD,
        "GeneMark and AUGUSTUS models.",
    ),
    "Azolla_filiculoides": (
        84609,
        "Azfi v1.1",
        PMC + "PMC6786969/",
        ALIGN,
        "High-confidence MAKER-P gene set integrating transcript and homologous proteins.",
    ),
    "Salvinia_cucullata": (
        32188,
        "Sacu v1.2",
        PMC + "PMC6786969/",
        ALIGN,
        "High-confidence MAKER-P gene set integrating transcript and homologous proteins.",
    ),
    "Salvinia_molesta": (
        167732,
        "sg",
        "https://doi.org/10.1073/pnas.2602084123",
        BUILD,
        "GeneMark and AUGUSTUS models. Subgenomes have separate coordinate systems.",
    ),
}


def fern_rows(tax):
    for endpoint in [
        "Adiantum_capillus-veneris/Adc_genome_Chr_revise_location.gff3",
        "Alsophila_spinulosa/AlS_v3.1_GeneModels.gff3",
        "Azolla_caroliniana/azolla.gff3",
        "Lygodium_microphyllum/Lygodium_microphyllum_v1.1.9.cleaned.FINAL.gene.gff3",
        "Marsilea_vestita/Mvestita_gene_noUTR_v2.gff",
        "Pteridium_aquilinum/pt_aq.gff",
        "Salvinia_cucullata_v2/cucu.gff3",
        "Azolla_filiculoides/Azolla_asm_v1.1/Azolla_filiculoides.gene_models.highconfidence_v1.1.gff",
        "Salvinia_cucullata/Salvinia_asm_v1.2/Salvinia_cucullata.gene_models.highconfidence_v1.2.gff",
        "Salvinia_molesta/subgenome1/sg1.gff3",
        "Salvinia_molesta/subgenome2/sg2.gff3",
    ]:
        url = REF[FERN] + endpoint
        slug = url.split("/ftp/")[1].split("/")[0]
        name = url.split("/")[-1]
        path = DIR / (name + ".gz")
        if not path.exists():
            file = fetch(url, DIR / name)
            data = gzip.compress(file.read_bytes(), 2, mtime=0)
            path.write_bytes(data)
            file.unlink()
        t, v, p, r, m = FERNS[slug]
        if v == "sg":
            v = name.split(".")[0]
        models = {}
        if t == 204586:
            with gzip.open(path, "rt") as f:
                for line in f:
                    if "\tmRNA\t" not in line or not re.search(
                        r"IntronSupport=[1-9]", line
                    ):
                        continue
                    tx = re.search(r"ID=([^;]+);", line).group(1)
                    for feature in ("cds", "intron"):
                        models[tx, feature, "open.origin"] = ALIGN
        row = counted(
            t,
            tax.name(t),
            "FernBase " + str(t) + " " + v,
            v,
            FERN,
            slug + " genome project",
            url,
            path,
            m,
            p,
            r,
            models=models,
        )
        with gzip.open(path, "rb") as f:
            row["release"]["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        yield row


def entries(tax):
    for i in ("", "1", "2"):
        v = "MpTak" + i + "_v7.1r2"
        url = (
            "https://marchantia.info/data/"
            + v
            + ("_standard_genome" if not i else "")
            + "/"
            + v
            + ".gff"
        )
        m = "MarpolBase mapped the v6.1 annotation to v7.1 and manually corrected selected loci. Revision 2 updates gene models on the unchanged reference. Release-level evidence supports the strain projection. Individual models are not presumed to be manually verified."
        yield counted(
            3197,
            tax.name(3197),
            v[:-2],
            v,
            MAR,
            MAR,
            url,
            DIR / (v + ".gff"),
            m,
            REF[MAR],
        )
    for t, tag, member in [
        (41834, "a_agr_bonn", "A_agrestis_Bonn/AagrBONN_genome.gff"),
        (41834, "a_agr_oxford", "A_agrestis_Oxford/AagrOXF_genome.gff"),
        (3234, "a_punct", "A_punctatus/Apunct_genome.gff"),
    ]:
        v = member.split("/")[0] + " 2020"
        url = "https://www.hornworts.uzh.ch/static/download/" + tag + ".zip"
        row = counted(
            t,
            tax.name(t),
            v,
            v,
            HORN,
            "Li et al.",
            url,
            member_path(url, member, tag + ".gff"),
            "EVM integration of transcript, protein, comparative and ab initio predictions. The digest identifies the GFF member.",
            PMC + "PMC8075897/",
        )
        row["release"]["provenance"]["member"] = member
        yield row
    yield counted(
        333970,
        tax.name(333970),
        "GWHBCHF00000000",
        "TK1151",
        GWH,
        "Lin et al.",
        "https://download.cncb.ac.cn/gwh/Plants/Taraxacum_kok-saghyz_Tao_Lin_GWHBCHF00000000/GWHBCHF00000000.gff.gz",
        DIR / "tar.gff.gz",
        "The TK1151 gene model project used RNA-seq evidence. This reference has a separate deposit from other rubber dandelion accessions.",
        "https://doi.org/10.1007/s11427-021-2033-2",
    )
    yield counted(
        45372,
        tax.name(45372),
        "Abal 1.1",
        "Abal 1.1",
        TREE,
        "Silver fir genome project (CNAG)",
        REF[TREE] + "Abal/v1.1/annotation/Abal.1_1.gff.gz",
        DIR / "Abal.gz",
        "CNAG combined transcript and protein alignments with ab initio models.",
        "https://academic.oup.com/g3journal/article/9/7/2039/6026752",
    )
    yield from fern_rows(tax)


def collect():
    tax = Taxonomy(CACHE.parent / "ncbi" / "taxa.sqlite")
    (CACHE / "lineages-providers.json").write_text(json.dumps(P))
    with gzip.open(CACHE / "lineages.partial.gz", "wt") as f:
        for r in entries(tax):
            print(
                r["assembly_name"],
                r["scientific_name"],
                {t: c["n"] for t, c in r["counts"]["cds"].items()},
                flush=True,
            )
            print(json.dumps(r), file=f)
    (CACHE / "lineages.partial.gz").replace(CACHE / "lineages.jsonl.gz")


if __name__ == "__main__":
    collect()
