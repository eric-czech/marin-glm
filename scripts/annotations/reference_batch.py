"""Read native-coordinate annotation batches from their pinned provenance manifests.

An input manifest describes one or more completed provider releases, each with one
annotation Parquet. Other providers for the same species may still be outstanding.
Return inputs to reference_catalog.stage_release; only that whole-release operation
sets a version or publishes counts.
"""

import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import pyarrow.parquet as pq
from hub_store import catalog_path, staged_file
from reference_catalog import (
    AnnotationFile,
    Placement,
    PrimaryAssembly,
    _verified_artifact,
    artifact_path,
)


class Batch(NamedTuple):
    references: list[PrimaryAssembly]
    files: list[AnnotationFile]
    placements: list[Placement]


def _reference(assembly):
    digest = assembly["sequence_file_sha256"]
    path = catalog_path(assembly["sequence_file"])
    if path != artifact_path("sequences", digest):
        raise ValueError(f"Sequence dictionary does not match its digest: {path}")
    fasta = assembly["genomic_fasta"]
    return PrimaryAssembly(
        assembly["ncbi_taxid"],
        assembly["assembly_id"],
        fasta["url"],
        fasta["compressed_file_sha256"],
        path,
        digest,
    )


def _placements(db, record):
    """Reconcile records in the released manifest with current source evidence."""
    release = record["release_id"]
    original = record["source_annotation"]
    digest = original["compressed_file_sha256"]
    source = db.execute(
        "SELECT ncbi_taxid,assembly_id,provider_id,url,sha256 FROM releases WHERE id=?",
        (release,),
    ).fetchone()
    identity = (
        record["ncbi_taxid"],
        record["assembly_id"],
        record["provider"],
        original["url"],
        digest,
    )
    if source is None or tuple(source) != identity:
        raise ValueError(f"Native source identity changed for {release}")

    remaining = {
        row[0]: row[1:]
        for row in db.execute(
            """SELECT id,feature_id,tier_id,regions FROM annotation_evidence
           WHERE release_id=? AND regions>0 AND tier_id BETWEEN 1 AND 4""",
            (release,),
        )
    }
    totals = Counter()
    placements = []
    for group in record["evidence_by_feature_and_tier"]:
        key = group["source_evidence_id"]
        feature = group["feature_id"]
        tier = group["tier_id"]
        identity = (feature, tier, group["distinct_source_regions"])
        if key not in remaining or tuple(remaining.pop(key)) != identity:
            raise ValueError(f"Duplicate or changed source evidence {key} in {release}")
        accepted = 0
        original_parts = 0
        for decision in group["decisions"]:
            n = decision["source_part_assertions"]
            kept = decision["accepted_part_assertions"]
            t4 = decision["excluded_original_t4_parts"]
            lost = decision["unplaced_positive_parts"]
            if (
                any(type(x) is not int or x < 0 for x in (n, kept, t4, lost))
                or n != kept + t4 + lost
            ):
                raise ValueError(f"Source parts do not reconcile for {key}")
            if lost:
                raise ValueError(
                    f"Native manifest has unexplained coordinate losses for {key}"
                )
            if t4 != (n if tier == 4 else 0):
                raise ValueError(
                    f"Source exclusions disagree with original evidence tier for {key}"
                )
            accepted += kept
            original_parts += n
            totals.update({"original": n, "accepted": kept, "t4": t4})
        if tier <= 3:
            placements.append(Placement(key, accepted, original_parts, digest, {}))
    expected = (
        record["original_part_assertions"],
        record["usable_part_assertions"],
        record["omitted_source_tier4"],
        record["omitted_during_placement"],
    )
    if (
        remaining
        or (totals["original"], totals["accepted"], totals["t4"], 0) != expected
    ):
        raise ValueError(
            f"Missing evidence groups or unreconciled totals for {release}"
        )
    return placements


