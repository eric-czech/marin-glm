"""Summarize the WBPS19 coordinate sets supplied by helminth genome projects."""

import collections
import gzip
import hashlib
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import project
from annotations.bulk import gff_counts
from annotations.ensembl import ROOT, fetch, ident
from annotations.ensembl_wormbase import CAENO, coding_rule
from annotations.ncbi_taxa import Taxonomy, named_species

BASE = "https://ftp.ebi.ac.uk/pub/databases/wormbase/parasite/releases/WBPS19/"
SITE = "https://parasite.wormbase.org"
PROVIDER = "WormBase"
FOLDER = ROOT / "parasite"
CITATION = "https://pmc.ncbi.nlm.nih.gov/articles/PMC5486357/"


def metadata(line):
    md5, path = line.split()
    _, name, prj, file = path.split("/")
    slug = name.capitalize() + "_" + prj.replace("_", "").lower()
    link = f"{SITE}/{slug}/Info/Index/"
    cached = ROOT / "pages" / (prj + ".html")
    if not cached.exists() or file not in cached.read_text():
        cached = FOLDER / (slug + ".html")
    fetch(link, cached)
    data = cached.read_text()
    if file not in data:
        raise ValueError("GFF3 does not match project page " + link)
    taxid = int(re.search(r"taxonomy/(\d+)", data)[1])

    def text(x):
        return html.unescape(re.sub("<[^>]+>", "", x)).strip()

    table = {text(k): text(v) for k, v in re.findall(r"<td.*?>(.*?)</td><td.*?>(.*?)</td>", data)}
    asm = table["Assembly"].split(",")[0].strip()
    acc = re.search(r"GC[AF]_\d+\.\d+", table["Assembly"])
    return {
        "t": taxid,
        "prj": prj,
        "source": table["Data Source"],
        "date": table["Annotation Version"],
        "asm": asm,
        "acc": acc[0] if acc else "WormBase:" + prj + ":" + asm,
        "size": int(table["Genome Size"].replace(",", "")),
        "md5": md5,
        "name": name.replace("_", " ").capitalize(),
        "url": BASE + path,
        "page": link,
    }


def census():
    checksums = ROOT / "wbps.txt"
    fetch(BASE + "CHECKSUMS", checksums)
    # The depositors withdrew PRJEB36431 for contamination (doi:10.1038/s41597-025-04434-w).
    jobs = [
        l
        for l in checksums.read_text().splitlines()
        if l.endswith(".annotations.gff3.gz") and "PRJEB36431" not in l
    ]
    tax = Taxonomy(ROOT.parent / "ncbi/taxa.sqlite")
    FOLDER.mkdir(exist_ok=True)
    rows = []
    with ThreadPoolExecutor(3) as pool:
        work = {pool.submit(metadata, line): line for line in jobs}
        for future in as_completed(work):
            line = work[future]
            try:
                r = future.result()
                sid = tax.species(r["t"])
                r["species"] = sid
                if sid:
                    r["species_name"] = tax.name(sid)
                rows.append(r)
            except (TypeError, ValueError, KeyError, OSError) as exc:
                print(line, exc, flush=True)
    if len(rows) != len(jobs):
        raise ValueError("Incomplete ParaSite assembly manifest")
    (FOLDER / "manifest.json").write_text(json.dumps(sorted(rows, key=lambda r: r["url"])))


