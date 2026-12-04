"""Specialist transcript boundaries. Reads public tables; writes summary counts only."""

import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from annotation_counts import stream
from regulatory_counts import binary, summarize, xrows


def bacterial(name, pmc, file, *, summarize=summarize):
    url = "https://pmc-oa-opendata.s3.amazonaws.com/" + pmc + ".1/" + file
    z = zipfile.ZipFile(binary(url))
    promoters = set()
    leaders = set()

    def add(c, t, s, w):
        promoters.add((c, t - 1, t, s))
        if w > 0:
            leaders.add((c, t - 1, t + w - 1, s) if s == "+" else (c, t - w, t, s))

    if pmc == "PMC7366714":
        # Table 1, sheet 2. Skip yellow cells, the authors' rejected calls.
        for r in xrows(z, [2], skip_styles={"13", "19"}):
            if r.get("A", "").startswith("NC_"):
                c = r["A"].split()[0]
            if c != "NC_004663.1" or r.get("D") != "1" or not r.get("I", "").isdigit():
                continue
            add(c, int(r["E"]), r["F"], int(r["I"]))
        label = "VPI-5482 · NC_004663.1 · enriched primary starts with assigned leaders, Supplementary Data 1"
    else:
        sheet = zipfile.ZipFile(io.BytesIO(z.read("Table_S3.xlsx")))
        for r in xrows(sheet, [1]):
            if not r.get("F", "").isdigit() or not r.get("C", "").isdigit():
                continue
            add("ATCC 13032", int(r["C"]), r["B"], int(r["F"]))
        label = "ATCC 13032 · assigned starts and coding leaders, Table S3"
    return [
        (
            name,
            k,
            dict(
                s="native",
                m=label,
                k="transcript ends " + name,
                u="https://pmc.ncbi.nlm.nih.gov/articles/" + pmc + "/",
                **summarize(rows),
            ),
        )
        for k, rows in [("5utr", leaders), ("promoter", promoters)]
    ]


def yeast(*, summarize=summarize):
    url = "https://zenodo.org/records/20828039"
    base = url + "/files/Data_Annotation_"
    with stream(base + "DRS_UTR_corrected.tsv?download=1") as lines:
        next(lines)
        supported = {g: [int(a), int(b)] for g, a, b in (r.split() for r in lines)}
    regions = defaultdict(list)
    consensus = defaultdict(list)
    with stream(base + "Final_UTRs.gff3?download=1") as lines:
        for line in lines:
            if line.startswith("#"):
                continue
            c, _, _, l, h, _, s, _, a = line.rstrip().split("\t")
            if not l.strip().isdigit() or not h.strip().isdigit() or not set(c) <= set("XVI"):
                continue
            for i, f in enumerate(["five_prime_UTR", "three_prime_UTR"]):
                # The file calls these CDS in column 3. Match the feature ID
                # and the independently reported DRS length to exclude filler.
                id_ = a.split(";")[0].removeprefix("ID=")
                if not id_.endswith("_" + f):
                    continue
                g = id_.removesuffix("_" + f)
                if int(h) >= int(l) > 0:
                    consensus[["5utr", "3utr"][i]].append((c, int(l) - 1, int(h), s))
                if supported.get(g, [0, 0])[i] == int(h) - int(l) + 1:
                    regions[["5utr", "3utr"][i]].append((c, int(l) - 1, int(h), s))
    merged = [
        (
            "Saccharomyces cerevisiae",
            k,
            dict(
                s="native",
                k="transcript ends Saccharomyces cerevisiae",
                m="S288C R64-4-1 · merged direct RNA and Nagalakshmi transcript ends · nuclear UTRs",
                u=url,
                **summarize(xs),
            ),
        )
        for k, xs in consensus.items()
    ]
    return merged + [
        (
            "Saccharomyces cerevisiae",
            k,
            dict(
                s="native",
                k="transcript ends Saccharomyces cerevisiae",
                m="S288C R64-4-1 · direct RNA · nuclear UTRs matching reported end-specific lengths",
                u=url,
                **summarize(xs),
            ),
        )
        for k, xs in regions.items()
    ]


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    for n, pmc, file in [
        ("Bacteroides thetaiotaomicron", "PMC7366714", "41467_2020_17348_MOESM3_ESM.xlsx"),
        ("Corynebacterium glutamicum", "PMC3890552", "1471-2164-14-888-S1.zip"),
    ]:
        (cache / (pmc + ".json")).write_text(json.dumps(bacterial(n, pmc, file)))
    (cache / "yeast.json").write_text(json.dumps(yeast()))
