"""Count WormBase CDS models and check for same-release transcript confirmation."""

import collections
import gzip
import hashlib
import json
import re
import subprocess
import tempfile
import zlib
from pathlib import Path

import project
from annotations.bulk import gff_counts
from annotations.ensembl import ROOT, fetch, ident

BASE = "https://ftp.ebi.ac.uk/pub/databases/wormbase/releases/WS298/species/c_elegans/PRJNA13758/"
PREFIX = "c_elegans.PRJNA13758.WS298."
GTF = BASE + PREFIX + "canonical_geneset.gtf.gz"
GFF = BASE + PREFIX + "annotations.gff3.gz"
CONFIRMED = BASE + "annotation/" + PREFIX + "confirmed_genes.fa.gz"
CITATION = "https://doi.org/10.1093/database/baq039"
METHOD = (
    "WormBase WS298 curated coding models and alignment-inferred transcripts. "
    "The same release supplies a set of fully confirmed coding isoforms. "
    "Ensembl mirrors an older version of these data."
)
PROVIDER = "WormBase"
NOTES = (
    "WS298 includes targeted expert revisions and community gene sets across Caenorhabditis. "
    "Only the C. elegans reference includes a separately identified set of transcript-confirmed CDSs. "
    "ParaSite WBPS19 archives additional worm genome projects and reports InterPro matches. Some models also appear in Ensembl exports."
)
RULES = {
    "worm.confirmed": (
        1,
        "WormBase lists this coding isoform among its transcript-confirmed CDSs. The WS298 model has a unique coding exon layout and matches the confirmed ID and length. The confirmation does not apply to UTRs.",
    ),
    "worm.coding": (
        2,
        "WormBase integrates transcript and comparative evidence with targeted manual revision for coding models. Specific boundaries remain inferred.",
    ),
    "worm.rna": (
        3,
        "Typed noncoding RNA imported from the WormBase gene set without additional record-level validation.",
    ),
}


def metadata():
    """Retain only isoform identifiers and aggregate lengths from the confirmation list."""
    path = ROOT / "worm.meta.json"
    if path.exists():
        return json.loads(path.read_text())
    compressed = subprocess.check_output(["curl", "--retry", "5", "--retry-all-errors", "-fsSL", CONFIRMED])
    ids = {}
    for entry in gzip.decompress(compressed).split(b">")[1:]:
        header, body = entry.split(b"\n", 1)
        key = header.split()[0].decode()
        if key in ids:
            raise ValueError("Nonunique WormBase identifiers")
        ids[key] = len(b"".join(body.split()))
    head = subprocess.check_output(
        ["curl", "--retry", "5", "--retry-all-errors", "-fsSL", "-r", "0-8000", GFF]
    )
    source = zlib.decompressobj(31).decompress(head).decode()
    sizes = dict(re.findall(r"##sequence-region (\S+) 1 (\d+)", source))
    if not ids or set(sizes) != {"I", "II", "III", "IV", "V", "X", "MtDNA"}:
        raise ValueError("Unexpected WS298 reference or confirmation list")
    meta = {"sizes": sizes, "ids": ids, "sha256": hashlib.sha256(compressed).hexdigest()}
    path.write_text(project.compact(meta))
    return meta


def matched(path, confirmed):
    # WormBase appends a numeric suffix for alternative UTR transcripts.
    # Keep coding isoform letters and reject any identifier shared by
    # transcripts whose coding exon placements disagree.
    hits = collections.defaultdict(lambda: collections.defaultdict(list))
    with gzip.open(path, "rt") as src:
        if "WS298" not in src.readline():
            raise ValueError("Unexpected canonical gene set")
        for line in src:
            if "\tCDS\t" not in line:
                continue
            seq, _, _, lo, hi, _, strand, _, attrs = line.rstrip().split("\t", 8)
            t = re.search(r'transcript_id "([^"]+)"', attrs)[1]
            candidate = t if t in confirmed else re.sub(r"\.\d+$", "", t)
            if candidate in confirmed:
                hits[candidate][t].append((seq, int(lo), int(hi), strand))
    accepted = {}
    delta = collections.Counter()
    for key, txs in hits.items():
        layouts = {tuple(sorted(s)) for s in txs.values()}
        if len(layouts) != 1:
            continue
        size = sum(hi - lo + 1 for _, lo, hi, _ in next(iter(layouts)))
        diff = confirmed[key] - size
        delta[diff] += 1
        if diff not in {0, 3}:
            continue
        for t in txs:
            accepted[(t, "cds", "open.origin")] = "worm.confirmed"
    print(len(accepted), "transcripts with a confirmed CDS", delta.most_common(3))
    return accepted


