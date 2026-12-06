"""Extract adopted protein signatures from Ensembl Genomes collection databases.

Grouped fungal/protist exports distribute the same large xref for many species.
Read their original release-63 Core tables once per collection instead. The
small derived join files are disposable after the matching GFF3s are counted.
"""

import collections
import csv
import functools
import gzip
import json
import re
from contextlib import ExitStack

import project

ROOT = project.ROOT / "data/support/cache/ensembl"
INDEX = ROOT / "core"
TABLES = ("protein_feature", "interpro", "meta", "coord_system", "seq_region", "translation", "transcript")


@functools.cache
def paths():
    index = {}
    for division in ("fungi", "protists"):
        with (ROOT / (division + ".txt")).open() as fp:
            for row in csv.DictReader(fp, delimiter="\t"):
                db = row["core_db"]
                if "collection" not in db:
                    continue
                link = f"https://ftp.ensemblgenomes.ebi.ac.uk/pub/release-63/{division}/mysql/{db}/"
                index[row["assembly_accession"]] = link
    return index


def download(link):
    from annotations.ensembl import fetch

    dest = INDEX / link.rstrip("/").split("/")[-1]
    if not (dest / "manifest.json").exists():
        for name in TABLES:
            fetch(link + name + ".txt.gz", dest / (name + ".gz"), timeout=15000)
    return dest


def build(link, base):
    output = base / "manifest.json"
    if output.exists():
        return
    wanted = {a for a, p in paths().items() if p == link}

    def rows(name):
        with gzip.open(base / (name + ".gz"), "rb") as h:
            for line in h:
                yield line.rstrip(b"\n").split(b"\t")

    acc = {r[1]: r[3].decode() for r in rows("meta") if r[2] == b"assembly.accession"}
    ids = {r[0]: acc[r[1]] for r in rows("coord_system") if acc.get(r[1]) in wanted}
    regions = {int(r[0]): (ids[r[2]], r[1]) for r in rows("seq_region") if r[2] in ids}
    # Ensembl Core interpro links a hit_name to the integrated InterPro entry.
    # SEG masks and other features without that link do not qualify.
    signatures = {r[1]: r[0] for r in rows("interpro") if r[0].startswith(b"IPR")}
    matches = {}
    for r in rows("protein_feature"):
        if r[6] in signatures and 0 < int(r[2]) <= int(r[3]):
            matches.setdefault(int(r[1]), signatures[r[6]])
    proteins = {}
    for r in rows("translation"):
        if int(r[0]) in matches and r[6] != b"\\N":
            proteins[int(r[0])] = (int(r[1]), r[6], matches[int(r[0])])
    del matches
    sizes = collections.Counter()
    with ExitStack() as stack:
        cols = {
            a: stack.enter_context(gzip.open(base / (a + ".gz"), "wb", compresslevel=3))
            for a in wanted & set(acc.values())
        }
        for r in rows("transcript"):
            region = regions.get(int(r[3]))
            if not region or r[12] == b"\\N" or r[13] == b"\\N":
                continue
            protein = proteins.get(int(r[12]))
            if protein and protein[0] == int(r[0]) and r[6] in (b"1", b"-1"):
                a, chrom = region
                strand = b"+" if r[6] == b"1" else b"-"
                record = [r[13], protein[1], chrom, r[4], r[5], strand, protein[2]]
                cols[a].write(b"\t".join(record) + b"\n")
                sizes[a] += 1
    # The directories themselves are versioned by schema and collection.
    info = {
        "url": link,
        "sha256": {k: project.sha(base / (k + ".gz")) for k in TABLES},
        "counts": {a: sizes[a] for a in cols},
    }
    temp = output.with_suffix(".part")
    temp.write_text(json.dumps(info))
    temp.replace(output)
    for key in TABLES:
        (base / (key + ".gz")).unlink()


def links(accession, raw):
    link = paths()[accession]
    base = INDEX / link.rstrip("/").split("/")[-1]
    manifest = json.loads((base / "manifest.json").read_text())
    typed = {}
    with gzip.open(base / (accession + ".gz"), "rt") as src:
        for line in src:
            tx, pep, seq, lo, hi, sign, ipr = line.rstrip().split("\t")
            typed[(tx, pep, seq, lo, hi, sign)] = ipr
    coords = collections.defaultdict(set)
    peptides = collections.defaultdict(set)
    with gzip.open(raw, "rt", errors="surrogateescape") as h:
        for line in h:
            if "\tID=transcript:" in line:
                chrom, _, _, lo, hi, _, sign, _, tags = line.rstrip().split("\t")
                tx = tags.split(";")[0].removeprefix("ID=transcript:")
                coords[tx].add((chrom, lo, hi, sign))
            elif "\tCDS\t" in line:
                parent = re.search(r"Parent=transcript:([^;\s]+)", line)
                protein = re.search(r"protein_id=([^;\s]+)", line)
                if parent:
                    peptides[parent[1]].add(protein[1] if protein else "")
    hits = {
        tx: ipr
        for (tx, pep, *coord), ipr in typed.items()
        if coords[tx] == {tuple(coord)} and peptides[tx] == {pep}
    }
    return hits, {
        "url": link,
        "translations": len(hits),
        "protein_features_sha256": manifest["sha256"]["protein_feature"],
        "interpro_sha256": manifest["sha256"]["interpro"],
    }


def discard_join_files():
    """After a complete import, keep table hashes and drop derived coordinates."""
    for manifest in INDEX.glob("*/manifest.json"):
        accessions = json.loads(manifest.read_text())["counts"]
        group = manifest.parent
        if any(not re.fullmatch(r"GC[AF]_\d+\.\d+", a) for a in accessions):
            raise ValueError(f"Unknown assembly name in {manifest}")
        manifest.replace(INDEX / (group.name + ".json"))
        for a in accessions:
            (group / (a + ".gz")).unlink(missing_ok=True)
        if not any(group.iterdir()):
            group.rmdir()


if __name__ == "__main__":
    rows = json.loads((ROOT / "queue.json").read_text())
    for key in sorted({paths()[s["acc"]] for s in rows if s["acc"] in paths()}):
        build(key, download(key))