def _native_inputs(manifest):
    """Recover the same reference and evidence records from either pinned native export."""
    if "releases" not in manifest:
        return manifest["assemblies"], manifest["annotations"]
    assemblies = {}
    annotations = []
    for release in manifest["releases"]:
        result = release["source_counts"]
        check = release["file_readback"]
        reference = release["reference"]
        taxid = release["ncbi_taxid"]
        identifier = release["source_release_id"]
        assembly = release["assembly_id"]
        if (
            identifier != result["source_release_id"]
            or identifier != check["release_id"]
            or taxid != result["source_ncbi_taxid"]
            or taxid != reference["ncbi_taxid"]
            or assembly != result["source_assembly_id"]
            or assembly != reference["assembly_id"]
            or check["accepted_rows"] != result["accepted_part_assertions"]
            or check["interval_sha256"] != result["normalized_file_sha256"]
            or result["source_part_assertions"]
            != result["source_eligible_part_assertions"] + result["original_t4_parts"]
        ):
            raise ValueError(f"Native export and independent readback disagree for {identifier}")
        selection = {
            "ncbi_taxid": taxid,
            "assembly_id": assembly,
            "sequence_file": release["sequence_dictionary_path"],
            "sequence_file_sha256": reference["sequence_manifest_sha256"],
            "genomic_fasta": reference["products"]["genomic_fasta"],
        }
        if assemblies.setdefault(taxid, selection) != selection:
            raise ValueError(f"Conflicting primary references for species {taxid}")
        annotations.append({
            "release_id": identifier,
            "ncbi_taxid": taxid,
            "assembly_id": assembly,
            "provider": result["provider_id"],
            "source_annotation": {
                "url": result["source_annotation_url"],
                "compressed_file_sha256": result["source_annotation_file_sha256"],
            },
            "annotation_file": release["annotation_path"],
            "annotation_file_sha256": result["normalized_file_sha256"],
            "evidence_by_feature_and_tier": result["groups"],
            "original_part_assertions": result["source_part_assertions"],
            "usable_part_assertions": result["accepted_part_assertions"],
            "omitted_source_tier4": result["original_t4_parts"],
            "omitted_during_placement": result["unplaced_eligible_parts"],
        })
    return assemblies.values(), annotations


def load_native_batch(db, project_root, manifest_name):
    """Read the catalog-pinned manifest; inspect each physical shard one at a time."""
    root = Path(project_root).resolve()
    manifest_path = catalog_path(manifest_name)
    metadata = db.execute(
        "SELECT sha256,bytes FROM detail_assets WHERE path=? AND hub_url IS NOT NULL",
        (manifest_path,),
    ).fetchone()
    if metadata is None:
        raise ValueError(f"No pinned manifest for {manifest_name}")
    with staged_file(db, root, manifest_path) as path, path.open("rb") as stream:
        if (
            path.stat().st_size != metadata[1]
            or hashlib.file_digest(stream, "sha256").hexdigest() != metadata[0]
        ):
            raise ValueError(f"Manifest checksum mismatch for {manifest_name}")
        stream.seek(0)
        with gzip.GzipFile(fileobj=stream) as decoded:
            manifest = json.load(decoded)
    assemblies, annotations = _native_inputs(manifest)
    refs = [_reference(a) for a in assemblies]
    reference_keys = {ref.ncbi_taxid: ref.assembly_id for ref in refs}
    if len(reference_keys) != len(refs):
        raise ValueError("More than one reference reported for a species")
    files = []
    placements = []
    releases = set()
    for record in annotations:
        release, taxid, assembly = (
            record["release_id"],
            record["ncbi_taxid"],
            record["assembly_id"],
        )
        if release in releases or reference_keys.get(taxid) != assembly:
            raise ValueError(f"Duplicate release or wrong reference for {release}")
        releases.add(release)
        placed = _placements(db, record)
        digest = record["annotation_file_sha256"]
        path = catalog_path(record["annotation_file"])
        with _verified_artifact(db, root, path, digest, "annotations") as stream:
            meta = pq.ParquetFile(stream).metadata
            if meta.num_rows != sum(e.accepted for e in placed):
                raise ValueError(
                    f"File and reconciled source counts disagree for {release}"
                )
            files.extend(
                AnnotationFile(
                    path, g, taxid, assembly, digest, meta.row_group(g).num_rows
                )
                for g in range(meta.num_row_groups)
            )
        placements.extend(placed)
    return Batch(refs, files, placements)
