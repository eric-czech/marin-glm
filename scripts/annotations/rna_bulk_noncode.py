"""NONCODE transcript BEDs with native plant and UCSC reference sizes.

Call with PYTHONPATH=scripts. The v7 download index supplies v5 and v6
coordinate sets and checksums. Count transcripts only, excluding union genes.
"""

import collections
import gzip
import hashlib
import json
import re

import project
from annotations.rna_bulk import (
    WORK,
    count,
    get,
    model,
    organelle,
    release,
    sha,
    taxonomy,
)

HOME = "https://v7.noncode.org/"
INDEX = HOME + "download.php"
ARTICLES = {"v5": "https://doi.org/10.1093/nar/gkx1107", "v6": "https://doi.org/10.1093/nar/gkaa1046"}
# Native species abbreviations and UCSC assembly names in the download catalogue.
TAXA = dict(
    ATH=3702,
    BNA=3708,
    BRA=3711,
    CQU=63459,
    CRE=3055,
    CSA=3659,
    GMA=3847,
    GRA=29730,
    MAC=4641,
    MAL=3750,
    MES=3983,
    MTR=3880,
    ORU=4529,
    OSA=4530,
    POP=3694,
    PPA=3218,
    SLY=4081,
    STU=4113,
    TAE=4565,
    TCA=3641,
    TPR=57577,
    VVI=29760,
    ZMA=4577,
    hg38=9606,
    mm10=10090,
    bosTau6=9913,
    rn6=10116,
    galGal4=9031,
    ce10=6239,
    dm6=7227,
    danRer10=7955,
    sacCer3=4932,
    panTro4=9598,
    gorGor3=9593,
    ponAbe2=9601,
    rheMac3=9544,
    monDom5=13616,
    ornAna1=9258,
    susScr3=9823,
)
PROVIDER = dict(
    id="NONCODE",
    name="NONCODE",
    reference=ARTICLES["v6"],
    notes=(
        "NONCODE combines literature and database transcript collections, including Ensembl and RefSeq, "
        "on named assemblies. It filters coding matches and screens coding potential with CNCI or CNIT. "
        "The v7 download page supplies v5 and v6 BEDs. The BEDs omit transcript-specific source and assay "
        "support. The project grades intact multiexon models above single-exon models. "
        "Gene summaries and separate RNAcentral placements provide no additional support."
    ),
)
RULES = {
    "noncode.splice": (
        2,
        "The NONCODE transcript passed the release’s coding filters and has at least 200 nt of exonic sequence and a multiexon structure on the named assembly. The project takes the splice structure as additional support. The BED carries no independent assay for the exon or gap boundaries.",
    ),
    "noncode.single": (
        3,
        "The transcript passed NONCODE’s coding filters and length checks. Without a splice structure or individual validation in the BED the project retains it at Tier 3.",
    ),
    "noncode.strand": (4, "The NONCODE transcript has no assigned strand in the BED file."),
    "noncode.reference": (
        4,
        "The NONCODE placement is on an organelle, alternative locus, patch or sequence absent from the named assembly, or outside the reference bounds.",
    ),
    "noncode.invalid": (
        4,
        "The NONCODE transcript contains under 200 nt of exonic sequence, an exon gap of at most 5 nt, or inconsistent exon coordinates.",
    ),
}


def rules():
    return [
        dict(
            id=k,
            version=1,
            tier_id=t,
            status="assessed",
            scope={"NONCODE": ["lncrna", "intron"]},
            reason=why,
            citation=ARTICLES["v6"],
        )
        for k, (t, why) in RULES.items()
    ]


def catalogue():
    entries = []
    for row in re.findall("<tr .+?</tr>", get(INDEX, WORK / "noncode.html").read_text(), re.S):
        link = re.search(r"datadownload/([A-Za-z0-9_.]+\.bed\.gz)", row)
        if not link:
            continue
        name = link[1]
        digest = re.search(r"\b[0-9a-f]{32}\b", row)[0]
        key = name.split(".")[0].split("_")[-1]
        entries.append(("ATH" if key == "tair10" else key, name, digest))
    if len(entries) != 40 or set(k for k, _, _ in entries) != set(TAXA):
        raise ValueError("Unexpected NONCODE coordinate index")
    return entries


