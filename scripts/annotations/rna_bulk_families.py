"""Check Rfam family hits against release-native taxonomy and sequence tables.

'download' caches the five official metadata exports. 'build' writes counts.
'legacy PATH' reassesses the previous native reference set.
Ignore lncRNA family matches: these often cover motifs or individual exons and
lack the transcript structure available from genomic annotation providers.
"""

import collections
import functools
import gzip
import json
import re
import sys
from pathlib import Path

import project
from annotations.rna_bulk import RF, WORK, count, model, release, sha, species_of

EXPORTS = (
    ("family", "f.gz"),
    ("genseq", "segments.gz"),
    ("genome", "g.gz"),
    ("rfamseq", "seqlengths.gz"),
)


def download():
    from annotations.rna_bulk import get

    get(RF + "Rfam.full_region.gz", WORK / "Rfam.full_region.gz")
    for table, dest in EXPORTS:
        get(RF + "database_files/" + table + ".txt.gz", WORK / dest)


DOC = RF + "README"
TYPES = ["rrna", "snrna", "snorna", "trna"]
RULES = {
    "rfam.full": (
        2,
        "A nontruncated Rfam hit reaches the family-specific gathering threshold. Its versioned DNA accession and bounds match the Rfam assembly and species. Covariance-model support does not establish activity of this copy.",
    ),
    "rfam.copy": (
        3,
        "A nontruncated hit meets Rfam’s family threshold. Rfam warns that repeats and pseudogenes can also match, citing U6 snRNA. The project assigns eukaryotic tRNA and snRNA profile hits Tier 3 without a copy-specific filter. The family match remains supported.",
    ),
    "rfam.host": (
        4,
        "The project excludes nuclear snRNA or snoRNA profile hits on bacterial references and host snRNA, snoRNA or rRNA hits on viral references. Family similarity alone gives insufficient evidence of a functional copy in this context. Virus-specific families remain eligible.",
    ),
    "rfam.truncated": (
        4,
        "Rfam flags truncation at one or both ends of the covariance model, or the match falls below the family gathering threshold.",
    ),
    "rfam.reference": (
        4,
        "Nonprimary or organelle locus, inconsistent species reference, or invalid coordinate on the versioned sequence.",
    ),
}


@functools.cache
def domain(tax):
    from annotations.rna_bulk import taxonomy

    lineage = taxonomy().lineage(tax)
    return next((d for d in (2, 2157, 2759, 10239) if d in lineage), None)


def grade(tax, kind, family):
    """Classify intact profile hits on the appropriate genomic reference."""
    group = domain(tax)
    if group == 2759 and kind in {"trna", "snrna"}:
        return "rfam.copy"
    if group == 2 and kind in {"snrna", "snorna"}:
        return "rfam.host"
    if (
        group == 10239
        and kind in {"snrna", "snorna", "rrna"}
        and family not in {"RF01802", "RF01516"}  # viral families in release 15.1
    ):
        return "rfam.host"
    return "rfam.full"


def families():
    selected = {}
    for line in gzip.open(WORK / "f.gz", "rt", encoding="latin1"):
        r = line.split("\t")
        path = r[18].lower().replace(" ", "").strip(";").split(";")
        kind = next((k for k in ("snorna", "snrna", "rrna", "trna") if k in path), None)
        if "gene" not in path or not kind:
            continue
        selected[r[0]] = (
            kind,
            float(r[6]),
            bool(re.search("mitochondri|mt-5S", r[3], re.I)),
        )
    return selected


def hits():
    selected = families()
    for line in gzip.open(WORK / "Rfam.full_region.gz", "rt"):
        r = line.rstrip("\n").split("\t")
        family, seq = r[:2]
        if family not in selected:
            continue
        kind, threshold, mito = selected[family]
        a, b = int(r[2]), int(r[3])
        q = (
            "rfam.reference"
            if mito
            else "rfam.truncated"
            if r[8] != "0" or float(r[4]) < threshold
            else "rfam.full"
        )
        yield family, kind, seq, min(a, b) - 1, max(a, b), "+" if a <= b else "-", q


