from contextlib import nullcontext
import copy
import hashlib
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from reference_catalog import PrimaryAssembly
from annotations.reference_batch import (
    _check_independent_projection,
    _placements,
    combine_batches,
    load_reconciled_batch,
)


class IndependentProjection(unittest.TestCase):
    def test_same_counts_cannot_replace_an_independently_verified_file(self):
        release = {
            "release_id": "original", "accepted": 3, "source_eligible_parts": 5,
            "independent_coordinate_checks": {
                "release_id": "original", "accepted": 3, "eligible": 5, "lost": 2,
                "artifacts": {"intervals.parquet": "accepted", "loss.parquet": "omitted"},
            },
        }
        _check_independent_projection(release, {"accepted"}, {"omitted"})
        for accepted, omitted in [({"changed"}, {"omitted"}), ({"accepted"}, {"changed"})]:
            with self.subTest(accepted=accepted, omitted=omitted):
                with self.assertRaisesRegex(ValueError, "readback differs from the staged files"):
                    _check_independent_projection(release, accepted, omitted)


class NativePlacements(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE releases(id,ncbi_taxid,assembly_id,provider_id,url,sha256);
            CREATE TABLE annotation_evidence(id,release_id,feature_id,tier_id,regions);
            INSERT INTO annotation_evidence VALUES (41,'a','cds',2,8),(42,'a','cds',4,1);
        """)
        self.digest = "c" * 64
        self.url = "https://example.org/species.gff3.gz"
        self.db.execute(
            "INSERT INTO releases VALUES('a',3,'GCF_123.1','Example',?,?)",
            (self.url, self.digest),
        )
        self.record = {
            "release_id": "a",
            "ncbi_taxid": 3,
            "assembly_id": "GCF_123.1",
            "provider": "Example",
            "source_annotation": {
                "url": self.url,
                "compressed_file_sha256": self.digest,
            },
            "evidence_by_feature_and_tier": [
                self.group(41, 2, 8, 10),
                self.group(42, 4, 1, 2),
            ],
            "original_part_assertions": 12,
            "usable_part_assertions": 10,
            "omitted_source_tier4": 2,
            "omitted_during_placement": 0,
        }

    @staticmethod
    def group(key, tier, nregions, nparts):
        return {
            "source_evidence_id": key,
            "feature_id": "cds",
            "tier_id": tier,
            "distinct_source_regions": nregions,
            "decisions": [
                {
                    "source_part_assertions": nparts,
                    "accepted_part_assertions": nparts if tier <= 3 else 0,
                    "excluded_original_t4_parts": 0 if tier <= 3 else nparts,
                    "unplaced_positive_parts": 0,
                }
            ],
        }

    def test_original_exclusions_do_not_become_mapping_losses(self):
        (p,) = _placements(self.db, self.record)
        self.assertEqual(
            (p.evidence_id, p.accepted, p.source_parts, p.source_sha256, p.dropped),
            (41, 10, 10, self.digest, {}),
        )

    def test_out_of_bounds_t4_can_have_zero_valid_regions(self):
        self.db.execute("UPDATE annotation_evidence SET regions=0 WHERE id=42")
        self.record["evidence_by_feature_and_tier"][1]["distinct_source_regions"] = 0
        (placement,) = _placements(self.db, self.record)
        self.assertEqual((placement.evidence_id, placement.accepted), (41, 10))
        self.record["evidence_by_feature_and_tier"].pop()
        self.record.update(original_part_assertions=10, omitted_source_tier4=0)
        self.assertEqual(_placements(self.db, self.record), [placement])

    def test_missing_and_changed_source_are_rejected(self):
        self.record["evidence_by_feature_and_tier"].pop()
        with self.assertRaisesRegex(ValueError, "Missing evidence"):
            _placements(self.db, self.record)
        self.record["assembly_id"] = "GCF_123.2"
        with self.assertRaisesRegex(ValueError, "Native source identity"):
            _placements(self.db, self.record)

    def test_source_loss_requires_an_explicit_reason(self):
        d = self.record["evidence_by_feature_and_tier"][0]["decisions"][0]
        d.update(accepted_part_assertions=9, unplaced_positive_parts=1)
        with self.assertRaisesRegex(ValueError, "unexplained coordinate losses"):
            _placements(self.db, self.record)

    def test_same_accession_with_a_source_only_molecule(self):
        group = self.record["evidence_by_feature_and_tier"][0]
        group["decisions"][0].update(
            accepted_part_assertions=9, unplaced_positive_parts=1
        )
        self.record.update(
            usable_part_assertions=9, omitted_during_placement=1, loss_file="receipt"
        )
        group.update(
            loss_reasons={"ambiguous reverse placement": 1}, loss_file="receipt"
        )
        (p,) = _placements(self.db, self.record)
        self.assertEqual(
            (p.source_parts, p.accepted, p.dropped, p.loss_file),
            (10, 9, {"ambiguous reverse placement": 1}, "receipt"),
        )
        group["loss_file"] = "some-other-file"
        with self.assertRaisesRegex(ValueError, "loss file disagrees"):
            _placements(self.db, self.record)


class ReconciledInputs(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE releases(id,ncbi_taxid,assembly_id,url,sha256,provenance,provider_id);
            CREATE TABLE detail_assets(release_id,sha256,path,hub_url);
            CREATE TABLE annotation_evidence(id,release_id,feature_id,tier_id,regions);
            INSERT INTO annotation_evidence VALUES (41,'original','cds',2,8);
        """)
        digest = "a" * 64
        self.db.execute(
            "INSERT INTO releases VALUES('original',3,'alias','url',?,'{}','Example')", (digest,)
        )
        self.group = {
            "id": 41,
            "accepted": 10,
            "eligible_parts": 10,
            "feature_id": "cds",
            "tier_id": 2,
        }
        self.release = {
            "release_id": "original",
            "ncbi_taxid": 3,
            "source_assembly_alias": "alias",
            "source_assembly_id": "GCF_1.1",
            "assembly_id": "GCF_2.1",
            "source_url": "url",
            "source_sha256": digest,
            "source_eligible_parts": 10,
            "accepted": 10,
            "evidence": [self.group],
            "provider_assembly_table": {
                "row": {"Assembly name": "alias", "NCBI accession / source": "GCF_1.1"}
            },
        }
        self.inputs = {
            "references": [],
            "files": [
                {
                    "path": "file",
                    "row_group": 0,
                    "ncbi_taxid": 3,
                    "assembly_id": "GCF_2.1",
                    "sha256": "b" * 64,
                    "intervals": 10,
                }
            ],
            "placements": [
                {
                    "evidence_id": 41,
                    "accepted": 10,
                    "source_parts": 10,
                    "source_sha256": digest,
                    "dropped": {},
                }
            ],
        }

    def load(self):
        with patch(
            "annotations.reference_batch._read_manifest",
            side_effect=[{"stage_inputs": self.inputs}, {"releases": [self.release]}],
        ):
            return load_reconciled_batch(self.db, ".", "private", summary_name="public")

    def test_reference_alias_and_duplicate_batches(self):
        batch = self.load()
        self.assertEqual(combine_batches([batch, batch]), batch)
        other = copy.deepcopy(batch)
        other.files[0] = other.files[0]._replace(intervals=11)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            combine_batches([batch, other])

    def test_equivalent_reference_dictionaries_can_have_different_parquet_bytes(self):
        batch = self.load()
        rows = [
            {"sequence": name, "length": length, "upper_case_sequence_sha256": "a" * 64,
             "assembly_role": "assembled-molecule", "assembly_unit": "Primary Assembly"}
            for name, length in (("contig1", 12), ("contig2", 18))
        ]
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            folder = root / "data/support/local/references/sequences"
            folder.mkdir(parents=True)

            def reference(records, compression):
                path = folder / "candidate.parquet"
                pq.write_table(pa.Table.from_pylist(records), path, compression=compression)
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                stored = path.with_name(f"{digest}.parquet")
                path.rename(stored)
                return PrimaryAssembly(
                    3, "GCF_9.1", "https://example.org/genome.fna.gz", "a" * 64,
                    stored.relative_to(root).as_posix(), digest,
                )

            first = reference(rows, "zstd")
            reordered = reference(list(reversed(rows)), "snappy")
            different = reference([dict(rows[0], length=13), rows[1]], "zstd")
            legacy_rows = [{key: value for key, value in row.items() if key != "assembly_unit"}
                           for row in rows]
            legacy = reference(legacy_rows, "zstd")
            alternate = reference([dict(rows[0], assembly_unit="ALT_REF_LOCI_1"), rows[1]], "zstd")
            other_unit = reference([dict(rows[0], assembly_unit="Other"), rows[1]], "zstd")
            non_nuclear = reference([dict(rows[0], assembly_unit="non-nuclear"), rows[1]], "zstd")
            a = batch._replace(references=[first])
            b = batch._replace(references=[reordered])
            c = batch._replace(references=[different])
            expected = min((first, reordered), key=lambda row: row.sequence_manifest_sha256)
            options = dict(db=self.db, project_root=root)
            with patch("hub_store.staged_file", side_effect=lambda db, root, path: nullcontext(root / path)):
                self.assertEqual(combine_batches([a, b], **options).references, [expected])
                self.assertEqual(combine_batches([b, a], **options).references, [expected])
                older = batch._replace(references=[legacy])
                self.assertEqual(combine_batches([older, a], **options).references, [first])
                self.assertEqual(combine_batches([a, older], **options).references, [first])
                complete = batch._replace(references=[non_nuclear])
                self.assertEqual(combine_batches([older, complete], **options).references, [non_nuclear])
                self.assertEqual(combine_batches([complete, older], **options).references, [non_nuclear])
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    combine_batches([a, complete], **options)
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    combine_batches([older, batch._replace(references=[alternate])], **options)
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    combine_batches([a, batch._replace(references=[other_unit])], **options)
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    combine_batches([a, c], **options)
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    combine_batches([a, b._replace(references=[reordered._replace(fasta_sha256="b" * 64)])], **options)

    def test_unverified_alias_and_coordinates_on_wrong_reference(self):
        self.inputs["files"][0]["assembly_id"] = "GCF_9.1"
        with self.assertRaisesRegex(ValueError, "target assembly"):
            self.load()
        self.release["provider_assembly_table"]["row"]["NCBI accession / source"] = (
            "GCF_3.1"
        )
        with self.assertRaisesRegex(ValueError, "crosswalk"):
            self.load()

    def test_paired_toga_coordinate_source_retains_published_catalog_assembly(self):
        published, original = "GCF_123.1", "GCA_123.2"
        self.db.execute(
            "UPDATE releases SET assembly_id=?,provider_id='TOGA',provenance=?",
            (published, json.dumps({"assembly_alias": "provider-alias"})),
        )
        self.release.pop("provider_assembly_table")
        self.release.update(source_assembly_alias=published, source_assembly_id=original)
        proof = {
            "release_id": "original",
            "ncbi_taxid": 3,
            "source_annotation_sha256": "a" * 64,
            "provider_overview": {
                "row": {"Assembly name": "provider-alias", "NCBI accession / source": published,
                        "Species Taxonomy ID": "3"},
                "sha256": "c" * 64,
            },
            "source_dictionary_sha256": "d" * 64,
            "assemblies": {
                own: {"paired_accession": other, "ncbi_taxid": 3,
                      "fasta_sha256": "e" * 64, "assembly_report_sha256": "f" * 64}
                for own, other in ((published, original), (original, published))
            },
        }
        self.release["source_metadata"] = {"provider": "TOGA", "ncbi_paired_coordinate_source": proof}
        self.group.update(eligible_parts=11)
        self.release.update(source_eligible_parts=11)
        self.inputs["placements"][0].update(source_parts=11, dropped={"ambiguous reverse placement": 1},
                                             loss_file="loss")
        summary_name = f"reconciliation/{'b' * 64}.json"
        with patch(
            "annotations.reference_batch._read_manifest",
            side_effect=[{"stage_inputs": self.inputs}, {"releases": [self.release]}],
        ):
            batch = load_reconciled_batch(self.db, ".", "private", summary_name=summary_name)
        self.assertEqual(batch.placements[0].loss_assembly_proof, summary_name)
        proof["provider_overview"]["row"]["NCBI accession / source"] = original
        with self.assertRaisesRegex(ValueError, "crosswalk"):
            self.load()
        proof["provider_overview"]["row"]["NCBI accession / source"] = published
        proof["provider_overview"]["row"]["Assembly name"] = "invented-alias"
        with self.assertRaisesRegex(ValueError, "original TOGA"):
            self.load()

    def test_rfam_coordinate_proof_retains_original_membership_and_assembly(self):
        published, coordinate = "GCA_123.1", "GCA_123.2"
        self.db.execute(
            "UPDATE releases SET assembly_id=?, provider_id='Rfam', provenance=?",
            (published, json.dumps({"genomes": ["UP000000001"]})),
        )
        self.release.pop("provider_assembly_table")
        self.release.update(provider="Rfam", source_assembly_id=coordinate,
                            source_assembly_alias=published)
        proof = {
            "release_id": "original", "ncbi_taxid": 3, "upid": "UP000000001",
            "archive_sha256": "a" * 64, "provider_assembly": published,
            "verified_coordinate_assembly": coordinate, "membership_sha256": "b" * 64,
            "source_dna_proof_sha256": "c" * 64, "source_assembly_report_sha256": "d" * 64,
            "source_dictionary_sha256": "e" * 64, "source_dictionary": f"sequences/{'e' * 64}.parquet",
        }
        self.release["source_metadata"] = {"rfam_coordinate_source": proof}
        self.group.update(eligible_parts=11)
        self.release.update(source_eligible_parts=11)
        self.inputs["placements"][0].update(source_parts=11, dropped={"unaligned": 1}, loss_file="loss")
        summary_name = f"reconciliation/{'f' * 64}.json"
        with (
            patch("annotations.reference_batch._verified_artifact", return_value=nullcontext(None)) as artifact,
            patch("annotations.reference_batch._read_manifest",
                  side_effect=[{"stage_inputs": self.inputs}, {"releases": [self.release]}]),
        ):
            batch = load_reconciled_batch(self.db, ".", "private", summary_name=summary_name)
            self.assertEqual(batch.placements[0].loss_assembly_proof, summary_name)
            artifact.assert_called_once_with(
                self.db, Path.cwd(), f"data/support/local/references/{proof['source_dictionary']}", "e" * 64, "sequences"
            )
        proof["upid"] = "UP000000002"
        with self.assertRaisesRegex(ValueError, "original Rfam membership"):
            self.load()
        proof["upid"] = "UP000000001"
        proof["verified_coordinate_assembly"] = "GCA_124.2"
        with self.assertRaisesRegex(ValueError, "Original Rfam coordinate proof"):
            self.load()

    def test_distinct_rfam_assemblies_require_matching_records_from_same_archive(self):
        published, coordinate = "GCA_123.1", "GCF_980.2"
        archive, report, matching, dictionary = "a" * 64, "b" * 64, "c" * 64, "d" * 64
        original_membership = {"genomes": ["UP000000001"]}
        witness = {"inputs": {"https://example.org/report.txt": report}}
        self.db.execute("UPDATE releases SET assembly_id=?, provider_id='Rfam', provenance=?",
                        (published, json.dumps(original_membership)))
        self.db.execute("INSERT INTO releases VALUES('witness',3,?,'url',?,?,'Rfam')",
                        (coordinate, archive, json.dumps(witness)))
        self.release.pop("provider_assembly_table")
        self.release.update(provider="Rfam", source_assembly_id=coordinate,
                            source_assembly_alias=published)
        proof = {
            "release_id": "original", "ncbi_taxid": 3, "upid": "UP000000001",
            "archive_sha256": archive, "provider_assembly": published,
            "verified_coordinate_assembly": coordinate, "membership_sha256": "e" * 64,
            "source_dna_proof_sha256": "f" * 64, "source_assembly_report_sha256": report,
            "source_dictionary_sha256": dictionary, "source_dictionary": f"sequences/{dictionary}.parquet",
            "matching_archive_release": "witness", "matching_records_proof_sha256": matching,
        }
        self.release["source_metadata"] = {"rfam_coordinate_source": proof}
        receipt = {
            "original_archive": archive, "original_rfam_release": "original",
            "matching_rfam_release": "witness", "published_source": published,
            "coordinate_source": coordinate, "chosen_assembly": "GCF_2.1",
            "exact_source_coordinate_records": 10, "exact_target_placements": 10,
            "exact_placement_losses": 0, "same_record_multiset_sha256": "1" * 64,
            "same_placement_multiset_sha256": "2" * 64,
            "original_source_replay_sha256": "3" * 64, "matching_source_replay_sha256": "4" * 64,
        }

        def load():
            with (
                patch("annotations.reference_batch._verified_artifact", return_value=nullcontext(None)),
                patch("annotations.reference_batch._read_manifest",
                      side_effect=[{"stage_inputs": self.inputs}, {"releases": [self.release]}, receipt]),
            ):
                return load_reconciled_batch(self.db, ".", "private", summary_name="public")

        self.assertEqual(load().placements[0].accepted, 10)
        receipt["exact_placement_losses"] = 1
        with self.assertRaisesRegex(ValueError, "Matching Rfam records"):
            load()
        receipt["exact_placement_losses"] = 0
        self.db.execute("UPDATE releases SET sha256=? WHERE id='witness'", ("5" * 64,))
        with self.assertRaisesRegex(ValueError, "Matching Rfam archive release"):
            load()

    def test_multifile_source_requires_its_own_registered_record_ledger(self):
        self.db.execute("update releases set sha256=NULL")
        digest = self.release["source_sha256"]
        files = {"https://provider.example/input.bed": "c" * 64}
        self.db.execute(
            "update releases set provenance=?", (json.dumps({"inputs": files}),)
        )
        self.release.update(
            source_sha256=None, ledger_sha256=digest, provider_input_files=files
        )
        self.db.executemany(
            "insert into detail_assets(release_id,sha256,path) values(?,?,?)",
            [
                ("elsewhere", digest, "data/support/local/evidence/another.parquet"),
                (
                    "original",
                    digest,
                    "data/support/local/references/annotations/output.parquet",
                ),
            ],
        )
        with self.assertRaisesRegex(ValueError, "unregistered record ledger"):
            self.load()
        self.db.execute(
            "insert into detail_assets(release_id,sha256,path) values(?,?,?)",
            (
                "original",
                digest,
                "data/support/local/evidence/provider/original.parquet",
            ),
        )
        self.assertEqual(self.load().placements[0].source_sha256, digest)
        source_path = f"data/support/local/references/source/{digest}.parquet"
        self.db.execute(
            "update detail_assets set path=? where path=?",
            (source_path, "data/support/local/evidence/provider/original.parquet"),
        )
        with self.assertRaisesRegex(ValueError, "unregistered record ledger"):
            self.load()
        self.db.execute(
            "update detail_assets set hub_url=? where path=?",
            ("https://storage.example/immutable-source", source_path),
        )
        self.assertEqual(self.load().placements[0].source_sha256, digest)
        self.release["provider_input_files"] = {}
        with self.assertRaisesRegex(ValueError, "Provider input files"):
            self.load()
        self.release["provider_input_files"] = files
        self.db.execute("update releases set sha256=?", ("f" * 64,))
        with self.assertRaisesRegex(ValueError, "Source identity"):
            self.load()

    def test_counts_do_not_substitute_for_source_identity(self):
        self.release["source_sha256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "Source identity"):
            self.load()
