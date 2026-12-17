"""Read verified annotation batches from their pinned provenance and reconciliation files.

An input manifest describes one or more completed provider releases, each with one
annotation Parquet. Other providers for the same species may still be outstanding.
Return inputs to reference_catalog.stage_release; only that whole-release operation
sets a version or publishes counts.
"""

import gzip
import hashlib
import json
import re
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
           WHERE release_id=? AND tier_id BETWEEN 1 AND 4
             AND (regions>0 OR (tier_id=4 AND regions=0))""",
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
        any((tier, regions) != (4, 0) for _, tier, regions in remaining.values())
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
        # The first native exports included the physical readback in the
        # window receipt. Both formats carry the same identity checks.
        check = release.get("file_readback")
        if check is None:
            check = release["window_readback"]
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
        """SELECT sha256,bytes FROM detail_assets WHERE path=?
           AND (hub_url IS NOT NULL OR access='local')""",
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


def _paired_toga_coordinate_source(release, published, source, proof):
    """Check the identities in an independently validated paired NCBI source receipt."""
    if not isinstance(proof, dict):
        return False
    if not (
        re.fullmatch(r"GCF_[0-9]+\.[0-9]+", published)
        and re.fullmatch(r"GCA_[0-9]+\.[0-9]+", source)
    ):
        return False
    overview = proof.get("provider_overview")
    if not isinstance(overview, dict) or not isinstance(overview.get("row"), dict):
        return False
    row = overview["row"]
    if (
        proof.get("release_id") != release["release_id"]
        or proof.get("ncbi_taxid") != release["ncbi_taxid"]
        or proof.get("source_annotation_sha256") != release["source_sha256"]
        or (row.get("NCBI accession / source"), row.get("Species Taxonomy ID"))
        != (published, str(release["ncbi_taxid"]))
        or not row.get("Assembly name")
    ):
        return False
    products = proof.get("assemblies")
    if not isinstance(products, dict) or products.keys() != {published, source}:
        return False
    for own, paired in ((published, source), (source, published)):
        item = products[own]
        if (
            not isinstance(item, dict)
            or item.get("paired_accession") != paired
            or item.get("ncbi_taxid") != release["ncbi_taxid"]
        ):
            return False
    checksums = [overview.get("sha256"), proof.get("source_dictionary_sha256")]
    for product in products.values():
        checksums.extend((product.get("assembly_report_sha256"), product.get("fasta_sha256")))
    return all(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
        for value in checksums
    )


def rfam_coordinate_source(release):
    """Read the exact versioned molecule dictionary proved against an Rfam archive."""
    return release.get("source_metadata", {}).get("rfam_coordinate_source")


def _verified_rfam_coordinate_source(release, published, source, proof):
    if not isinstance(proof, dict) or release.get("provider") != "Rfam":
        return False
    if not all(isinstance(a, str) and re.fullmatch(r"GC[AF]_[0-9]+\.[0-9]+", a)
               for a in (source, published)):
        return False
    shared_archive = proof.get("matching_archive_release")
    if shared_archive is None and (
        not published.startswith("GCA_")
        or source.rsplit(".", 1)[0] != published.rsplit(".", 1)[0]
        or int(source.rsplit(".", 1)[1]) < int(published.rsplit(".", 1)[1])
    ):
        return False
    if shared_archive is not None and (
        published == source
        or not isinstance(shared_archive, str)
        or shared_archive == release["release_id"]
        or not re.fullmatch(r"[0-9a-f]{64}", proof.get("matching_records_proof_sha256", ""))
    ):
        return False
    if (
        (proof.get("release_id"), proof.get("ncbi_taxid"))
        != (release["release_id"], release["ncbi_taxid"])
        or proof.get("archive_sha256") != release["source_sha256"]
        or proof.get("provider_assembly") != published
        or proof.get("verified_coordinate_assembly") != source
        or not isinstance(proof.get("upid"), str)
        or not re.fullmatch(r"UP[0-9]+", proof["upid"])
    ):
        return False
    checksums = [proof.get(key) for key in (
        "membership_sha256", "archive_sha256", "source_dictionary_sha256",
        "source_dna_proof_sha256", "source_assembly_report_sha256",
    )]
    if not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
               for value in checksums):
        return False
    dictionary = proof["source_dictionary_sha256"]
    return proof.get("source_dictionary") == f"sequences/{dictionary}.parquet"


def _verify_rfam_archive_match(db, root, release, coordinate):
    witness = coordinate["matching_archive_release"]
    row = db.execute(
        "SELECT ncbi_taxid,assembly_id,url,sha256,provenance,provider_id FROM releases WHERE id=?",
        (witness,),
    ).fetchone()
    if row is None or tuple(row[:4]) != (
        release["ncbi_taxid"], coordinate["verified_coordinate_assembly"],
        release["source_url"], release["source_sha256"],
    ) or row[5] != "Rfam" or coordinate["source_assembly_report_sha256"] not in (
        json.loads(row[4] or "{}").get("inputs", {}).values()
    ):
        raise ValueError("Matching Rfam archive release differs from the coordinate source")
    path = f"reconciliation/{coordinate['matching_records_proof_sha256']}.json"
    receipt = _read_manifest(db, root, path)
    expected = {
        "original_archive": release["source_sha256"],
        "original_rfam_release": release["release_id"],
        "matching_rfam_release": witness,
        "published_source": coordinate["provider_assembly"],
        "coordinate_source": coordinate["verified_coordinate_assembly"],
        "chosen_assembly": release["assembly_id"],
        "exact_source_coordinate_records": release["source_eligible_parts"],
        "exact_target_placements": release["accepted"],
        "exact_placement_losses": release["source_eligible_parts"] - release["accepted"],
    }
    if any(receipt.get(key) != value for key, value in expected.items()) or not all(
        isinstance(receipt.get(key), str) and re.fullmatch(r"[0-9a-f]{64}", receipt[key])
        for key in ("same_record_multiset_sha256", "same_placement_multiset_sha256",
                    "original_source_replay_sha256", "matching_source_replay_sha256")
    ):
        raise ValueError("Matching Rfam records differ from the coordinate source")


def source_assembly_names(release):
    """Return the catalog label and the source assembly identified by this pinned release."""
    rid = release["release_id"]
    taxid = release["ncbi_taxid"]
    proof = release.get("source_metadata", {})
    source = release["source_assembly_id"]
    catalog_assembly = release.get(
        "source_assembly_alias", proof.get("published_source_assembly_name", source)
    )
    rfam_source = rfam_coordinate_source(release)
    if rfam_source is not None:
        if not _verified_rfam_coordinate_source(release, catalog_assembly, source, rfam_source):
            raise ValueError(f"Original Rfam coordinate proof differs for {rid}")
    elif catalog_assembly != source:
        table = release.get("provider_assembly_table") or proof.get("source_alias_crosswalk")
        paired = proof.get("ncbi_paired_coordinate_source")
        if paired is not None:
            valid = (
                not table
                and proof.get("provider") == "TOGA"
                and _paired_toga_coordinate_source(release, catalog_assembly, source, paired)
            )
        elif table:
            crosswalk = table["row"]
            valid = (
                crosswalk.get("Assembly name"),
                crosswalk.get("NCBI accession / source"),
            ) == (catalog_assembly, source)
        else:
            # The pinned RNAcentral reconciliation records the NCBI report of
            # the exact assembly name and the source annotation file together.
            report_digest = proof.get("source_assembly_report_sha256", "")
            valid = (
                proof.get("provider") == "RNAcentral"
                and proof.get("release_id") == rid
                and proof.get("ncbi_taxid") == taxid
                and proof.get("published_source_assembly_name") == catalog_assembly
                and proof.get("source") == source
                and proof.get("source_annotation_sha256") == release["source_sha256"]
                and len(report_digest) == 64
                and all(c in "0123456789abcdef" for c in report_digest)
            )
        if not valid:
            raise ValueError(f"Provider assembly crosswalk differs for {rid}")
    return catalog_assembly, source


def _check_independent_projection(release, files, losses):
    """Bind a row-level placement readback to the files selected for publication."""
    check = release.get("independent_coordinate_checks")
    if check is None:
        return
    rid = release["release_id"]
    accepted, eligible = release["accepted"], release["source_eligible_parts"]
    if not isinstance(check, dict) or (
        check.get("release_id"), check.get("accepted"), check.get("eligible"), check.get("lost")
    ) != (rid, accepted, eligible, eligible - accepted):
        raise ValueError(f"Independent placement census differs for {rid}")
    artifacts = check.get("artifacts", {})
    if not isinstance(artifacts, dict) or (
        accepted and artifacts.get("intervals.parquet") not in files
        or losses and losses != {artifacts.get("loss.parquet")}
    ):
        raise ValueError(f"Independent placement readback differs from the staged files for {rid}")


def load_reconciled_batch(db, project_root, manifest_name, *, summary_name=None):
    """Match the staged rows to the producer's pinned counts and original catalog releases."""
    root = Path(project_root).resolve()
    manifest = _read_manifest(db, root, manifest_name)
    stage = manifest["stage_inputs"]
    refs = [PrimaryAssembly(**row) for row in stage["references"]]
    files = [AnnotationFile(**row) for row in stage["files"]]
    placements = [Placement(**row) for row in stage["placements"]]
    placed_by_evidence = {p.evidence_id: p for p in placements}
    digest_by_target = {}
    for file in files:
        digest_by_target.setdefault((file.ncbi_taxid, file.assembly_id), set()).add(file.sha256)
    expected = {}
    summary_sha = manifest.get("public_summary_sha256")
    if summary_sha:
        summaries = db.execute(
            """SELECT path FROM detail_assets WHERE sha256=?
               AND (hub_url IS NOT NULL OR access='local') AND path LIKE 'data/support/local/references/reconciliation/%'""",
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
    alias_evidence = set()
    for release in summary["releases"]:
        rid = release["release_id"]
        taxid = release["ncbi_taxid"]
        source = db.execute(
            "SELECT ncbi_taxid,assembly_id,url,sha256,provenance,provider_id FROM releases WHERE id=?",
            (rid,),
        ).fetchone()
        catalog_assembly, resolved_assembly = source_assembly_names(release)
        if source is None or tuple(source[:3]) != (
            taxid,
            catalog_assembly,
            release["source_url"],
        ):
            raise ValueError(f"Source identity differs for {rid}")
        if release["source_sha256"] != source[3]:
            raise ValueError(f"Source identity differs for {rid}")
        rfam_source = rfam_coordinate_source(release)
        if rfam_source is not None:
            original = json.loads(source[4] or "{}")
            if source[5] != "Rfam" or original.get("genomes") != [rfam_source["upid"]]:
                raise ValueError(f"Coordinate proof differs from original Rfam membership for {rid}")
            path = catalog_path(rfam_source["source_dictionary"])
            with _verified_artifact(db, root, path, rfam_source["source_dictionary_sha256"], "sequences"):
                pass
            if rfam_source.get("matching_archive_release") is not None:
                _verify_rfam_archive_match(db, root, release, rfam_source)
        paired = release.get("source_metadata", {}).get("ncbi_paired_coordinate_source")
        if paired is not None:
            catalog_provenance = json.loads(source[4] or "{}")
            overview_row = paired["provider_overview"]["row"]
            if (
                source[5] != "TOGA"
                or overview_row["Assembly name"] != catalog_provenance.get("assembly_alias")
                or overview_row["NCBI accession / source"] != catalog_assembly
            ):
                raise ValueError(f"Paired NCBI receipt differs from the original TOGA release {rid}")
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
                   AND (path LIKE 'data/support/local/evidence/%' OR path LIKE 'data/support/local/annotations/%'
                        OR (path='data/support/local/references/source/' || sha256 || '.parquet'
                            AND hub_url IS NOT NULL))
                   LIMIT 1""",
                (rid, digest),
            ).fetchone()
            if known is None:
                raise ValueError(
                    f"Source identity differs for {rid}: unregistered record ledger"
                )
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
            identity = catalog.pop(eid, None)
            if (
                eid in expected
                or identity is None
                or ("feature_id" in group and group["feature_id"] != identity[0])
                or ("tier_id" in group and group["tier_id"] != identity[1])
                or ("feature_id" in group) != ("tier_id" in group)
            ):
                raise ValueError(f"Duplicate or inconsistent evidence in {rid}")
            if catalog_assembly != resolved_assembly or rfam_source is not None:
                alias_evidence.add(eid)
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
        losses = {Path(p.loss_file).stem for group in release["evidence"]
                  if (p := placed_by_evidence.get(group["id"])) and p.loss_file}
        _check_independent_projection(release, digest_by_target.get((taxid, release["assembly_id"]), ()), losses)
        target_rows[taxid, release["assembly_id"]] += accepted
    if len(placements) != len(expected):
        raise ValueError("Reconciliation and staging have different evidence counts")
    for index, result in enumerate(placements):
        if result.loss_assembly_proof is not None:
            raise ValueError("Loss assembly proof must come from the pinned reconciliation")
        if result.loss_file and result.evidence_id in alias_evidence:
            result = result._replace(loss_assembly_proof=str(summary_name))
            placements[index] = result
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


def load_human_regulatory_batch(db, project_root):
    """Load the primary-only hg19 projection shared by five human regulatory releases."""
    from reference_catalog import _detail_file

    root = Path(project_root).resolve()

    def registry(path, digest):
        row = db.execute(
            "SELECT sha256 FROM detail_assets WHERE path=? AND hub_url IS NOT NULL",
            (path,),
        ).fetchone()
        if row is None or row[0] != digest:
            raise ValueError(f"Unregistered human regulatory artifact: {path}")

    def receipt(digest):
        name = f"reconciliation/{digest}.json"
        registry(catalog_path(name), digest)
        return _read_manifest(db, root, name)

    m = receipt("34ec4cb6c62b974c43deae4ef3f8c1a816f0f6de9823211608c66bb58842c317")
    inputs = receipt("3c194fce12c0c808b422ea625a643576c7c340ed6d3c6fbb8b8fd27747dcbfaa")
    pin = receipt("4852f0c9b3f495458703d1979985cb21e6a44719f3ade3a8807f0558f7da35c8")
    ref = PrimaryAssembly(**{name: pin[name] for name in PrimaryAssembly._fields})
    if (m["taxid"], m["assembly_id"]) != (ref.ncbi_taxid, ref.assembly_id) or pin[
        "report_sha256"
    ] not in m["pins"].values():
        raise ValueError(
            "Reference differs from the primary-only regulatory projection"
        )

    registry(ref.sequence_manifest_path, ref.sequence_manifest_sha256)
    with _verified_artifact(
        db, root, ref.sequence_manifest_path, ref.sequence_manifest_sha256, "sequences"
    ) as stream:
        physical = pq.ParquetFile(stream)
        primary = {
            r["sequence"]: r["length"]
            for r in physical.read(
                columns=["sequence", "length", "assembly_unit", "assembly_role"]
            ).to_pylist()
            if r["assembly_unit"] == "Primary Assembly"
            and r["assembly_role"]
            in ("assembled-molecule", "unlocalized-scaffold", "unplaced-scaffold")
        }

    published = {r["release_id"]: r for r in inputs["source_releases"]}
    if published.keys() != m["releases"].keys():
        raise ValueError("Companion source release membership differs")
    placements = []
    expected = {}
    for rid, r in m["releases"].items():
        documented = published[rid]
        src = db.execute(
            "SELECT ncbi_taxid,assembly_id,provider_id,url,sha256,provenance FROM releases WHERE id=?",
            (rid,),
        ).fetchone()
        if src is None or tuple(src[:4]) != (
            ref.ncbi_taxid,
            m["source_assembly"],
            r["provider"],
            documented["study_or_release_url"],
        ):
            raise ValueError(f"Original source identity differs for {rid}")
        urls = dict(json.loads(src[5]).get("inputs", {}))
        if src[4] is not None:
            urls[src[3]] = src[4]
        ledger = db.execute(
            "SELECT sha256 FROM detail_assets WHERE release_id=? AND path=? AND path LIKE 'data/support/local/evidence/%'",
            (rid, r["evidence_ledger"]),
        ).fetchone()
        if (
            urls != {f["url"]: f["sha256"] for f in documented["exact_inputs"]}
            or ledger is None
            or ledger[0] != r["source_sha256"]
            or ledger[0] != documented["source_ledger_sha256"]
            or ledger[0] != m["pins"][r["evidence_ledger"]]
        ):
            raise ValueError(
                f"Original provider files or source ledger differ for {rid}"
            )
        eligible = {
            row[0]: tuple(row[1:])
            for row in db.execute(
                "SELECT id, feature_id, tier_id, records, regions FROM annotation_evidence WHERE release_id=? AND tier_id<=3 AND regions>0",
                (rid,),
            )
        }
        for g in r["evidence"]:
            eid = g["evidence_id"]
            if eligible.pop(eid, None) != (
                g["feature_id"],
                g["tier_id"],
                g["source_models"],
                g["source_regions"],
            ):
                raise ValueError(f"Changed or duplicated regulatory evidence {eid}")
            result = Placement(
                eid,
                g["accepted"],
                g["source_parts"],
                ledger[0],
                g["losses"],
                m["losses"]["path"] if g["losses"] else None,
            )
            placement_detail(result)
            placements.append(result)
            expected[(rid, g["feature_id"], g["tier_id"])] = result
        if (
            eligible
            or sum(g["source_parts"] for g in r["evidence"]) != documented["eligible"]
            or sum(g["accepted"] for g in r["evidence"]) != documented["accepted"]
        ):
            raise ValueError(f"Regulatory release accounting differs for {rid}")

    files = []
    observed = Counter()
    reasons = Counter()
    atoms = set()
    for key, folder in (("accepted", "annotations"), ("losses", "placement-detail")):
        artifact = m[key]
        path, digest = artifact["path"], artifact["sha256"]
        registry(path, digest)
        checked = (
            _verified_artifact(db, root, path, digest, folder)
            if key == "accepted"
            else _detail_file(db, root, path, folder, "parquet")
        )
        with checked as stream:
            parquet = pq.ParquetFile(stream)
            if key == "accepted":
                groups = [
                    {
                        "row_group": i,
                        "intervals": parquet.metadata.row_group(i).num_rows,
                    }
                    for i in range(parquet.num_row_groups)
                ]
                if groups != m["row_groups"]:
                    raise ValueError(
                        "Regulatory interval row groups differ from their receipt"
                    )
                files.extend(
                    AnnotationFile(
                        path,
                        g["row_group"],
                        ref.ncbi_taxid,
                        ref.assembly_id,
                        digest,
                        g["intervals"],
                    )
                    for g in groups
                )
            columns = [
                "ncbi_taxid",
                "assembly_id",
                "release_id",
                "feature_id",
                "tier_id",
                "record_id",
                "source_part_index",
                "sequence",
                "start",
                "end",
                "strand",
            ] + (["reason"] if key == "losses" else [])
            for batch in parquet.iter_batches(columns=columns, batch_size=32768):
                for row in batch.to_pylist():
                    group = (row["release_id"], row["feature_id"], row["tier_id"])
                    atom = (
                        row["release_id"],
                        row["record_id"],
                        row["source_part_index"],
                    )
                    if (
                        group not in expected
                        or atom in atoms
                        or not row["record_id"]
                        or row["source_part_index"] is None
                        or row["source_part_index"] < 0
                        or row["ncbi_taxid"] != ref.ncbi_taxid
                        or row["strand"] not in ("+", "-", "unknown")
                        or not 0 <= row["start"] < row["end"]
                    ):
                        raise ValueError(
                            "Unexpected or duplicated regulatory source part"
                        )
                    atoms.add(atom)
                    if key == "accepted":
                        if row["assembly_id"] != ref.assembly_id or row[
                            "end"
                        ] > primary.get(row["sequence"], 0):
                            raise ValueError(
                                "Regulatory interval is outside the primary reference"
                            )
                        observed[group] += 1
                    else:
                        if row["assembly_id"] != m["source_assembly"]:
                            raise ValueError(
                                "Regulatory loss has the wrong source assembly"
                            )
                        reasons[(group, row["reason"])] += 1
    if (
        observed != Counter({k: v.accepted for k, v in expected.items()})
        or reasons
        != Counter(
            {
                (k, reason): n
                for k, v in expected.items()
                for reason, n in v.dropped.items()
            }
        )
        or len(atoms) != m["eligible"]
    ):
        raise ValueError(
            "Physical regulatory intervals or placement losses differ from source accounting"
        )
    return Batch([ref], files, placements)


def load_early_native_batch(db, project_root, manifest_name):
    """Read the pinned Phytozome and lungfish batches written before a shared format."""
    root = Path(project_root).resolve()
    manifest = _read_manifest(db, root, manifest_name)
    source = manifest["source"]
    taxid, rid = source["ncbi_taxid"], source["release_id"]
    raw_evidence = manifest.get("evidence")
    if raw_evidence is not None:
        provider = "Phytozome"
        ref = PrimaryAssembly(
            taxid, source["assembly_id"], source["fasta_url"], source["fasta_sha256"],
            artifact_path("sequences", source["sequence_manifest_sha256"]),
            source["sequence_manifest_sha256"],
        )
        source_assembly = source["assembly_id"]
        source_sha = source["source_gff_sha256"]
        interval_sha = manifest["interval_sha256"]
        claims = [
            (g["evidence_id"], g["feature_id"], g["tier_id"], g["models"],
             g["distinct_intervals"], g["accepted_assertions"], g["accepted_assertions"])
            for g in raw_evidence if g["tier_id"] <= 3
        ]
        claimed = sum(manifest["accepted_source_assertions"].values())
    else:
        provider = "Carbon-A"
        if (
            manifest["provider"] != "HuggingFaceBio Carbon-A"
            or source["nonprimary"]
            or source["unmatched"]
        ):
            raise ValueError("Expected the early lossless Carbon-A transfer")
        ref = _reference(manifest["assembly"])
        source_assembly = source["source_assembly_id"]
        source_sha = source["source_sha256"]
        interval_sha = source["interval_file"]["sha256"]
        claims = [
            (g["id"], g["feature_id"], g["tier_id"], g["records"], g["regions"],
             g["accepted"], g["eligible_parts"])
            for g in source["evidence"]
        ]
        claimed = source["accepted"]
        if (source["assembly_id"], source["source_eligible_parts"]) != (
            ref.assembly_id, claimed
        ):
            raise ValueError(f"Unreconciled transfer counts for {rid}")

    catalog = db.execute(
        "SELECT ncbi_taxid,assembly_id,provider_id,url,sha256 FROM releases WHERE id=?",
        (rid,),
    ).fetchone()
    if (
        ref.ncbi_taxid != taxid
        or catalog is None
        or (taxid, source_assembly, provider, source_sha)
        != (catalog[0], catalog[1], catalog[2], catalog[4])
        or source.get("source_url", catalog[3]) != catalog[3]
    ):
        raise ValueError(f"Source identity differs for {rid}")
    remaining = {
        r[0]: tuple(r[1:])
        for r in db.execute(
            """SELECT id,feature_id,tier_id,records,regions FROM annotation_evidence
               WHERE release_id=? AND tier_id<=3 AND regions>0""",
            (rid,),
        )
    }
    placements, expected = [], Counter()
    for eid, feature, tier, models, regions, accepted, parts in claims:
        if remaining.pop(eid, None) != (feature, tier, models, regions) or not (
            regions <= accepted == parts
        ):
            raise ValueError(f"Unreconciled source evidence {eid} for {rid}")
        placement = Placement(eid, accepted, parts, source_sha, {})
        placement_detail(placement)
        placements.append(placement)
        expected[feature, tier] += accepted
    if remaining or sum(expected.values()) != claimed:
        raise ValueError(f"Incomplete source census for {rid}")

    # Verify the early formats against the same registered physical inputs as new batches.
    path = artifact_path("annotations", interval_sha)
    members = (path, ref.sequence_manifest_path)
    registered = [
        db.execute("SELECT sha256,hub_url FROM detail_assets WHERE path=?", (k,)).fetchone()
        for k in members
    ]
    if any(
        row is None or not row[1] or row[0] != digest
        for row, digest in zip(registered, (interval_sha, ref.sequence_manifest_sha256))
    ):
        raise ValueError(f"Missing or conflicting output pins for {rid}")
    with _verified_artifact(
        db, root, ref.sequence_manifest_path, ref.sequence_manifest_sha256, "sequences"
    ) as stream:
        if not pq.ParquetFile(stream).metadata.num_rows:
            raise ValueError(f"Empty sequence dictionary for {rid}")
    observed = Counter()
    with _verified_artifact(db, root, path, interval_sha, "annotations") as stream:
        physical = pq.ParquetFile(stream)
        for batch in physical.iter_batches(
            columns=["ncbi_taxid", "assembly_id", "release_id", "feature_id", "tier_id"]
        ):
            for t, assembly, release, feature, tier in zip(*(c.to_pylist() for c in batch.columns)):
                if (t, assembly, release) != (taxid, ref.assembly_id, rid):
                    raise ValueError(f"Wrong species, assembly, or provider in {path}")
                observed[feature, tier] += 1
        files = [
            AnnotationFile(path, n, taxid, ref.assembly_id, interval_sha, physical.metadata.row_group(n).num_rows)
            for n in range(physical.num_row_groups)
        ]
    if observed != expected:
        raise ValueError(f"Physical readback disagrees with source counts for {rid}")
    return Batch([ref], files, placements)


def _equivalent_sequence_dictionary(db, root, first, second):
    """Prefer the richer of two checked manifests with identical molecules."""
    from annotations.reference_windows import nonprimary_sequences

    columns = ["sequence", "length", "upper_case_sequence_sha256", "assembly_role"]

    def records(reference):
        with _verified_artifact(db, root, reference.sequence_manifest_path,
                                reference.sequence_manifest_sha256, "sequences") as stream:
            file = pq.ParquetFile(stream)
            rows = file.read(columns=columns).to_pylist()
            units = None
            if "assembly_unit" in file.schema_arrow.names:
                units = dict(zip(
                    (row["sequence"] for row in rows),
                    file.read(columns=["assembly_unit"])["assembly_unit"].to_pylist(),
                    strict=True,
                ))
            excluded = nonprimary_sequences(file)
        by_name = {row["sequence"]: row for row in rows}
        if not by_name or len(rows) != len(by_name):
            raise ValueError(f"Empty or duplicate sequence dictionary for {reference.ncbi_taxid}")
        return by_name, units, excluded

    left, left_units, left_excluded = records(first)
    right, right_units, right_excluded = records(second)
    if left != right:
        return None
    if (left_units is None) != (right_units is None):
        richer, units, old_excluded, new_excluded = (
            (first, left_units, right_excluded, left_excluded)
            if left_units is not None
            else (second, right_units, left_excluded, right_excluded)
        )
        # Legacy dictionaries can lack the unit that identifies an organelle.
        # The release readback checks every interval against the richer dictionary.
        if not old_excluded <= new_excluded or any(
            (units[sequence] or "").lower() != "non-nuclear"
            for sequence in new_excluded - old_excluded
        ):
            return None
        return richer
    if left_excluded != right_excluded or left_units != right_units:
        return None
    return min((first, second), key=lambda row: row.sequence_manifest_sha256)


def combine_batches(batches, *, db=None, project_root=None):
    """Union manifests, accepting identical sequence dictionaries serialized differently."""
    refs, groups, placements = {}, {}, {}

    def keep(rows, key, item):
        if rows.setdefault(key, item) != item:
            raise ValueError(f"Conflicting reference-release inputs for {key}")

    for batch in batches:
        for ref in batch.references:
            previous = refs.setdefault(ref.ncbi_taxid, ref)
            if previous == ref:
                continue
            if (
                db is None or project_root is None
                or (previous.assembly_id, previous.fasta_url, previous.fasta_sha256)
                != (ref.assembly_id, ref.fasta_url, ref.fasta_sha256)
            ):
                raise ValueError(f"Conflicting reference-release inputs for {ref.ncbi_taxid}")
            preferred = _equivalent_sequence_dictionary(db, project_root, previous, ref)
            if preferred is None:
                raise ValueError(f"Conflicting reference-release inputs for {ref.ncbi_taxid}")
            refs[ref.ncbi_taxid] = preferred
        for group in batch.files:
            keep(groups, (group.path, group.row_group), group)
        for result in batch.placements:
            keep(placements, result.evidence_id, result)
    return Batch(list(refs.values()), list(groups.values()), list(placements.values()))