def legacy(root):
    import sqlite3

    import pyarrow as pa
    import pyarrow.parquet as pq
    from annotations.tier_counts import summarize

    lookup = families()
    flagged = {(fam, seq, x, y): q for fam, _, seq, x, y, _, q in hits() if q != "rfam.full"}
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.deserialize(gzip.decompress((Path(root) / "data/project.sqlite.gz").read_bytes()))
    tiers = dict(db.execute("select id,tier_id from annotation_decisions"))
    tiers.update({k: v[0] for k, v in RULES.items()})
    sha256 = sha(WORK / "Rfam.full_region.gz")
    changed = collections.Counter()
    sources = db.execute("select * from releases where provider_id='Rfam' order by id")
    partial = WORK / "legacy.tmp"
    with gzip.open(partial, "wt") as out:
        for source in sources:
            rel = dict(source)
            id = rel["id"]
            assert rel["sha256"] == sha256
            key = db.execute("select path from detail_assets where release_id=? and (path LIKE 'data/support/local/evidence/%' OR path LIKE 'data/support/local/annotations/%')", [id]).fetchone()[0]
            table = pq.read_table(Path(root) / key)
            altered = False
            decisions = []
            data = [table[k].to_pylist() for k in ("record_id", "support", "start", "end", "decision")]
            for family, support, x, y, q in zip(*data):
                seq = support.split("|")[0]
                assert len(x) == len(y) == len(q) == 1
                decision = flagged.get((family, seq, x[0], y[0]))
                if not decision and tiers[q[0]] == 2:
                    checked = grade(rel["ncbi_taxid"], lookup[family][0], family)
                    if checked != "rfam.full":
                        decision = checked
                if decision:
                    q = [decision]
                    changed[decision] += 1
                    altered = True
                decisions.append(q)
            if not altered:
                continue
            changed["releases"] += 1
            table = table.set_column(
                table.schema.get_field_index("decision"),
                "decision",
                pa.array(decisions),
            )
            rel["provenance"] = json.loads(rel["provenance"])
            rel["url"] = RF + "Rfam.full_region.gz"
            rel["provenance"]["truncation_field"] = 9
            tax = rel["ncbi_taxid"]
            asm = db.execute(
                "select name from assemblies where id=? and ncbi_taxid=?",
                (rel["assembly_id"], tax),
            ).fetchone()[0]
            species = db.execute(
                "select scientific_name from species where ncbi_taxid=?", [tax]
            ).fetchone()[0]
            report = dict(
                replace=id,
                release=rel,
                counts=summarize(table, tiers),
                scientific_name=species,
                assembly_name=asm,
            )
            print(project.compact(report), file=out)
    partial.replace(WORK / "legacy.jsonl.gz")
    print(changed)


def genomes():
    result = {}
    for line in gzip.open(WORK / "g.gz", "rt", encoding="latin1"):
        row = line.rstrip().split("\t")
        gid, accession, version = row[:3]
        tax = species_of(int(row[12]))
        if not tax:
            continue
        name = row[5] if row[5] and row[5] != "NULL" else accession
        if accession and accession != "NULL" and "." not in accession and version.isdigit():
            accession += "." + version
        if not accession or accession == "NULL":
            accession = name if name and name != "NULL" else "Rfam:" + gid
            name = accession
        result[gid] = (tax, accession, name, row[13])
    return result


def valid_accession(seq):
    return bool(re.fullmatch(r"[A-Z][A-Z0-9_]*\d+\.\d+", seq))


def assign_species(data, reference):
    """Keep a historical provider assertion, then use the current TaxID of
    the *same versioned assembly*. Coordinates and grades do not change.
    """
    from annotations.rna_bulk import taxonomy

    rel = data["release"]
    ref = reference.get(rel["assembly_id"])
    t = species_of(ref[0]) if ref else None
    if not t or t == rel["ncbi_taxid"]:
        return data
    rel["provenance"].update(
        original_taxid=rel["ncbi_taxid"],
        original_name=data["scientific_name"],
        taxon_reference="https://www.ncbi.nlm.nih.gov/datasets/genome/" + rel["assembly_id"] + "/",
    )
    rel["ncbi_taxid"] = t
    data["scientific_name"] = taxonomy().name(t)
    return data


