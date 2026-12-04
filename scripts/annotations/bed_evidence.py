"""Release-local ID and coordinate joins for BED, genePred and other RNA tables."""

from collections import defaultdict
import gzip
import json
import re

import pyarrow as pa
from record_store import reference, CACHE, SEGMENTS, NATIVE

EXTRA = CACHE / "extra"


def lines(path):
    with path.open("rb") as h:
        zipped = h.read(2) == b"\x1f\x8b"
    return (gzip.open if zipped else open)(path, "rt")


def rows(file):
    for line in lines(file):
        if not line.startswith("#"):
            yield line.rstrip("\n").split("\t")


def blocks(v):
    return [
        (int(v[1]) + int(b), int(v[1]) + int(b) + int(n))
        for n, b in zip(
            v[10].rstrip(",").split(","), v[11].rstrip(",").split(","), strict=True
        )
    ]


def gaps(b):
    return [(x[1], y[0]) for x, y in zip(b, b[1:]) if x[1] < y[0]]


def parts(b, f, rule):
    return [(a, h, f, rule) for a, h in b]


def collect(d, models):
    refs = {k: (v, z, e) for k, v, z, e in reference(d).iter_rows()}
    schema = pa.schema(
        [(k, pa.string()) for k in NATIVE]
        + [
            ("sequence", pa.string()),
            ("length", pa.int64()),
            ("lower_bound", pa.int8()),
            ("strand", pa.string()),
        ]
        + [
            (k, pa.list_(pa.int64() if k in ("start", "end") else pa.string()))
            for k in SEGMENTS
        ]
    )
    cols = [[] for _ in schema]
    batches = []

    def flush():
        batches.append(
            pa.RecordBatch.from_arrays(
                [pa.array(c, type=f.type) for c, f in zip(cols, schema)], schema=schema
            )
        )
        for c in cols:
            c.clear()

    for seq, st, id, method, support, seg in models:
        if not seg:
            continue
        key = seq
        if key not in refs and re.fullmatch(r"chr([0-9]+|X|Y|W|Z)", seq, re.I):
            key = seq[3:]
        length, lower, exclude = refs.get(key, (max([x[1] for x in seg] + [0]), 1, 0))
        splits = []
        for a, h, f, b in seg:
            if exclude or seq in ("chrM", "ChrM", "ChrC", "MT") or "_alt" in seq:
                b = "O.nonprimary"
            if a < 0 or h <= a or (not lower and length < h):
                b = "O.range"
            if f == "intron" and 0 < h - a <= 5 and not b.startswith("O."):
                b = "O.microgap"
            splits.append((a, h, f, b))
        for col, val in zip(
            cols,
            (id, method, support, "", "", "", seq, length, lower, st, *zip(*splits)),
            strict=True,
        ):
            col.append(val)
        if len(cols[0]) >= 16000:
            flush()
    if cols[0]:
        flush()
    return pa.Table.from_batches(batches, schema=schema)


def toga(d):
    file = EXTRA / (d["id"] + "orth")
    orth = {}
    if file.exists():
        for r in rows(file):
            orth[r[3]] = r[4]
    for v in rows(CACHE / "raw" / d["id"]):
        b = blocks(v)
        id = v[3]
        status = orth.get(id, "")
        q = {
            "0,0,200": (
                "toga.orth"
                if status in ("one2one", "one2many", "many2one", "many2many")
                else "open.orth"
            ),
            "255,50,50": "toga.lost",
            "130,130,130": "toga.missing",
            "159,129,112": "open.paralog",
            "0,200,255": "open.partial",
            "255,160,120": "open.loss",
        }.get(v[8], "open.orth")
        if sum(y - x for x, y in b) < 3:
            q = "O.short"
        yield (
            v[0],
            v[5],
            id,
            "TOGA",
            "rgb=" + v[8] + ";orth=" + status,
            parts(b, "cds", q)
            + parts(gaps(b), "intron", "toga.gap" if q == "toga.orth" else q),
        )


def gt(d):
    k = d["id"]
    subsets = defaultdict(list)
    euk = "/eukaryota/" in d["url"]
    for suffix in (
        "",
        "_pseudo",
        "_iso_mismatch",
        "_secondary_filtered",
        "_unexpected_ac",
        "_tertiary_filtered",
    ):
        file = EXTRA / (k + suffix)
        if not file.exists():
            continue
        for r in json.load(file.open())["data"]:
            m = re.fullmatch(r"(.+):(\d+)-(\d+) \(([+-])\)", r["locus"])
            if not m:
                continue
            a, b = sorted([int(m[2]), int(m[3])])
            subsets[r["GtRNAdbID"], m[1], a - 1, b, m[4]].append((suffix, r))
    for v in rows(CACHE / "raw" / k):
        id = v[3]
        b = blocks(v)
        hits = subsets[id, v[0], int(v[1]), int(v[2]), v[5]]
        native = ""
        if len(hits) != 1:
            q = "open.trna"
        else:
            group, r = hits[0]
            native = ";".join(
                [
                    group or ("HC" if euk else "predictions"),
                    r["locus"],
                    r["isotype"],
                    str(r["score"]),
                    str(r["isotype_model"]),
                    str(r["isotype_score"]),
                    r["model_agreement"],
                    r.get("features", ""),
                ]
            )
            if group == "_pseudo" or "pseudo" in native.lower():
                q = "gt.pseudo"
            elif group in ("_secondary_filtered", "_tertiary_filtered"):
                q = "gt.filtered"
            elif group or r["model_agreement"] != "consistent" or "NNN" in id:
                q = "open.trna"
            else:
                q = "gt.high" if euk else "gt.cell"
        yield (
            v[0],
            v[5],
            id,
            "tRNAscan-SE",
            native,
            parts(b, "trna", q) + parts(gaps(b), "intron", q),
        )
