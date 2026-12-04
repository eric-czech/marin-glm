"""Decisions from native submission notes and matched DDBJ product identifiers."""

import gzip
import re
from urllib.parse import unquote

import pyarrow as pa

CODING = {"cds", "intron", "5utr", "3utr"}
PROFILE = {"trna", "rrna"}
PREDICTORS = {"augustus", "genemark.hmm3", "genemark.hmm", "gmst", "helixer"}
BUILDS = {"evm", "maker", "funannotate"}


def products(path):
    """Use the submitted product on this placement and versioned protein only."""
    out = {}
    with gzip.open(path, "rt") as fp:
        for line in fp:
            if "\tCDS\t" not in line:
                continue
            tags = dict(
                t.split("=", 1)
                for t in line.rstrip().split("\t")[-1].split(";")
                if "=" in t
            )
            desc = unquote(tags.get("product", ""))
            if not desc or re.search(
                r"hypothetical|unnamed|uncharacterized|unknown|predicted protein",
                desc,
                re.I,
            ):
                continue
            if tags.get("Parent") and tags.get("protein_id"):
                key = tags["Parent"], tags["protein_id"]
                if out.setdefault(key, desc) != desc:
                    out[key] = ""
    return out


def decide(prior, feature, method, study=None, named=False):
    if prior not in ("open.origin", "study.align"):
        return prior
    if feature == "intron" and method == "isoseq":
        return "submit.long"
    if prior != "open.origin":
        return prior
    if feature in PROFILE and (
        method in {"trnascan-se", "rnammer-1.2"} or study == "silk"
    ):
        return "rna.profile"
    if feature not in CODING:
        return prior
    if study == "silk":
        return "silk.named" if named else "silk.unfiltered"
    if study == "aligned" or method == "isoseq":
        return "study.align"
    if method == "gemoma":
        return "submit.homolog"
    if method in PREDICTORS:
        return "model.ab"
    if method in BUILDS:
        return "submit.build"
    if method == "liftoff":
        return "submit.lift"
    return prior


def annotate(table, study=None, names=None):
    """Accept a study designation only after checking accession and methods."""
    rules = []
    support = []
    names = names or {}
    for batch in table.select(
        ["record_id", "protein", "support", "feature", "decision"]
    ).to_batches(max_chunksize=8192):
        for v in batch.to_pylist():
            desc = names.get((v["record_id"], v["protein"]))
            native = v["support"]
            methods = set(re.findall(r"(?i)source:([^;%|~]+)", native.lower()))
            method = next(iter(methods)) if len(methods) == 1 else ""
            rules.append(
                [
                    decide(k, f, method, study, bool(desc))
                    for k, f in zip(v["decision"], v["feature"], strict=True)
                ]
            )
            support.append(native + (";product=" + desc if desc else ""))
    for k, v in [
        ("support", pa.array(support)),
        ("decision", pa.array(rules, type=pa.list_(pa.string()))),
    ]:
        table = table.set_column(table.schema.get_field_index(k), k, v)
    return table