def collect():
    path = ROOT / "worm.gtf.gz"
    fetch(GTF, path)
    meta = metadata()
    model = matched(path, meta["ids"])
    remap = {"open.origin": "worm.rna"}
    for feature in ["cds", "5utr", "3utr", "intron"]:
        remap[(feature, "open.origin")] = "worm.coding"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        sizes = Path(tmp) / "sizes.tsv"
        sizes.write_text("".join(f"{k}\t{n}\t0\t{int(k == 'MtDNA')}\n" for k, n in meta["sizes"].items()))
        counts = gff_counts(
            path,
            PROVIDER,
            family="gtf",
            sizes=sizes,
            remap=remap,
            model_remap=model,
            extra_rules={key: v[0] for key, v in RULES.items()},
        )
    k = ident({"url": GTF})
    release = {
        "id": k,
        "ncbi_taxid": 6239,
        "provider_id": PROVIDER,
        "assembly_id": "GCA_000002985.3",
        "url": GTF,
        "version": "WS298",
        "sha256": project.sha(path),
        "name": "WormBase · C. elegans WS298",
        "producer": PROVIDER,
        "origin_id": k,
        "provenance": {
            "basis": "native GTF",
            "method": METHOD,
            "project_url": BASE,
            "confirmed": CONFIRMED,
            "confirmed_sha256": meta["sha256"],
            "sequence_sizes": GFF,
            "matched_transcripts": len(model),
        },
    }
    provider = {"id": PROVIDER, "name": PROVIDER, "notes": NOTES, "reference": CITATION}
    decisions = [
        {
            "id": rule,
            "version": 1,
            "status": "assessed",
            "tier_id": tier,
            "scope": {
                PROVIDER: [f for f, d in counts.items() if rule in d.get(str(tier), {}).get("why", {})]
            },
            "reason": reason,
            "citation": CITATION,
        }
        for rule, (tier, reason) in RULES.items()
    ]
    if not counts["cds"]["1"]["n"]:
        raise ValueError("No confirmed coding models")
    with gzip.open(ROOT / "wormbase.gz", "wt") as out:
        out.write(
            project.compact(
                {
                    "release": release,
                    "counts": counts,
                    "scientific_name": "Caenorhabditis elegans",
                    "assembly_name": "WBcel235",
                }
            )
            + "\n"
        )
    (ROOT / "worm-providers.json").write_text(json.dumps([provider]))
    (ROOT / "worm-decisions.json").write_text(json.dumps(decisions))
    path.unlink()
    (ROOT / "worm.meta.json").unlink()


