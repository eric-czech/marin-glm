"""Specialized evidence checks for Genome Warehouse submissions.

The caller supplies the producer's release and the evidence rule recorded in
the project database. GWH uses sequence accessions in column 1 of the GFF.
P10K's own assembly metadata and FASTA index use the original scaffold names.
See https://ngdc.cncb.ac.cn/gwh/ and https://ngdc.cncb.ac.cn/p10k/.
"""

from collections import Counter, defaultdict
import gzip
import re


def p10k_sizes(gff, fai, record, accession, megabases):
    """Check the actual genomic product and return lengths keyed by GWH ID."""
    if not record["assemblyMethod"].startswith("De novo genome"):
        raise ValueError("P10K transcriptome coordinates cannot label a genome")
    if record["assemblyId"] != accession:
        raise ValueError("P10K and GWH assembly accessions differ")
    with gzip.open(fai, "rt") as f:
        lengths = {a.replace("|", ":"): int(b) for a, b, *_ in map(str.split, f)}
    if len(lengths) != record["scaffoldNumber"]:
        raise ValueError("P10K scaffold count mismatch")
    total = sum(lengths.values())
    # P10K reports six decimals of Mb, GWH four.
    if abs(total - record["totalSize"] * 1e6) > 1 or abs(total - megabases * 1e6) > 100:
        raise ValueError("P10K and GWH assembly lengths differ")
    labels, genes = {}, set()
    with gzip.open(gff, "rt") as f:
        for line in f:
            if line.startswith("##FASTA"):
                break
            if line.startswith("#"):
                m = re.match(r"#OriSeqID=(\S+)\s+Accession=(\S+)", line)
                if m:
                    name = m[1].replace("|", ":")
                    if labels.setdefault(m[2], name) != name:
                        raise ValueError("Ambiguous GWH scaffold alias")
                continue
            fields = line.rstrip().split("\t")
            if len(fields) < 9:
                continue
            seq, _, kind, lo, hi = fields[:5]
            if not 0 < int(lo) <= int(hi) <= lengths[labels[seq]]:
                raise ValueError("Coordinate outside the P10K scaffold")
            if kind in ("gene", "pseudogene"):
                genes.add(attributes(fields[8])["ID"])
    if len(set(labels.values())) != len(labels) or len(genes) != record["geneNumber"]:
        raise ValueError("P10K scaffold aliases or gene counts do not match")
    return {key: lengths[name] for key, name in labels.items()}


def attributes(text):
    return dict(field.split("=", 1) for field in text.split(";") if "=" in field)


def model_support(gff, rule):
    """Build per-transcript overrides for two producer-specific T3 decisions.

    Overrides apply to an otherwise undocumented gene model. They cannot
    override an exclusion due to coding phase, partial sequence or mapping.
    """
    if rule not in ("gwh.everdb", "gwh.introns"):
        return {}
    selected, support, exons = set(), {}, defaultdict(set)
    ids = set()
    with gzip.open(gff, "rt") as f:
        for line in f:
            if line.startswith("##FASTA"):
                break
            if "\tmRNA\t" not in line and "\texon\t" not in line:
                continue
            seq, method, kind, lo, hi, _, strand, _, attrs = line.rstrip().split("\t")
            tags = attributes(attrs)
            if kind == "mRNA":
                if tags["ID"] in ids:
                    raise ValueError("Ambiguous transcript ID")
                ids.add(tags["ID"])
            if rule == "gwh.everdb" and kind == "mRNA" and method == "EverDB":
                if float(tags.get("identity", 0)) == float(tags.get("coverage", 0)) == 100:
                    selected.add(tags["ID"])
            if rule == "gwh.introns" and kind == "mRNA":
                part, total = map(int, tags.get("IntronSupport", "0/0").split("/"))
                if part == total and total > 0 and tags.get("Integrity") == "complete":
                    support[seq, strand, tags["ID"]] = total
            if rule == "gwh.introns" and kind == "exon" and "Parent" in tags:
                for parent in tags["Parent"].split(","):
                    exons[seq, strand, parent].add((int(lo), int(hi)))
    for key, n in support.items():
        chain = sorted(exons[key])
        if n == len(chain) - 1 and all(b[0] - a[1] > 6 for a, b in zip(chain, chain[1:])):
            selected.add(key[-1])
    return {(identifier, "*", "open.origin"): rule for identifier in selected}



def cycas_support(gff, supplied, domains):
    """Recover the submitter's EVM IDs for GWHJIYH00000000.1.

    https://doi.org/10.6084/m9.figshare.32257992.v1 contains the same
    author's annotation before GWH changed its identifiers. Check the
    distribution of coding structures across the release. Use a Pfam hit
    only for an exact unique placement in both files, and only for CDS.
    """

    def structures(path, original):
        aliases, transcripts, segments = {}, {}, defaultdict(list)
        with gzip.open(path, "rt") as f:
            for line in f:
                if line.startswith("##FASTA"):
                    break
                if line.startswith("#"):
                    entry = re.match(r"#OriSeqID=(\S+)\s+Accession=(\S+)", line)
                    if entry:
                        aliases[entry[2]] = entry[1]
                    continue
                fields = line.rstrip().split("\t")
                if len(fields) != 9 or fields[2] not in ("mRNA", "CDS"):
                    continue
                seq, method, kind, lo, hi, _, strand, phase, attrs = fields
                tags = attributes(attrs)
                if original and method != "EVM":
                    raise ValueError("Unexpected original method")
                interval = (seq if original else aliases[seq], strand, int(lo), int(hi), phase)
                if kind == "mRNA":
                    if tags["ID"] in transcripts:
                        raise ValueError("Duplicate Cycas transcript ID")
                    transcripts[tags["ID"]] = interval
                else:
                    segments[tags["Parent"]].append(interval)
        if transcripts.keys() != segments.keys():
            raise ValueError("Transcript and CDS IDs differ")
        out = {(span, tuple(sorted(segments[t]))): t for t, span in transcripts.items()}
        if len(out) != len(transcripts):
            raise ValueError("Ambiguous Cycas transcript structures")
        return out

    raw = structures(gff, original=False)
    original = structures(supplied, original=True)

    def shapes(items):
        # Compare lengths, coding phases and offsets within each transcript.
        # This check permits chromosome reversals but does not lift evidence.
        shape_counts = Counter()
        for span, chain in items:
            _, strand, lo, hi, _ = span
            if strand == "+":
                parts = [(a - lo, b - lo, phase) for _, _, a, b, phase in chain]
            else:
                parts = [(hi - b, hi - a, phase) for _, _, a, b, phase in reversed(chain)]
            shape_counts[hi - lo, tuple(parts)] += 1
        return shape_counts

    if not raw or shapes(raw) != shapes(original):
        raise ValueError("Cycas coding structures differ from the submitter's data")
    supported = set()
    with gzip.open(domains, "rt") as f:
        for line in f:
            transcript, signature, database, _, _, score, *_ = line.split("\t")
            if database == "Pfam" and re.fullmatch(r"PF[0-9]+", signature) and 0 <= float(score) <= 1e-5:
                supported.add(transcript)
    return {
        (t, "cds", "open.origin"): "model.homology"
        for key, t in raw.items()
        if original.get(key) in supported
    }
