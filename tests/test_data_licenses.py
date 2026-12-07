from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import project


class DataLicenseNotesTests(unittest.TestCase):
    def test_okra_policies_identify_the_exact_provider_releases(self):
        expected = {
            "0d8839d81685392307e1": ("Abelmoschus esculentus", "Aesculentus_1052_v1.1"),
            "9eb5436ec71cb04bd3c5": ("Abelmoschus ficulneus", "Aficulneus_1065_v1.1"),
            "7c28588d0697b88d01c1": ("Abelmoschus moschatus", "Amoschatus_1064_v1.1"),
            "287946c60152e71427f7": ("Abelmoschus tuberculatus", "Atuberculatus_1049_v1.0"),
        }
        with project.connect() as db:
            rows = db.execute("""
                SELECT r.id, s.scientific_name, r.version, r.provider_id, r.url,
                       l.policy_url, l.scope, l.terms, l.condition
                FROM detail_data_licenses l JOIN releases r ON r.id=l.release_id
                JOIN species s ON s.ncbi_taxid=r.ncbi_taxid
                WHERE s.scientific_name LIKE 'Abelmoschus %'
            """).fetchall()
        self.assertEqual({row[0]: (row[1], row[2]) for row in rows}, expected)
        self.assertEqual(len(rows), len(expected))
        for _, name, version, provider, url, policy, scope, terms, condition in rows:
            with self.subTest(version=version):
                self.assertEqual(provider, "Phytozome")
                feature_file = "gene_exons" if name == "Abelmoschus tuberculatus" else "gene"
                suffix = f".{feature_file}.gff3.gz"
                self.assertTrue(url.endswith(f"/{version}{suffix}"))
                self.assertEqual(policy, url.removesuffix(suffix) + ".DataReleasePolicy.html")
                self.assertIn(name, scope)
                self.assertIn("annotation", scope)
                self.assertIn("redistribution", terms)
                self.assertIn("publication", condition)

    def test_other_resource_uses_versioned_identifier(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript((ROOT / "data/schema.sql").read_text())
        add = """INSERT INTO detail_data_licenses
                 (release_id,resource_uri,scope,terms,policy_url) VALUES (?,?,'Scope','Terms','Policy')"""
        uri = "https://example.org/evaluation-releases/v2"
        db.execute(add, (None, uri))
        for key, identifier in ((None, None), (None, "  "), ("unknown", None),
                                ("unknown", uri), (None, uri)):
            with self.subTest(key=key, identifier=identifier), self.assertRaises(sqlite3.IntegrityError):
                db.execute(add, (key, identifier))


if __name__ == "__main__":
    unittest.main()
