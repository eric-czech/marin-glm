"""Recover named short RNAs in MGnify's generic Ensembl ncRNA export."""

import collections
import gzip
import re

from annotations.bulk import gff_counts

# These are whole RNA names in the GFF, not matches to external annotations.
NAMES = {
    b"tRNA": b"tRNA",
    b"Selenocysteine transfer RNA": b"tRNA",
    b"5S ribosomal RNA": b"rRNA",
    b"Bacterial small subunit ribosomal RNA": b"rRNA",
    b"Bacterial large subunit ribosomal RNA": b"rRNA",
    b"Archaeal small subunit ribosomal RNA": b"rRNA",
    b"Archaeal large subunit ribosomal RNA": b"rRNA",
}
RULE = "ens.bacrna"
BASIS = "MGnify parent gene description and matching ncRNA transcript"
DECISION = (
    2,
    "The MGnify ncRNA gene in this Ensembl bacterial or archaeal build names a whole tRNA or rRNA and matches one transcript by parent ID, sequence, span, source and strand. MGnify documents structural RNA profile searches. These records support an inferred RNA type only. The export supplies no per-locus match score or evidence of activity.",
    "https://github.com/EBI-Metagenomics/genomes-catalogue-pipeline/blob/90da54fd45e66462e0d2dcdaff311a8681e1b755/containers/python3_scripts/ncrna2gff.py#L56-L69",
)


def refine(raw):
    """Require unique parent, transcript, identical span, source and strand."""
    with gzip.open(raw) as f:
        lines = f.readlines()
    ids = collections.Counter()
    children = collections.Counter()
    genes, txs = {}, {}
    extra = collections.Counter()
    for i, line in enumerate(lines):
        if b"\tID=" not in line:
            continue
        parts = line.rstrip().split(b"\t")
        if len(parts) != 9:
            continue
        name = parts[8].split(b";", 1)[0][3:]
        ids[name] += 1
        if parts[2] not in (b"ncRNA_gene", b"ncRNA"):
            continue
        attr = dict(v.split(b"=", 1) for v in parts[8].split(b";") if b"=" in v)
        location = (parts[0], parts[1], parts[3], parts[4], parts[6])
        if parts[2] == b"ncRNA_gene":
            description = attr.get(b"description", b"")
            if description in NAMES:
                genes[name] = (location, NAMES[description])
            elif re.search(rb"trna|rrna|ribosomal rna|transfer rna", description, re.IGNORECASE):
                extra[description.decode()] += 1
        elif parts[6] in (b"+", b"-") and attr.get(b"Parent"):
            parent = attr[b"Parent"]
            children[parent] += 1
            txs[name] = (i, parts, location, parent)
    updates = {}
    for name, (i, parts, location, parent) in txs.items():
        if parent not in genes or genes[parent][0] != location:
            continue
        if ids[parent] != 1 or ids[name] != 1 or children[parent] != 1:
            continue
        if location[1] not in (b"MGnify", b"Rfam"):
            continue
        target = genes[parent][1]
        parts[2] = target
        lines[i] = b"\t".join(parts) + b"\n"
        updates[name.decode()] = target.decode().lower()
    if not updates:
        return {}, extra
    # Keep the original gene, exon and pseudo attributes for the normal
    # mapping, frame, pseudogene and reference-length checks.
    temp = raw.with_suffix(".typed")
    try:
        temp.write_bytes(b"".join(lines))
        aliases = {
            (tx, f, basis): RULE for tx, f in updates.items() for basis in ("open.origin", "ref.placement")
        }
        counts = gff_counts(
            temp,
            "Ensembl",
            family="ensembl",
            model_remap=aliases,
            extra_rules={RULE: DECISION[0], "ens.prokka": 3},
            remap={"open.origin": "ens.prokka"},
        )
        result = {f: c for f, c in counts.items() if f in {"trna", "rrna"}}
        if not result:
            raise ValueError("No coordinates for named RNA")
        return result, extra
    finally:
        temp.unlink(missing_ok=True)
