"""Compact, model-level annotation ledger. All spans are zero-based, half-open.

The parallel list columns associate each interval with a feature and a decision.
Native evidence is stored once per model, regardless of exon count.
"""

import subprocess
import numpy as np
import pyarrow as pa
from pyarrow import csv, parquet as pq
import polars as pl

from intervals import ROOT, FIELDS, TYPES

CACHE = ROOT / "data/support/cache/tier-v1"
LEDGER = ROOT / "data/support/local/evidence"
NATIVE = ["record_id", "method", "support", "name", "protein", "parent"]
SEGMENTS = ["start", "end", "feature", "decision"]


def dest(d):
    return LEDGER / d["provider_id"].lower().replace(" ", "-") / (d["id"] + ".parquet")


def reference(d):
    return (
        pl.scan_parquet(ROOT / d["path"])
        .group_by("sequence")
        .agg(
            pl.col("length").max(),
            pl.col("lower_bound").min(),
            (pl.col("basis") == "O.nonprimary").any().cast(pl.Int8).alias("excluded"),
        )
        .collect()
    )


def store(table, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".pending")
    pq.write_table(
        table,
        tmp,
        compression="zstd",
        compression_level=4,
        use_dictionary=[
            "feature.list.element",
            "decision.list.element",
            "sequence",
            "length",
            "strand",
            "method",
        ],
        column_encoding={
            k + ".list.element": "DELTA_BINARY_PACKED" for k in ("start", "end")
        },
    )
    tmp.replace(path)


def tsv(file, cols, types):
    return csv.read_csv(
        file,
        read_options=csv.ReadOptions(column_names=cols, use_threads=False),
        parse_options=csv.ParseOptions(delimiter="\t", quote_char=False),
        convert_options=csv.ConvertOptions(
            column_types=types, strings_can_be_null=False
        ),
    )


def pack(meta, intervals):
    index = intervals["serial"].to_numpy()
    first = np.r_[0, np.flatnonzero(np.diff(index)) + 1]
    assert np.array_equal(index[first], np.arange(len(meta)))
    offsets = pa.array(np.r_[first, len(index)], type=pa.int32())
    for k in ("sequence", "length", "lower_bound", "strand"):
        meta = meta.append_column(k, intervals[k].take(first))
    for k in SEGMENTS:
        meta = meta.append_column(
            k,
            pa.ListArray.from_arrays(
                offsets, intervals[k if k != "decision" else "basis"].combine_chunks()
            ),
        )
    return meta


BENCHMARKED = {
    "protozoa",
    "invertebrate",
    "vertebrate_other",
    "plant",
    "vertebrate_mammalian",
    "fungi",
}


def native_gff(d, raw, cache=CACHE):
    k = d["id"]
    p = d["provider_id"]
    fam = {
        "Ensembl": "gtf" if d["url"].endswith(".gtf.gz") else "ensembl",
        "Carbon-A": "carbon",
        "Phytozome": "plant",
        "GenBank": "submitted",
    }.get(p, "ncbi")
    if p == "GenBank":
        from models import describe

        fam = describe(
            dict(
                url=d["url"],
                name=d.get("species", ""),
                label=p,
                acc=d["assembly_id"],
                annotation="Annotation submitted by " + (d["producer"] or ""),
            )
        )[0]
    sizes = cache / (k + ".sizes")
    rec = cache / (k + ".models")
    spans = cache / (k + ".tsv")
    reference(d).write_csv(sizes, separator="\t", include_header=False)
    try:
        with spans.open("wb") as out:
            subprocess.run(
                [
                    cache / "gff",
                    raw,
                    sizes,
                    cache / "verified" / str(d["taxid"]),
                    fam,
                    d["producer"] or "",
                    rec,
                    p,
                ],
                stdout=out,
                check=True,
            )
        model = tsv(rec, NATIVE, {k: pa.string() for k in NATIVE})
        table = tsv(spans, FIELDS + ["serial"], dict(TYPES, serial=pa.int32()))
        if p == "Carbon-A" and (
            str(d.get("genetic_code")) != "1"
            or d["url"].split("/")[-3] not in BENCHMARKED
        ):
            import pyarrow.compute as pc

            b = table["basis"]
            b = pc.if_else(
                pc.is_in(b, value_set=pa.array(["carbon.pass", "carbon.below"])),
                "carbon.scope",
                b,
            )
            table = table.set_column(table.schema.get_field_index("basis"), "basis", b)
        return pack(model, table)
    finally:
        sizes.unlink(missing_ok=True)
        rec.unlink(missing_ok=True)
        spans.unlink(missing_ok=True)
