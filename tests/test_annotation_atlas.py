"""The atlas and Evaluations matrix must cover the same populations."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AnnotationAtlasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = json.loads((ROOT / "data/annotation-atlas.json").read_text())
        catalogue = json.loads((ROOT / "data/site-data.json").read_text())
        cls.views = catalogue["coverage"]["presentation"]["views"]

    def test_group_paths_and_reference_species_match_evaluations(self):
        rows = {row["id"]: row for row in self.views["clade"]["rows"]}
        expected = {row["label"]: row["clade"] for row in self.views["allSpecies"]["rows"]
                    if row["kind"] == "species"}
        actual = {}
        seen_rows = []
        for group in self.atlas["groups"]:
            for row_id in group["rows"]:
                row = rows[row_id]
                seen_rows.append(row_id)
                for field, key in (("indexDivision", "division"), ("indexPath", "path")):
                    self.assertEqual(" / ".join(node["label"] for node in row[field]), group[key])
            for name in group["refs"]:
                row_id = self.atlas["species"][name]["row"]
                self.assertIn(row_id, group["rows"])
                self.assertNotIn(name, actual)
                actual[name] = row_id
        self.assertCountEqual(seen_rows, rows.keys())
        self.assertEqual(actual, expected)

    def test_each_species_contributes_at_most_once_per_feature(self):
        for group in self.atlas["groups"]:
            for i, feature in enumerate(self.atlas["features"]):
                primary = secondary = 0
                for name in group["refs"]:
                    evidence = self.atlas["species"][name]["features"].get(feature, [])
                    if any(record["s"] == "native" for record in evidence):
                        primary += 1
                    elif evidence:
                        secondary += 1
                self.assertEqual(group["counts"][i], primary, (group["division"], feature))
                self.assertEqual(group["secondary"][i], secondary, (group["division"], feature))