# Evidence documented by the depositing projects or WormBase for the
# archived build. A study-wide alignment protocol is T2 only for the
# coding models. Exact InterPro tags remain separately identifiable.
WB18 = "https://wbparasite.wordpress.com/2023/04/13/wormbase-parasite-release-18-our-biggest-update-yet/"
STUDIES = [
    ("PRJNA764088 PRJNA702104 PRJNA767548 PRJNA885486", WB18, "WormBase reports RNA-assisted annotation"),
    (
        "PRJEA36577",
        WB18,
        "RNA-seq and Iso-Seq. The v10 release reports a manually curated subset without individual review tags",
    ),
    (
        "PRJNA257433",
        "10.1038/ncomms10513",
        "The supplementary methods describe native transcript alignments and homology-based gene prediction",
    ),
    (
        "PRJNA834627",
        "10.1111/1755-0998.13752",
        "Paired genome and transcriptome data across the six Aphelenchoides isolates",
    ),
    ("PRJNA953805", "10.1093/nar/gkad647", "RNA-seq and protein evidence"),
    (
        "PRJEB8714",
        "10.1371/journal.pgen.1006777",
        "Species-specific transcribed sequences and reference protein alignments",
    ),
    ("PRJNA784955", "10.1093/gbe/evac042", "Long- and short-read transcript evidence from the two strains"),
    ("PRJNA695196", "10.1186/s12864-021-07914-6", "RNA-seq evidence for intron and exon structures"),
    ("PRJEB40642", "10.1038/s41598-021-85967-z", "Intron and comparative protein evidence"),
    (
        "PRJEB47283",
        "10.12688/wellcomeopenres.17258.2",
        "Spliced protein alignments from other animals. No native RNA evidence",
    ),
    ("PRJDB3143", "10.1186/s12864-017-3860-x", "Mapped transcript evidence"),
    ("PRJEB8992", "10.1186/s12864-017-3574-0", "Native transcripts and gene models from two related species"),
    ("PRJNA754835", "10.1038/s42003-022-03125-1", "RNA-seq and earlier gene models"),
    (
        "PRJEB506",
        "10.1038/s42003-020-01377-3",
        "Full-length transcript isoforms, RNA-seq and targeted community revision",
    ),
    ("PRJNA381081", "10.1186/s12864-019-5485-8", "Iso-Seq, RNA-seq and EST alignments"),
    ("PRJEB30942", "10.1038/s41597-019-0311-3", "Native transcript alignments"),
    ("PRJNA413383", "10.1186/s12864-019-5752-8", "Native RNA-seq and protein homology"),
    (
        "PRJNA284523 PRJNA179523 PRJNA245325 PRJNA219632",
        "10.1093/gigascience/giaa073",
        "Native transcript and protein evidence for each project",
    ),
    ("PRJNA454344", "10.1093/gigascience/giy146", "Adult-stage RNA-seq mapping"),
    ("PRJEB53331", "10.1093/g3journal/jkac215", "Protein and transcript alignments"),
    ("PRJNA729714", "10.2478/jofnem-2024-0009", "Intron and protein hints from native transcript data"),
    (
        "PRJEB46690",
        "10.1038/s41559-022-01980-z",
        "Native transcript assembly and mapped P. pacificus proteins",
    ),
    (
        "PRJNA78265",
        "10.1371/journal.ppat.1010288",
        "Projected earlier models and short- and long-read transcripts",
    ),
    ("PRJNA353610", "10.21307/jofnem-2020-003", "Native RNA-seq alignments"),
    ("PRJNA307624", "10.1093/dnares/dsy020", "RNA-seq and protein homology"),
    (
        "PRJNA208415 PRJNA208416",
        "10.1038/ng.3012",
        "Native transcript alignments and homologous gene evidence",
    ),
]


def study(r):
    key = r["prj"].split("_")[-1]
    if key == "PRJEB44434" and r["name"].split()[-1] in {
        "bovis",
        "curassoni",
        "haematobium",
        "margrebowiei",
        "mattheei",
        "rodhaini",
        "regenti",
    }:
        return WB18, "WormBase reports RNA-assisted gene annotation for this assembly"
    if key == "PRJEB27334" and r["species"] != 1195657:
        # Six totals match table 1's revised annotations. P. japonicus differs.
        return (
            "https://doi.org/10.1186/s12864-021-07529-x",
            "Transcript alignments and P. pacificus protein models",
        )
    for projects, ref, note in STUDIES:
        if key in projects.split():
            return ref if ref.startswith("https:") else "https://doi.org/" + ref, note
    return None


RULES = {
    "worm.project": (
        2,
        "The depositing genome project used transcript or spliced protein evidence to annotate coding structures. The release identifies the relevant study and method. Support for individual boundaries is not specified.",
        CITATION,
    ),
    "worm.interpro": (
        2,
        "WormBase ParaSite reports a specific InterPro entry for this transcript. This supports coding identity. Exon boundaries are still inferred, and the match does not support UTRs or introns.",
        CITATION,
    ),
    "worm.core": (
        2,
        "Coding model from the core WormBase release. WormBase revises these reference models using transcript and comparative evidence. Boundaries remain inferred.",
        CITATION,
    ),
    "worm.50hgp": (
        2,
        "The Wellcome Sanger Institute 50 Helminth Genomes annotation combined gene predictions with coding and transcript alignments. The project identifies this gene set as 50HGPpatch.",
        "https://doi.org/10.1038/s41588-018-0262-1",
    ),
    "worm.para": (
        3,
        "A traceable community model imported by WormBase ParaSite. No individual feature-support tag was found for this type.",
        CITATION,
    ),
}


def queue():
    rows = json.loads((FOLDER / "manifest.json").read_text())
    covered = {
        prj
        for name, prj in (line.split() for line in CAENO.splitlines())
        if coding_rule(name, prj) != "worm.archive"
    } | {"PRJNA13758"}
    # Prefer WS298 whenever its coding provenance is stronger. In three
    # projects the ParaSite distribution supplies additional InterPro calls.
    # Link distributions of the same assembly and build to one origin.
    aliases = {}
    caeno = ROOT / "worms.gz"
    if caeno.exists():
        with gzip.open(caeno) as src:
            for row in map(json.loads, src):
                release = row["release"]
                aliases[(release["assembly_id"], release["provenance"].get("genebuild"))] = release["id"]
    for row in rows:
        row["origin_id"] = aliases.get((row["acc"], row["date"]))
    return [
        r
        for r in rows
        if r["species"]
        and (named_species(r["species_name"]) or r["name"] == "Paragonimus skrjabinimiyazakii")
        and r["prj"] not in covered
    ]