def reference(key):
    plant = key.isupper()
    url = (
        HOME + f"Plants/{key}/seq/refSeqs.json"
        if plant
        else f"https://hgdownload.soe.ucsc.edu/goldenPath/{key}/bigZips/{key}.chrom.sizes"
    )
    path = get(url, WORK / f"nc_{key}.sizes")
    excluded = set()
    if plant:
        sizes = {}
        names = set()
        for rec in json.loads(path.read_text()):
            s, desc = rec["name"], rec.get("description", "")
            sizes[s] = rec["length"]
            if re.search(r"chloroplast|mitochondr|plastid", desc, re.I):
                excluded.add(s)
            elif m := re.search(r"(?:^| )\w+:([^: ]+):[^ ]+:1:\d+:1(?: REF)?$", desc):
                names.add(m[1])
        # In these browsers the assembly is in chromosome names or plaintext.
        assembly = {"CQU": "ASM168347v1", "MES": "Manihot esculenta v6", "SLY": "SL2.50"}.get(key)
        if not assembly:
            if len(names) != 1:
                raise ValueError((key, names))
            assembly = next(iter(names))
    else:
        sizes = {r[0]: int(r[1]) for line in path.read_text().splitlines() if (r := line.split())}
        assembly = key
    excluded.update(s for s in sizes if organelle(s) or re.search(r"_alt|_patch|_fix|_hap", s, re.I))
    return assembly, sizes, excluded, {url: sha(path)}


def summarize(path, sizes, excluded):
    rows = []
    bad = collections.Counter()
    example = {}
    seen = set()
    for line in gzip.open(path, "rt"):
        row = line.split()
        seq, lo, hi, id, _, strand = row[:6]
        if re.fullmatch(r"NON[A-Z]{3}G\d+(\.\d+)?", id):
            continue
        if not re.fullmatch(r"NON[A-Z]{3}T\d+(\.\d+)?", id):
            raise ValueError(id)
        if id in seen:
            raise ValueError("Duplicate transcript " + id)
        seen.add(id)
        if "tair10" in path.name:
            seq = seq.removeprefix("chr")
        lo, hi = int(lo), int(hi)
        widths = [int(w) for w in row[10].strip(",").split(",")]
        starts = [int(x) + lo for x in row[11].strip(",").split(",")]
        exons = [(x, x + w) for x, w in zip(starts, widths, strict=True)]
        gaps = [(left[1], right[0]) for left, right in zip(exons, exons[1:])]
        reject = None
        if strand not in ("+", "-"):
            reject = "noncode.strand"
        elif seq in excluded or not 0 <= lo < hi <= sizes.get(seq, 0):
            reject = "noncode.reference"
        elif (
            len(exons) != int(row[9])
            or sum(widths) < 200
            or min(widths) < 1
            or lo != exons[0][0]
            or hi != exons[-1][1]
            or any(b - a <= 5 for a, b in gaps)
        ):
            reject = "noncode.invalid"
        if reject:
            bad[reject] += 1
            example.setdefault(reject, id)
            continue
        q = "noncode.splice" if gaps else "noncode.single"
        parts = [(x, y, "lncrna", q) for x, y in exons]
        parts.extend((x, y, "intron", q) for x, y in gaps)
        rows.append(model(id, seq, strand, parts, sizes[seq]))
    if not rows:
        raise ValueError(("No usable transcripts", path))
    result = count(rows, {q: t for q, (t, why) in RULES.items()})
    if bad:
        result["lncrna"]["4"] = {"records": sum(bad.values()), "why": dict(bad), "examples": example}
    return result


def run():
    output = WORK / "noncode.tmp"
    coverage = collections.Counter()
    with gzip.open(output, "wt") as out:
        for key, name, md5 in catalogue():
            tax = TAXA[key]
            version = "v5" if "v5" in name else "v6"
            url = HOME + "datadownload/" + name
            path = get(url, WORK / name)
            if md5 != hashlib.md5(path.read_bytes()).hexdigest():
                raise ValueError("Checksum mismatch: " + name)
            assembly, sizes, excluded, inputs = reference(key)
            counts = summarize(path, sizes, excluded)
            inputs[INDEX] = sha(WORK / "noncode.html")
            rel = release(
                tax,
                "NONCODE",
                assembly,
                url,
                version,
                sha(path),
                dict(inputs=inputs, article=ARTICLES[version], md5=md5),
            )
            print(
                project.compact(
                    dict(
                        release=rel,
                        assembly_name=assembly,
                        scientific_name=taxonomy().name(tax),
                        counts=counts,
                    )
                ),
                file=out,
            )
            coverage.update({int(k): v["records"] for k, v in counts["lncrna"].items()})
    output.replace(WORK / "noncode.jsonl.gz")
    print("NONCODE transcripts by tier", coverage)


if __name__ == "__main__":
    run()