# WS298 BioProjects used here. Each release is paired with the assembly
# of its project independently of the current version of that species.
CAENO = """angaria PRJNA51225
becei PRJEB28243
bovis PRJEB34497
brenneri PRJNA20035
briggsae PRJNA10731
inopinata PRJDB5687
japonica PRJNA12591
latens PRJNA248912
nigoni PRJNA384657
panamensis PRJEB28259
parvicauda PRJEB12595
quiockensis PRJEB11354
remanei PRJNA53967
remanei PRJNA577507
sinica PRJNA194557
sulstoni PRJEB12601
tribulationis PRJEB12608
tropicalis PRJNA53597
uteleia PRJEB12600
waitukubuli PRJEB12602
zanzibari PRJEB12596"""
BANG = {"parvicauda", "quiockensis", "sulstoni", "tribulationis", "uteleia", "waitukubuli", "zanzibari"}
CURATED = {"brenneri", "briggsae", "japonica", "remanei"}
MORE = {
    "worm.archive": (
        3,
        "Versioned gene set archived by WormBase. Transcript models are identifiable, but these records do not establish support for their individual structures.",
        "https://parasite.wormbase.org/species.html",
    ),
    "worm.bang": (
        2,
        "In this species the genome project used aligned RNA-seq reads to inform coding gene prediction. Individual model boundaries remain inferred.",
        "https://doi.org/10.1002/evl3.110",
    ),
    "worm.bang20": (
        2,
        "The 2020 BANG builds for C. becei and C. panamensis use aligned transcript reads. They differ from the 2019 models, for which such reads were unavailable. This is study-level support.",
        "https://era.ed.ac.uk/server/api/core/bitstreams/c31e201a-158f-4879-aff1-ac68c679a0fa/content",
    ),
    "worm.bovis": (
        2,
        "In C. bovis, the project combined gene prediction with spliced protein alignments from related species. Only CDS and intron calls inherit this evidence.",
        "https://doi.org/10.1016/j.cub.2020.01.074",
    ),
    "worm.nigoni": (
        2,
        "Predictions in the C. nigoni reference incorporate assembled transcript evidence. The project reports 29,167 coding genes, matching the project archived by WormBase.",
        "https://pubmed.ncbi.nlm.nih.gov/29302007/",
    ),
    "worm.angaria": (
        2,
        "The Caltech PS1010 project used assembled RNA-seq transcripts to guide gene prediction in C. angaria.",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC2990000/",
    ),
    "worm.inopinata": (
        2,
        "The C. inopinata reference project combined transcriptome evidence from multiple stages with expert review. There is no per-transcript review tag here.",
        "https://www.nature.com/articles/s41467-018-05712-5",
    ),
    "worm.px506": (
        2,
        "The University of Oregon PX506 project used RNA-seq and full-length transcript evidence to annotate C. remanei. Its archived gene set does not identify every experimentally supported model.",
        "https://academic.oup.com/genetics/article/214/4/769/5930520",
    ),
    "worm.revision": (
        2,
        "WormBase reports targeted expert revision of this species' coding models using transcript and comparative evidence. This does not imply complete review of each model.",
        "https://jun2026-metazoa.ensembl.org/info/genome/annotation/manual_annotation/wormbase.html",
    ),
}


def coding_rule(name, prj):
    project_rules = {
        "PRJEB28243": "worm.bang20",
        "PRJEB28259": "worm.bang20",
        "PRJEB34497": "worm.bovis",
        "PRJNA384657": "worm.nigoni",
        "PRJNA51225": "worm.angaria",
        "PRJDB5687": "worm.inopinata",
        "PRJNA577507": "worm.px506",
    }
    if prj in project_rules:
        return project_rules[prj]
    return "worm.bang" if name in BANG else "worm.revision" if name in CURATED else "worm.archive"


def chrom_sizes(uri):
    # Read only the GFF3 metadata prefix, increasing it for fragmented assemblies.
    for n in (128000, 768000, 4194304):
        data = subprocess.check_output(
            ["curl", "-fsSL", "--retry", "5", "--retry-all-errors", "-r", f"0-{n}", uri]
        )
        text = zlib.decompressobj(31).decompress(data).decode(errors="replace")
        if not re.search(r"\n[^#\s][^\n]+\t", text):
            continue
        sizes = {seq: int(end) for seq, end in re.findall(r"##sequence-region\s+(\S+)\s+1\s+(\d+)", text)}
        if sizes:
            return sizes
    raise ValueError("Missing sequence-region header: " + uri)