def one(r):
    provenance = study(r)
    file = FOLDER / (ident(r) + ".gz")
    fetch(r["url"], file, timeout=12000)
    try:
        with file.open("rb") as source:
            checksum = hashlib.md5()
            for chunk in iter(lambda: source.read(1 << 20), b""):
                checksum.update(chunk)
        md5 = checksum.hexdigest()
        if md5 != r["md5"]:
            raise ValueError("Provider checksum mismatch")
        models = {}
        sources = collections.Counter()
        known = (
            "worm.core"
            if r["source"] == "WormBase"
            else "worm.50hgp"
            if r["date"] == "2014-06-50HGPpatch"
            else "worm.para"
        )
        with gzip.open(file, "rb") as f:
            for row in f:
                if b"\tID=transcript:" not in row:
                    continue
                parts = row.rstrip().split(b"\t")
                sources[parts[1].decode()] += 1
                if known == "worm.para" and re.search(rb"InterPro accession:IPR\d+", parts[-1]):
                    tx = parts[-1].split(b";")[0][3:].decode()
                    models[(tx, "cds", "open.origin")] = "worm.interpro"
        remap = {"open.origin": "worm.para"}
        for cls in ("cds", "intron", "5utr", "3utr"):
            remap[cls, "open.origin"] = "worm.project" if provenance and cls in {"cds", "intron"} else known
        ct = gff_counts(
            file,
            PROVIDER,
            family="ensembl",
            remap=remap,
            model_remap=models,
            extra_rules={k: v[0] for k, v in RULES.items()},
        )
        if not ct or "cds" not in ct:
            raise ValueError("No coding models")
        key = ident(r)
        release = {
            "id": key,
            "ncbi_taxid": r["species"],
            "assembly_id": r["acc"],
            "provider_id": PROVIDER,
            "url": r["url"],
            "version": "WBPS19",
            "sha256": project.sha(file),
            "origin_id": r.get("origin_id") or key,
            "producer": r["source"],
            "name": "WormBase ParaSite · " + r["prj"] + " · WBPS19",
            "provenance": {
                "basis": "native GFF3",
                "project_url": r["page"],
                "genebuild": r["date"],
                "sources": dict(sources),
                "method": "WormBase ParaSite · " + r["source"],
            },
        }
        if provenance:
            release["provenance"].update(citation=provenance[0], method=provenance[1])
        if (
            r["prj"] == "PRJEB1201"
            and r["asm"] == "P_xenopodis_South_Africa_v1_0_4"
            and r["size"] == 617344661
        ):
            # The provider lists only the name. BioProject, assembly name
            # and length identify this release in the NCBI assembly summary.
            release["assembly_id"] = "GCA_900617795.1"
        return {
            "scientific_name": r["species_name"],
            "assembly_name": r["asm"],
            "release": release,
            "counts": ct,
        }
    finally:
        file.unlink()


def collect(jobs):
    out = ROOT / "parasite.gz"
    rows = []
    if out.exists():
        with gzip.open(out) as src:
            rows = list(map(json.loads, src))
    seen = {r["release"]["id"] for r in rows}
    expected = queue()
    print(len(expected), "ParaSite references", len(seen), "completed", flush=True)
    with ThreadPoolExecutor(jobs) as pool:
        work = {pool.submit(one, r): r for r in expected if ident(r) not in seen}
        for task in as_completed(work):
            r = work[task]
            try:
                row = task.result()
            except (ValueError, OSError) as exc:
                print("Error", r["url"], exc, flush=True)
                continue
            print(r["name"], r["prj"], flush=True)
            rows.append(row)
            with gzip.open(out, "at") as f:
                print(project.compact(row), file=f)
    decisions = []
    for k, (tier, reason, cite) in RULES.items():
        features = sorted(
            {
                cl
                for row in rows
                for cl, ct in row["counts"].items()
                if k in ct.get(str(tier), {}).get("why", {})
            }
        )
        decisions.append(
            {
                "id": k,
                "version": 1,
                "status": "assessed",
                "tier_id": tier,
                "reason": reason,
                "citation": cite,
                "scope": {PROVIDER: features},
            }
        )
    (ROOT / "parasite-decisions.json").write_text(json.dumps(decisions))
    if len(rows) != len(expected):
        raise ValueError("Incomplete WBPS19 counts")


if __name__ == "__main__":
    if not (FOLDER / "manifest.json").exists():
        census()
    collect(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
