"""Count specialist animal regulatory evidence by provider and assembly."""

import gzip
import json

from annotations.specialist_imports import CACHE, digest, fetch
from annotations.specialist_imports.regulatory import release

DANIO = "https://danio-code.irb.hr"
DANIO_REF = "https://doi.org/10.1038/s41588-022-01089-w"
STAGES = ["Dome", "Epi75", "Hpf12", "Prim5", "LongPec"]


def danio():
    for build in (10, 11):
        asm = f"danRer{build}"
        rows = []
        inputs = []
        names = [f"{stage}_ChromHMM.bed.gz" for stage in STAGES] + [
            f"transgenic_enhancers_{asm}.bed.gz"
        ]
        if build == 10:
            names += ["eRNA_enhancers.bed.gz"]
        for name in names:
            url = f"{DANIO}/files/annotations/{asm}/{name}"
            path = fetch(url, CACHE / asm / name)
            inputs.append(dict(url=url, sha256=digest(path)))
            count = 0
            with gzip.open(path, "rt") as f:
                for line in f:
                    seq, a, b, state, *_ = line.split()
                    feature = "enhancer"
                    reason = "C.reporter"
                    if "rna" in name.lower():
                        reason = "P.cage"
                    elif "ChromHMM" in name:
                        reason = "P.chromatin"
                        if state not in {"1_TssA1", "2_TssA2", "5_EnhA1"}:
                            continue
                        if state.startswith(("1", "2")):
                            feature = "promoter"
                    count += 1
                    if seq in {"chrMT", "chrM"} or "alt" in seq.lower():
                        reason = "O.nonprimary"
                    rows.append((seq, int(a), int(b), ".", feature, reason))
            assert count > 0, name
        manifest = CACHE / asm / "inputs.json"
        manifest.write_text(json.dumps(inputs, sort_keys=True))
        method = (
            "Transgenic reporter-validated enhancers from the consortium's curated catalog. "
            "ChromHMM active TSS 1/2 and active enhancer, excluding flanking, weak and primed states, across five developmental stages."
        )
        if build == 10:
            method += " Includes bidirectional nuclear CAGE enhancer candidates. Exact duplicate sites count once."
        x = release(
            7955,
            asm,
            "Danio rerio",
            "DANIO-CODE",
            "DANIO-CODE",
            DANIO + "/atlas/",
            f"developmental atlas · {asm}",
            manifest,
            rows,
            {},
            method,
            DANIO_REF,
        )
        x["release"]["provenance"]["inputs"] = inputs
        yield x


TROUT = "https://osf.io/download/zck3a/"
TROUT_ASM = "GCF_013265735.2_USDA_OmykA_1.1"
TROUT_SIZES = f"https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF/013/265/735/{TROUT_ASM}/{TROUT_ASM}_assembly_report.txt"


def trout():
    path = fetch(TROUT, CACHE / "trout.csv")
    rp = fetch(TROUT_SIZES, CACHE / "trout-lengths")
    refs = {
        d[6]: d
        for line in rp.read_text().splitlines()
        if not line.startswith("#") and len(d := line.split("\t")) == 10
    }
    lens = {ch: int(d[8]) for ch, d in refs.items()}
    rows = set()
    features = {"TSSA": "promoter", "Str_Enh": "enhancer"}
    with path.open() as f:
        assert next(f).startswith("Chromosome,Annot.Start")
        for l in f:
            seq, _, _, _, a, b, s = l.strip().split(",")
            if s in features:
                assert 0 <= int(a) < int(b) <= lens[seq], l
                reason = (
                    "P.chromatin"
                    if refs[seq][7] == "Primary Assembly"
                    else "O.nonprimary"
                )
                rows.add((seq, int(a), int(b), ".", features[s], reason))
    method = (
        "ChromHMM active TSS and strong enhancer, taking State Start and State End in Additional File 7. "
        "Only states in the supplied annotation overlap table contribute. Exact duplicate states across gene features count once. "
        "These are distinct observed spans across the file, not average counts per tissue."
    )
    x = release(
        8022,
        "GCF_013265735.2",
        "Oncorhynchus mykiss",
        "FAANG",
        "Salem et al.",
        TROUT,
        "rainbow trout · Additional File 7",
        path,
        sorted(rows),
        {},
        method,
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC11629980/",
        lens,
    )
    x["release"]["provenance"]["sizes"] = {"url": TROUT_SIZES, "sha256": digest(rp)}
    yield x


