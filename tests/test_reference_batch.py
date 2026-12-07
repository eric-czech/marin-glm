import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_batch import _placements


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
