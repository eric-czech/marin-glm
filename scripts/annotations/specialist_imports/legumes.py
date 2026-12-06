"""Per-model MAKER support for LegumeInfo's six PRJEB44023 Glycine releases.

LegumeInfo's cleaned main GFF reinstates parent links and removes short
models. The original GFF in the same release retains the annotation edit
distance (_AED). No comparison is made with a different provider.
See https://data.legumeinfo.org/Glycine/ and https://doi.org/10.1038/s41477-022-01102-4.
"""

from collections import defaultdict
import gzip
import re

from .warehouse import attributes


def _models(gff, clean):
    """Index structures by unprefixed transcript ID and chromosome number."""
    transcripts = {}
    parts = defaultdict(list)
    with gzip.open(gff, "rt") as f:
        for line in f:
            if line.startswith("##FASTA"):
                break
            if line.startswith("#"):
                continue
            fields = line.rstrip().split("\t")
            if len(fields) != 9 or fields[2] not in {"exon", "CDS", "mRNA"}:
                continue
            seq, method, kind, lo, hi, _, strand, phase, attrs = fields
            tags = attributes(attrs)
            chrom = re.fullmatch(r"gly\w+\.G\d+\.gnm1\.Chr(\d+)" if clean else r"Chr(\d+)", seq)
            if not chrom:
                raise ValueError(f"Unexpected Glycine chromosome name {seq}")
            key = (int(chrom[1]), strand)
            interval = (int(lo), int(hi))
            if kind == "mRNA":
                if tags["ID"] in transcripts:
                    raise ValueError("Ambiguous LegumeInfo transcript")
                name = tags["Name"] if clean else tags["ID"]
                score = float(tags.get("_AED", 1)) if method.lower() == "maker" else 1
                transcripts[tags["ID"]] = (name, score, key, interval)
                continue
            parts[tags["Parent"]].append((key, kind, interval, phase))

    for t, (name, score, key, interval) in transcripts.items():
        chain = parts.get(t, ())
        if chain and all(section[0] == key for section in chain):
            yield name, score, t, (key, interval, tuple(sorted(chain)))


def supported_models(main, original):
    """Recover scores only for identical structures in the submitted and main GFF."""
    supported = {
        name: structure for name, score, _, structure in _models(original, clean=False) if 0 <= score < 0.5
    }
    return {
        transcript
        for name, _, transcript, structure in _models(main, clean=True)
        if structure == supported.get(name)
    }
