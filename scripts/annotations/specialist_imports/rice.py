"""Chromosome-level wild Oryza models distributed by the Gramene/KAUST project."""

import gzip
import hashlib
import json
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from annotations.bulk import gff_counts
from annotations.specialist_imports.native import CACHE, DIR, Taxonomy, digest, fetch

BASE = "https://ftp.gramene.org/oryza/tetraploids/gff3/"
REF = "https://doi.org/10.1038/s41588-025-02183-5"
PROVIDER = "GrameneOryza"
# Species and BioProjects as given in Data Availability and Supplementary Data 1.
PROJECTS = {
    "alta": "PRJNA1039467",
    "australiensis": "PRJNA591699",
    "coarctata": "PRJNA439330",
    "grandiglumis": "PRJNA737282",
    "latifolia": "PRJNA737486",
    "longiglumis": "PRJNA1016142",
    "malampuzhaensis": "PRJNA757598",
    "meyeriana": "PRJNA1039468",
    "minuta": "PRJNA757599",
    "ridleyi": "PRJNA687623",
    "schlechteri": "PRJNA1115974",
}


def chromosomes():
    p = DIR / "ory-projects.json"
    if not p.exists():
        targets = set(PROJECTS.values())
        links = {}
        for row in gzip.open(CACHE.parent / "ncbi/genbank.gz", "rt"):
            if row.startswith("#"):
                continue
            key = row.split("\t", 2)[1]
            if key in targets:
                assert key not in links
                links[key] = row.strip().split("\t")
        p.write_text(json.dumps(links))
    return json.loads(p.read_text())


def gather():
    text = fetch(BASE, DIR / "ory-tetraploid.htm").read_text()
    names = re.findall('href="(oryza_[a-z]+)/"', text)
    assert len(names) == 20
    studies = chromosomes()

    def collect(sp):
        row = studies[PROJECTS[sp]]
        path = row[19].rstrip("/")
        url = path + "/" + path.rsplit("/", 1)[1] + "_assembly_report.txt"
        report = fetch(url, DIR / (row[0] + ".report"))
        ca = [
            line.split("\t")
            for line in report.read_text().splitlines()
            if not line.startswith("#")
        ]
        input_ = {}
        for name in names:
            if not name.startswith("oryza_" + sp):
                continue
            sub = BASE + name + "/"
            (filename,) = re.findall(
                'href="([^"/]+.gff3.gz)"', fetch(sub, DIR / (name + ".htm")).read_text()
            )
            input_[sub + filename] = fetch(sub + filename, DIR / filename)
        assert input_
        return sp, (row, ca, input_, url)

    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(pool.map(collect, PROJECTS))


RULE = "gramene.wild_rice"


