"""Display names and wording for public catalogue records."""
import re


DISPLAY_FIELDS = {
    "dataset_name", "description", "limitations", "name", "note", "notes",
    "rationale", "scope", "selection", "split_rule", "statement", "title",
}
SOURCE_LABELS = {
    "Atlas of AI-designed enhancers": "AI-designed enhancer panel",
    "Atlas single-cell": "Single-cell",
    "TenK10K atlas call calibration": "TenK10K variant call calibration",
    "Atlas tunes": "The enhancer panel workflow tunes",
    "Atlas population": "Enhancer panel population",
    "prior,Atlas,Siraj": "the prior panel, enhancer panel, Siraj",
    "prior, Atlas, Siraj": "the prior panel, enhancer panel, Siraj",
    "scATAC atlas consensus peaks": "scATAC consensus peaks",
    "single-cell atlas pseudobulks": "single-cell pseudobulks",
    "vaccination-atlas cells": "vaccination cohort cells",
    "BEND 2.0: atlas sequence-family transfer": "BEND 2.0: enhancer sequence-family transfer",
}
ENHANCER_ASSETS = {
    "source-activities": "source activities",
    "population": "population",
    "candidate-activities": "candidate activities",
}
COLLECTION_WORD = re.compile(r"(?<![-/\w.])atlas(?![-/\w]|\.\w)", re.IGNORECASE)


def revise_catalogue_copy(payload):
    for records in payload.values():
        for record in records:
            for field in DISPLAY_FIELDS.intersection(record):
                value = record[field]
                if not isinstance(value, str) or "atlas" not in value.lower():
                    continue
                if field == "title":
                    for filename, label in ENHANCER_ASSETS.items():
                        if value.endswith(f"/atlas-{filename}.parquet"):
                            value = f"BEND2 enhancer panel · {label}"
                            break
                for old, new in SOURCE_LABELS.items():
                    value = value.replace(old, new)
                record[field] = COLLECTION_WORD.sub(
                    lambda match: "Dataset" if match[0][0].isupper() else "dataset",
                    value,
                )
