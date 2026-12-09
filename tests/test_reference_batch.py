import copy
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_batch import (
    _placements,
    combine_batches,
    load_reconciled_batch,
)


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
            CREATE TABLE releases(id,ncbi_taxid,assembly_id,url,sha256,provenance);
            CREATE TABLE detail_assets(release_id,sha256,path);
            CREATE TABLE annotation_evidence(id,release_id,feature_id,tier_id,regions);
            INSERT INTO annotation_evidence VALUES (41,'original','cds',2,8);
        """)
        digest = "a" * 64
        self.db.execute(
            "INSERT INTO releases VALUES('original',3,'alias','url',?,'{}')", (digest,)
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

    def test_unverified_alias_and_coordinates_on_wrong_reference(self):
        self.inputs["files"][0]["assembly_id"] = "GCF_9.1"
        with self.assertRaisesRegex(ValueError, "target assembly"):
            self.load()
        self.release["provider_assembly_table"]["row"]["NCBI accession / source"] = (
            "GCF_3.1"
        )
        with self.assertRaisesRegex(ValueError, "crosswalk"):
            self.load()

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
            "insert into detail_assets values(?,?,?)",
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
            "insert into detail_assets values(?,?,?)",
            (
                "original",
                digest,
                "data/support/local/evidence/provider/original.parquet",
            ),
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
