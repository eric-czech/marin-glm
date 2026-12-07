"""Checks for assembly choice independently of any site filters or holdout metadata."""

import gzip
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_choice import (
    Evidence,
    Identity,
    add_report_pairs,
    census,
    choose,
    measured_direct_coverage,
    read_choices,
    write_choices,
)


def ev(*rows):
    result = Evidence()
    for f, k, n, w in rows:
        result.add(f, k, n, w)
    return result


class ReferenceChoiceTests(unittest.TestCase):
    def setUp(self):
        self.volume = ev(("cds", 3, 50_000, 5_000))
        self.strong = ev(("cds", 1, 150, 100))
        self.id = Identity()

    def pick(self, values, eligible=None):
        return choose(
            "volume", values, values if eligible is None else eligible, self.id
        )[0]

    def test_same_comparison_both_directions(self):
        self.assertEqual(
            self.pick({"volume": self.volume, "strong": self.strong}), "strong"
        )
        # Only one strong locus; several small sources cannot collectively manufacture breadth.
        thin = ev(("cds", 1, 1, 1), ("cds", 2, 64, 64), ("cds", 2, 64, 64))
        self.assertEqual(self.pick({"volume": self.volume, "thin": thin}), "volume")
        self.assertEqual(
            self.pick({"volume": self.volume, "strong": self.strong}, {"volume"}),
            "volume",
        )

    def test_unavailable_target_cannot_win_even_with_more_evidence(self):
        builds = {"volume": self.strong, "other": self.volume}
        self.assertEqual(self.pick(builds, {"other"}), "other")
        self.assertIsNone(self.pick(builds, set()))
        self.assertEqual(self.pick({"volume": self.strong}, {"other"}), "other")

    def test_explicitly_measured_coverage_has_priority_over_molecule_overlap(self):
        builds = {"volume": self.volume, "strong": self.strong}
        self.id.share("volume", "strong")
        for measured, expected in [(True, "volume"), (False, "strong")]:
            actual, _ = choose(
                "volume", builds, builds, self.id, measured_direct={"volume": measured}
            )
            self.assertEqual(actual, expected)

    def test_dense_rna_and_fragmented_genes_count(self):
        for evidence in [ev(("trna", 2, 120, 22)), ev(("cds", 2, 6000, 1700))]:
            self.assertEqual(
                self.pick({"volume": self.volume, "strong": evidence}), "strong"
            )
            self.assertEqual(
                self.pick({"volume": evidence, "strong": self.strong}), "volume"
            )

    def test_complete_identity_keeps_volume_partial_identity_does_not_count_as_complete(
        self,
    ):
        builds = {"volume": self.volume, "strong": self.strong}
        self.id.share("volume", "strong")
        choice, reason = choose("volume", builds, builds, self.id)
        self.assertEqual(choice, "volume")
        self.assertIn("undetermined", reason)
        self.assertEqual(self.id.destinations("strong"), {"strong"})
        self.id.add("strong", "volume")
        self.assertEqual(
            choose("volume", builds, builds, self.id)[1],
            "substantial evidence already direct",
        )

    def test_three_source_builds_need_actual_identity(self):
        builds = {"volume": self.volume, "strong": self.strong, "third": self.volume}
        self.assertEqual(self.pick(builds), "volume")
        self.id.add("strong", "third")  # third may still have extra molecules
        # The third label would also contain the strong evidence, but is not an
        # available reference. Its source coordinates still have to be carried.
        self.assertEqual(self.pick(builds, {"volume", "strong"}), "volume")
        self.id.add("third", "strong")
        self.assertEqual(self.pick(builds), "strong")
        self.assertEqual(self.pick(dict(reversed(list(builds.items())))), "strong")

    def test_ncbi_report_requires_every_primary_molecule_and_handles_multi_digit_versions(
        self,
    ):
        gca, gcf = "GCA_000000001.11", "GCF_000000001.10"
        header = "# Sequence-Name\tGenBank-Accn\tRelationship\tRefSeq-Accn\tAssembly-Unit\tSequence-Length\n"
        shared = "chr1\tAB123.1\t=\tNC_123.1\tPrimary Assembly\t17\n"
        extra = "scaffold\tAB555.1\t<>\tna\tPrimary Assembly\t43\n"
        organelle = "mito\tMT456.1\t<>\tNC_456.1\tnon-nuclear\t12\n"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / (gca + ".txt")).write_text(
                f"# RefSeq assembly accession: {gcf}\n"
                + header
                + shared
                + extra
                + organelle
            )
            (p / (gcf + ".txt")).write_text(
                f"# GenBank assembly accession: {gca}\n" + header + shared + organelle
            )
            add_report_pairs(self.id, p)
            self.assertIn(gca, self.id.destinations(gcf))
            self.assertNotIn(gcf, self.id.destinations(gca))

    def test_unequal_build_names_do_not_imply_identity(self):
        first = "GCA_000000001.1"
        second = "GCF_000000001.1"
        self.assertEqual(self.id.destinations(first), {first})
        self.assertEqual(self.id.destinations(second), {second})

    def test_census_requires_no_species_roles(self):
        db = sqlite3.connect(":memory:")
        db.executescript("""
            CREATE TABLE releases(id TEXT, assembly_id TEXT);
            CREATE TABLE annotation_evidence(ncbi_taxid INTEGER, release_id TEXT,
                feature_id TEXT, tier_id INTEGER, regions INTEGER,
                through_regions INTEGER, through_windows INTEGER);
            INSERT INTO releases VALUES('r','pinned');
            INSERT INTO annotation_evidence VALUES(100,'r','cds',2,151,151,102),
                (501,'r','cds',4,2000,2000,2000);
        """)
        data = census(db)
        self.assertEqual(set(data), {100})
        self.assertEqual(data[100]["pinned"].broad, {"cds": 2})

    def test_direct_assignment_requires_a_matching_file_and_a_positive_lower_bound(
        self,
    ):
        db = sqlite3.connect(":memory:")
        db.executescript("""
            CREATE TABLE releases(id TEXT, assembly_id TEXT, url TEXT, sha256 TEXT);
            CREATE TABLE annotation_evidence(ncbi_taxid INTEGER, release_id TEXT,
                feature_id TEXT, tier_id INTEGER, regions INTEGER, through_regions INTEGER);
            INSERT INTO releases VALUES('r','source','url','digest');
            INSERT INTO annotation_evidence VALUES(1,'r','cds',2,1,150);
        """)
        receipt = {
            "ncbi_taxid": 1,
            "source": "source",
            "target": "volume",
            "release": "r",
            "url": "url",
            "source_sha256": "digest",
            "cds_through_t2": 150,
            "raw_cds": 200,
            "raw_cds_not_verified_on_target": 50,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "measurements.json"
            path.write_text(json.dumps([receipt]))
            self.assertEqual(measured_direct_coverage(db, path)[1], {"volume": True})
            for change in [
                {"raw_cds_not_verified_on_target": 51},
                {"source_sha256": "other"},
            ]:
                path.write_text(json.dumps([receipt | change]))
                with self.assertRaises(ValueError):
                    measured_direct_coverage(db, path)

    def test_build_input_is_deterministic_and_rejects_ambiguous_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / "a.gz", Path(tmp) / "b.gz"
            write_choices(first, {100: "A", 2: "B"})
            write_choices(second, {2: "B", 100: "A"})
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(read_choices(second), {2: "B", 100: "A"})
            second.write_bytes(gzip.compress(b"ncbi_taxid\tassembly_id\n2\tA\n2\tB\n"))
            with self.assertRaisesRegex(ValueError, "Invalid primary choice"):
                read_choices(second)


if __name__ == "__main__":
    unittest.main()