REDFLY = "https://redfly.ccr.buffalo.edu"
RED_BUILDS = {
    "dmel": (7227, "dm6", "Drosophila melanogaster"),
    "aaeg": (7159, "AaegL5", "Aedes aegypti"),
    "agam": (7165, "AgamP4", "Anopheles gambiae"),
    "tcas": (7070, "Tcas5.2", "Tribolium castaneum"),
}
RED_EXCLUDED = "redfly.class"
RED_DECISION = dict(
    id=RED_EXCLUDED,
    tier_id=4,
    version=1,
    status="assessed",
    scope={"REDfly": ["enhancer"]},
    citation=REDFLY + "/jbrowse",
    reason="CRM lacks an explicit positive reporter and expression, or has a name suggesting repression, silencing or promoter activity. Excluded from enhancer counts.",
)


def redfly():
    assay = {
        "STARR-seq",
        "Reporter construct (in vivo)",
        "Reporter construct (cell culture)",
        "Reporter construct (in vitro assay)",
        "sFACS-seq",
    }
    for code, build in RED_BUILDS.items():
        base = f"{REDFLY}/data/jbrowse/{code}/{code}"
        u = base + "_crm.gff.bgz"
        rp = fetch(base + ".fa.bgz.fai", CACHE / "redfly" / (code + ".fa.bgz.fai"))
        lens = {
            d[0]: int(d[1]) for l in rp.read_text().splitlines() if (d := l.split())
        }
        path = fetch(u, CACHE / "redfly" / (code + "_crm.gff.bgz"))
        version = None
        rows = []
        with gzip.open(path, "rt") as f:
            for line in f:
                if line.startswith("#source-version"):
                    version = line.split()[-1]
                if line.startswith("#"):
                    continue
                seq, source, kind, a, b, _, _, _, attributes = line.strip().split("\t")
                assert (
                    source == "REDfly"
                    and kind == "REDfly_CRM"
                    and 1 <= int(a) <= int(b) <= lens[seq]
                )
                attrs = dict(d.split("=", 1) for d in attributes.split(";") if "=" in d)
                positive = (
                    attrs.get("is_CRM") == "true"
                    and attrs.get("is_negative") == "false"
                    and attrs.get("Expression")
                    and attrs.get("Evidence") in assay
                    and not any(
                        w in attrs["Name"].lower()
                        for w in ("promoter", "repress", "silenc")
                    )
                )
                rows.append(
                    (
                        seq,
                        int(a) - 1,
                        int(b),
                        ".",
                        "enhancer",
                        "C.reporter" if positive else RED_EXCLUDED,
                    )
                )
        assert version
        method = (
            "Native CRM JBrowse track. Positive CRM reporter calls with an expression context count as enhancer activity. "
            "Constructs can be assayed in a heterologous host. Other CRM types and ambiguous names are excluded. "
            "All coordinates checked against the corresponding JBrowse reference index."
        )
        x = release(
            *build,
            "REDfly",
            "REDfly",
            u,
            version + " · CRM",
            path,
            rows,
            {RED_EXCLUDED: 4},
            method,
            REDFLY + "/jbrowse",
            lens,
        )
        x["release"]["provenance"]["sizes"] = {
            "url": base + ".fa.bgz.fai",
            "sha256": digest(rp),
        }
        yield x
    (CACHE / "redfly-decisions.json").write_text(json.dumps([RED_DECISION]))


def write(name, generator):
    with gzip.open(CACHE / (name + ".jsonl.gz"), "wt") as f:
        for row in generator():
            print(row["release"]["name"], list(row["counts"]), flush=True)
            print(json.dumps(row), file=f)


if __name__ == "__main__":
    write("danio", danio)
    write("trout", trout)
    write("redfly", redfly)