def summarize(sp, row, ca, files, report, tax):
    """The export writes Ensembl exon phase, the bases *in* an unfinished
    codon. GFF requires the distance to the next codon. Recheck each model.
    """
    t = tax.species(int(row[5]))
    asm = row[0]
    inputs = {}
    # Native assembly FAI lengths are authoritative, including O. latifolia.
    n_changed = 0
    valid = {}
    with tempfile.TemporaryDirectory(dir=DIR) as work:
        combined = Path(work) / "genes.gff"
        with combined.open("w") as out:
            for url, p in sorted(files.items()):
                fasta = url.replace("/gff3/", "/fasta/").rsplit("/", 1)[0] + "/dna/"
                fasta += p.name.removesuffix(".gff3.gz") + ".dna.toplevel.fa.gz.fai"
                ind = fetch(fasta, DIR / (p.name + ".fai"))
                inputs[fasta] = digest(ind)
                inputs[url] = digest(p)
                size = {
                    v.split()[0]: int(v.split()[1])
                    for v in ind.read_text().splitlines()
                }
                header = False
                for line in gzip.open(p, "rt"):
                    if line.startswith("# genebuild 2025-04-KAUST"):
                        header = True
                    if line.startswith("#"):
                        continue
                    f = line.rstrip().split("\t")
                    if f[2] == "chromosome":
                        assert f[0] not in valid and int(f[4]) == size[f[0]], f[0]
                        valid[f[0]] = int(f[4])
                    if f[2] == "CDS" and f[7] in ("1", "2"):
                        f[7] = str(3 - int(f[7]))
                        n_changed += 1
                    print("\t".join(f), file=out)
                assert header, p.name
        remap = {(f, "open.origin"): RULE for f in ("cds", "intron", "5utr", "3utr")}
        counts = gff_counts(combined, PROVIDER, remap=remap, extra_rules={RULE: 2})

    def chr_key(name):
        m = re.fullmatch(
            r"(?:chr)?([a-z]*)([0-9]+)_?([a-z]*)", name.lower().removesuffix(":")
        )
        return (int(m[2]), (m[1] + m[3])[:1]) if m else None

    sizes = {chr_key(c[2]): int(c[8]) for c in ca if c[1] == "assembled-molecule"}
    if sp == "australiensis":
        method = "The KAUST build used leaf RNA alignments in MAKER-P and retained genes with annotation edit distance below 1."
    else:
        method = "The KAUST build used AUGUSTUS with aligned RNA and Iso-Seq evidence and parameters trained on O. sativa."
    method += " Converted Ensembl exon phase to GFF3 phase before checking coding frames. Chromosome lengths match Gramene's reference indexes."
    diffs = [c for c, v in valid.items() if sizes.get(chr_key(c)) != v]
    assert set(diffs) == ({"3_CC", "3_DD"} if sp == "latifolia" else set())
    if diffs:
        method += f" Chromosomes {', '.join(sorted(diffs))} differ from {asm}. Use the KAUST reference distributed by Gramene."
        asm = f"Gramene Oryza {sp} 2025-04"
    else:
        method += f" Chromosome lengths also match the producer's GenBank assembly in {PROJECTS[sp]}."
    print(
        sp,
        t,
        diffs,
        n_changed,
        [(f, {k: v["n"] for k, v in tiers.items()}) for f, tiers in counts.items()],
        flush=True,
    )
    version = "2025-04-KAUST"
    rel = dict(
        id=hashlib.sha256(f"{PROVIDER}/{sp}/{version}".encode()).hexdigest()[:20],
        ncbi_taxid=t,
        assembly_id=asm,
        provider_id=PROVIDER,
        name=PROVIDER + " · " + version,
        version=version,
        producer="KAUST",
        url=BASE,
        sha256=hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
        origin_id=None,
        provenance=dict(
            basis="placements",
            method=method,
            project_url=REF,
            inputs=inputs,
            reference_sizes=report if not diffs else BASE.replace("/gff3/", "/fasta/"),
        ),
    )
    return dict(
        release=rel, counts=counts, scientific_name=tax.name(t), assembly_name=asm
    )


def collect():
    provider = dict(
        id=PROVIDER,
        name=PROVIDER,
        notes="Wild rice gene models originally distributed by the authors through GrameneOryza. Counts combine complementary chromosome sets on the same plant reference.",
        reference=BASE,
    )
    decision = dict(
        id=RULE,
        tier_id=2,
        version=1,
        status="assessed",
        scope={PROVIDER: ["cds", "intron", "5utr", "3utr"]},
        citation=REF,
        reason="Producer-linked wild rice gene models with external transcript evidence. An individual model need not be fully supported by those alignments.",
    )
    tax = Taxonomy(CACHE.parent / "ncbi/taxa.sqlite")
    (CACHE / "rice-providers.json").write_text(json.dumps([provider]))
    (CACHE / "rice-decisions.json").write_text(json.dumps([decision]))
    staged = CACHE / "rice.partial.gz"
    with gzip.open(staged, "wt") as g:
        for sp, inputs in gather().items():
            item = summarize(sp, *inputs, tax)
            assert int(item["counts"]["cds"]["2"]["n"]) > 10_000
            print(json.dumps(item), file=g)
    staged.replace(CACHE / "rice.jsonl.gz")


if __name__ == "__main__":
    collect()