def build():
    import struct

    refs = genomes()
    # Keep only accessions with an applicable family, not the 100M+ sequence
    # rows in the complete mapping. Coordinates are packed in memory.
    packed = struct.Struct("<Hqqb")
    codes = list(RULES)
    records = collections.defaultdict(bytearray)
    lookup = families()
    for family, _, seq, x, y, strand, decision in hits():
        if valid_accession(seq):
            pos = 1 + codes.index(decision)
            records[seq].extend(packed.pack(int(family[2:]), x, y, pos if strand == "+" else -pos))
    print("Sequences with typed, versioned hits", len(records), flush=True)
    groups = collections.defaultdict(set)
    organellar = re.compile(
        r"mitochondri|chloroplast|plastid|apicoplast|alternative locus|alternate locus|(^|[ _-])(ALT|PATCH)([ _-]|$)",
        re.I,
    )
    from annotations.rna_bulk import nonnuclear_roles

    roles = nonnuclear_roles()
    bad = set(roles)
    for line in gzip.open(WORK / "segments.gz", "rt", encoding="latin1"):
        gid, seq, _, kind, _ = line.rstrip("\n").split("\t")
        if gid in refs and seq in records:
            groups[gid].add(seq)
            if organellar.search(kind):
                bad.add(seq)
    print("Genomes with matched sequence accession", len(groups), flush=True)
    meta = {}
    for line in gzip.open(WORK / "seqlengths.gz", "rt", encoding="latin1"):
        seq = line.split("\t", 1)[0]
        if seq not in records:
            continue
        r = line.split("\t")
        t = species_of(int(r[3]))
        meta[seq] = (t, int(r[5]))
        # Require native genomic sequence, never mature RNA or transcript contigs.
        if not t or r[4] not in ("genomic DNA", "DNA", "ss-DNA") or organellar.search(r[6]):
            bad.add(seq)
    print("Sequences with length and molecule metadata", len(meta), flush=True)
    fhash = sha(WORK / "Rfam.full_region.gz")
    mapping = {RF + "database_files/" + a + ".txt.gz": sha(WORK / b) for a, b in EXPORTS}
    db = project.connect()
    originals = {
        (t, acc)
        for t, acc in db.execute("select ncbi_taxid,assembly_id from releases where provider_id='Rfam'")
    }
    selected = collections.defaultdict(lambda: dict(gids=[], seqs=set()))
    for gid, seqs in groups.items():
        t, acc, name, species = refs[gid]
        item = selected[t, acc]
        item["gids"].append(gid)
        item["seqs"].update(seqs)
        item.update(name=name, species=species)
    from annotations.rna_bulk import mappings

    refs = mappings({acc for _, acc in selected})
    totals = collections.Counter()
    partial = WORK / "rfam.tmp"
    with gzip.open(partial, "wt") as out:
        for (tax, acc), item in sorted(selected.items()):
            if (tax, acc) in originals:
                totals["existing"] += 1
                continue
            rows = []
            for seq in sorted(item["seqs"]):
                t, length = meta.get(seq, (None, 0))
                for f, lo, hi, code in packed.iter_unpack(records[seq]):
                    family = f"RF{f:05d}"
                    kind = lookup[family][0]
                    decision = codes[abs(code) - 1]
                    if seq in bad or t != tax or not 0 <= lo < hi <= length:
                        decision = "rfam.reference"
                    elif decision == "rfam.full":
                        decision = grade(t, kind, family)
                    totals[decision] += 1
                    rows.append(
                        model(
                            family,
                            seq,
                            "+" if code > 0 else "-",
                            [(lo, hi, kind, decision)],
                            length,
                        )
                    )
            counts = count(rows, {k: v[0] for k, v in RULES.items()})
            rel = release(
                tax,
                "Rfam",
                acc,
                RF + "Rfam.full_region.gz",
                "15.1",
                fhash,
                {"inputs": mapping, "genomes": sorted(item["gids"])},
            )
            suppressed = roles.keys() & item["seqs"]
            if suppressed:
                rel["provenance"]["non_nuclear"] = {seq: roles[seq] for seq in sorted(suppressed)}
            data = dict(
                release=rel,
                counts=counts,
                assembly_name=item["name"],
                scientific_name=item["species"],
            )
            assign_species(data, refs)
            if (rel["ncbi_taxid"], acc) in originals:
                totals["existing"] += 1
                continue
            print(project.compact(data), file=out)
            totals["new"] += 1
    partial.replace(WORK / "rfam.jsonl.gz")
    print(totals)


def rules():
    return [
        dict(
            id=k,
            version=1,
            tier_id=t,
            status="assessed",
            scope={
                "Rfam": {"rfam.copy": ["trna", "snrna"], "rfam.host": ["snrna", "snorna", "rrna"]}.get(
                    k, TYPES
                )
            },
            reason=desc,
            citation="https://docs.rfam.org/en/latest/genome-annotation.html"
            if k in {"rfam.copy", "rfam.host"}
            else DOC,
        )
        for k, (t, desc) in RULES.items()
    ]


if __name__ == "__main__":
    if sys.argv[1] == "legacy":
        legacy(sys.argv[2])
    elif sys.argv[1] == "download":
        download()
    elif sys.argv[1] == "build":
        build()
    else:
        raise ValueError(sys.argv[1])