def one(name, prj):
    base = BASE.split("c_elegans/")[0] + f"c_{name}/{prj}/"
    page = f"https://parasite.wormbase.org/Caenorhabditis_{name}_{prj.lower()}/Info/Index/"
    html = ROOT / "pages" / (prj + ".html")
    fetch(page, html)
    page_data = html.read_text()
    if f"Caenorhabditis {name}" not in page_data or prj not in page_data:
        raise ValueError("Species name or BioProject mismatch")
    taxid = int(re.search(r"taxonomy/(\d+)", page_data)[1])
    table = {
        re.sub("<[^>]+>", "", k): re.sub("<[^>]+>", "", v)
        for k, v in re.findall(r"<td.*?>(.*?)</td><td.*?>(.*?)</td>", page_data)
    }
    asm = table["Assembly"].split(",")[0].strip()
    match = re.search(r"GC[AF]_\d+\.\d+", table["Assembly"])
    acc = match[0] if match else f"WormBase:{prj}:{asm}"
    prefix = f"c_{name}.{prj}.WS298."
    gff = base + prefix + "annotations.gff3.gz"
    file = prefix + "canonical_geneset.gtf.gz"
    path = ROOT / "tmp" / file
    fetch(base + file, path)
    with gzip.open(path, "rt") as inp:
        gene_build = next(inp).split()[-1]
        refs = {row.split("\t", 1)[0] for row in inp if "\tgene\t" in row}
    sizes = chrom_sizes(gff)
    if refs - sizes.keys():
        # Some WS298 files interleave sizes among the chromosomes. The
        # ParaSite GFF is more compact and uses the same sequence IDs.
        gff = re.search(r'https://ftp.ebi.ac.uk/[^"]+annotations.gff3.gz', page_data)[0]
        raw = ROOT / "tmp" / (prj + ".gff3.gz")
        fetch(gff, raw)
        whole = {}
        with gzip.open(raw, "rt") as src:
            for row in src:
                if row.startswith("##sequence-region"):
                    _, seq, lo, hi = row.split()
                    if lo != "1":
                        raise ValueError(prj)
                    whole[seq] = int(hi)
        raw.unlink()
        if any(whole.get(k, v) != v for k, v in sizes.items()):
            raise ValueError("Mismatched WS298 and ParaSite reference lengths")
        sizes.update(whole)
    if refs - sizes.keys():
        raise ValueError(f"{prj}: unknown sequences {len(refs - sizes.keys())}")
    if sum(sizes.values()) != int(table["Genome Size"].replace(",", "")):
        print("Provider reference alias", prj, asm, sum(sizes.values()), table["Genome Size"])
        acc = f"WormBase:{prj}:{asm}"
    rule = coding_rule(name, prj)
    remap = {"open.origin": "worm.archive"}
    for f in ("cds", "intron", "5utr", "3utr"):
        if rule != "worm.bovis" or f in ("cds", "intron"):
            remap[(f, "open.origin")] = rule
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        lengths = Path(tmp) / "sizes.tsv"
        lengths.write_text("".join(f"{k}\t{v}\t0\t{int(k == 'MtDNA')}\n" for k, v in sizes.items()))
        counts = gff_counts(
            path,
            PROVIDER,
            family="gtf",
            sizes=lengths,
            remap=remap,
            extra_rules={k: v[0] for k, v in MORE.items()},
        )
    if not counts.get("cds"):
        raise ValueError(f"{prj}: missing coding annotations")
    key = ident({"url": base + file})
    release = {
        "id": key,
        "ncbi_taxid": taxid,
        "provider_id": PROVIDER,
        "assembly_id": acc,
        "url": base + file,
        "version": "WS298",
        "sha256": project.sha(path),
        "name": f"WormBase · {prj} · WS298",
        "producer": table.get("Data Source") or PROVIDER,
        "origin_id": key,
        "provenance": {
            "basis": "native GTF",
            "method": MORE[rule][1],
            "project_url": page,
            "sequence_sizes": gff,
            "genebuild": gene_build,
        },
    }
    path.unlink()
    return {
        "release": release,
        "scientific_name": "Caenorhabditis " + name,
        "assembly_name": asm,
        "counts": counts,
    }


def caeno():
    path = ROOT / "worms.gz"
    rows = []
    if path.exists():
        with gzip.open(path) as f:
            rows = [json.loads(line) for line in f]
    for line in CAENO.splitlines():
        species, prj = line.split()
        if any(prj in row["release"]["url"] for row in rows):
            continue
        row = one(species, prj)
        with gzip.open(path, "at") as out:
            print(project.compact(row), file=out)
        rows.append(row)
        print(species, prj)
    decisions = []
    for rule, (tier, reason, cite) in MORE.items():
        scope = sorted(
            {
                f
                for row in rows
                for f, ct in row["counts"].items()
                if rule in ct.get(str(tier), {}).get("why", {})
            }
        )
        decisions.append(
            {
                "id": rule,
                "version": 1,
                "status": "assessed",
                "tier_id": tier,
                "reason": reason,
                "scope": {PROVIDER: scope},
                "citation": cite,
            }
        )
    (ROOT / "worms-decisions.json").write_text(json.dumps(decisions))


if __name__ == "__main__":
    if not (ROOT / "wormbase.gz").exists():
        collect()
    caeno()
