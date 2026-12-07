"""Read verified annotation batches from their pinned provenance and reconciliation files.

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
    placement_detail,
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
        missing = 0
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
            if t4 != (n if tier == 4 else 0):
                raise ValueError(
                    f"Source exclusions disagree with original evidence tier for {key}"
                )
            accepted += kept
            original_parts += n
            missing += lost
            totals.update({"original": n, "accepted": kept, "t4": t4, "lost": lost})
        reasons = group.get("loss_reasons", {})
        loss_file = group.get("loss_file")
        if sum(reasons.values()) != missing or bool(loss_file) != bool(missing):
            raise ValueError(f"Manifest has unexplained coordinate losses for {key}")
        if missing and loss_file != record.get("loss_file"):
            raise ValueError(f"Source loss file disagrees with readback for {key}")
        if tier <= 3:
            placement = Placement(
                key, accepted, original_parts, digest, reasons, loss_file
            )
            placement_detail(placement)
            placements.append(placement)
    expected = (
        record["original_part_assertions"],
        record["usable_part_assertions"],
        record["omitted_source_tier4"],
        record["omitted_during_placement"],
    )
    if (
        remaining
        or (totals["original"], totals["accepted"], totals["t4"], totals["lost"])
        != expected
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
            raise ValueError(
                f"Native export and independent readback disagree for {identifier}"
            )
        loss_file = None
        if result["unplaced_eligible_parts"]:
            loss_sha = result["placement_loss_sha256"]
            name = f"placement-detail/{loss_sha}.parquet"
            if (
                result["placement_loss_file"] != name
                or check["placement_loss_file"] != name
                or check["placement_loss_sha256"] != loss_sha
                or check["placement_loss_rows"] != result["unplaced_eligible_parts"]
            ):
                raise ValueError(f"Placement loss readback differs for {identifier}")
            loss_file = catalog_path(name)
        selection = {
            "ncbi_taxid": taxid,
            "assembly_id": assembly,
            "sequence_file": release["sequence_dictionary_path"],
            "sequence_file_sha256": reference["sequence_manifest_sha256"],
            "genomic_fasta": reference["products"]["genomic_fasta"],
        }
        if assemblies.setdefault(taxid, selection) != selection:
            raise ValueError(f"Conflicting primary references for species {taxid}")
        annotations.append(
            {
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
                "loss_file": loss_file,
            }
        )
    return assemblies.values(), annotations


def _read_manifest(db, root, manifest_name):
    relative = catalog_path(manifest_name)
    metadata = db.execute(
        "SELECT sha256,bytes FROM detail_assets WHERE path=? AND hub_url IS NOT NULL",
        (relative,),
    ).fetchone()
    if metadata is None:
        raise ValueError(f"No pinned manifest for {manifest_name}")
    with staged_file(db, root, relative) as path, path.open("rb") as stream:
        if (
            path.stat().st_size != metadata[1]
            or hashlib.file_digest(stream, "sha256").hexdigest() != metadata[0]
        ):
            raise ValueError(f"Manifest checksum mismatch for {manifest_name}")
        stream.seek(0)
        if Path(relative).suffix == ".gz":
            with gzip.GzipFile(fileobj=stream) as decoded:
                return json.load(decoded)
        return json.load(stream)


def load_native_batch(db, project_root, manifest_name):
    """Read the catalog-pinned manifest; inspect each physical shard one at a time."""
    root = Path(project_root).resolve()
    manifest = _read_manifest(db, root, manifest_name)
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


def load_reconciled_batch(db, project_root, manifest_name, *, summary_name=None):
    """Match the staged rows to the producer's pinned counts and original catalog releases."""
    root = Path(project_root).resolve()
    manifest = _read_manifest(db, root, manifest_name)
    stage = manifest["stage_inputs"]
    refs = [PrimaryAssembly(**row) for row in stage["references"]]
    files = [AnnotationFile(**row) for row in stage["files"]]
    placements = [Placement(**row) for row in stage["placements"]]
    expected = {}
    summary_sha = manifest.get("public_summary_sha256")
    if summary_sha:
        summaries = db.execute(
            """SELECT path FROM detail_assets WHERE sha256=? AND hub_url IS NOT NULL
               AND path LIKE 'data/support/local/references/reconciliation/%'""",
            (summary_sha,),
        ).fetchall()
        if len(summaries) != 1:
            raise ValueError("Missing or ambiguous pinned source reconciliation")
        companion = str(
            Path(summaries[0][0]).relative_to("data/support/local/references")
        )
        if summary_name is not None and summary_name != companion:
            raise ValueError(
                "Explicit source summary differs from the one identified by its producer"
            )
        summary_name = companion
    elif summary_name is None:
        raise ValueError("Supply the pinned companion source summary for this manifest")
    summary = _read_manifest(db, root, str(summary_name))
    target_rows = Counter()
    for release in summary["releases"]:
        rid = release["release_id"]
        taxid = release["ncbi_taxid"]
        source = db.execute(
            "SELECT ncbi_taxid,assembly_id,url,sha256,provenance FROM releases WHERE id=?",
            (rid,),
        ).fetchone()
        catalog_assembly = release.get(
            "source_assembly_alias", release["source_assembly_id"]
        )
        if source is None or tuple(source[:3]) != (
            taxid,
            catalog_assembly,
            release["source_url"],
        ):
            raise ValueError(f"Source identity differs for {rid}")
        if release["source_sha256"] != source[3]:
            raise ValueError(f"Source identity differs for {rid}")
        digest = source[3]
        if source[3] is None:
            digest = release.get("ledger_sha256")
            if release.get("provider_input_files") != json.loads(source[4] or "{}").get(
                "inputs", {}
            ):
                raise ValueError(f"Provider input files differ for {rid}")
            # Multi-file sources can have a pinned record ledger instead of a single upstream digest.
            known = db.execute(
                """SELECT 1 FROM detail_assets WHERE release_id=? AND sha256=?
                   AND (path LIKE 'data/support/local/evidence/%' OR path LIKE 'data/support/local/annotations/%')
                   LIMIT 1""",
                (rid, digest),
            ).fetchone()
            if known is None:
                raise ValueError(
                    f"Source identity differs for {rid}: unregistered record ledger"
                )
        if catalog_assembly != release["source_assembly_id"]:
            crosswalk = release["provider_assembly_table"]["row"]
            if (
                crosswalk.get("Assembly name"),
                crosswalk.get("NCBI accession / source"),
            ) != (catalog_assembly, release["source_assembly_id"]):
                raise ValueError(f"Provider assembly crosswalk differs for {rid}")
        catalog = {
            row[0]: row[1:]
            for row in db.execute(
                "SELECT id,feature_id,tier_id FROM annotation_evidence WHERE release_id=? AND tier_id<=3 AND regions>0",
                (rid,),
            )
        }
        parts = 0
        accepted = 0
        for group in release["evidence"]:
            eid = group["id"]
            if eid in expected or tuple(catalog.pop(eid, ())) != (
                group["feature_id"],
                group["tier_id"],
            ):
                raise ValueError(f"Duplicate or inconsistent evidence in {rid}")
            expected[eid] = (
                group["accepted"],
                group["eligible_parts"],
                digest,
            )
            accepted += group["accepted"]
            parts += group["eligible_parts"]
        if (
            catalog
            or parts != release["source_eligible_parts"]
            or accepted != release["accepted"]
        ):
            raise ValueError(f"Incomplete source accounting for {rid}")
        target_rows[taxid, release["assembly_id"]] += accepted
    if len(placements) != len(expected):
        raise ValueError("Reconciliation and staging have different evidence counts")
    for result in placements:
        placement_detail(result)
        if expected.pop(result.evidence_id, None) != (
            result.accepted,
            result.source_parts,
            result.source_sha256,
        ):
            raise ValueError(f"Staged counts differ for evidence {result.evidence_id}")
    observed = Counter()
    for file in files:
        observed[file.ncbi_taxid, file.assembly_id] += file.intervals
    if observed != target_rows:
        raise ValueError(
            "Staged row totals disagree with the target assembly or the source counts"
        )
    return Batch(refs, files, placements)


def combine_batches(batches):
    """Union overlapping manifests; conflicting versions must be resolved before staging."""
    refs, groups, placements = {}, {}, {}

    def keep(rows, key, item):
        if rows.setdefault(key, item) != item:
            raise ValueError(f"Conflicting reference-release inputs for {key}")

    for batch in batches:
        for ref in batch.references:
            keep(refs, ref.ncbi_taxid, ref)
        for group in batch.files:
            keep(groups, (group.path, group.row_group), group)
        for result in batch.placements:
            keep(placements, result.evidence_id, result)
    return Batch(list(refs.values()), list(groups.values()), list(placements.values()))
