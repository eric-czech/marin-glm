"""Exhaustive public coverage checks across the generated catalogue and report."""
from collections import defaultdict
import json
from pathlib import Path
import re
import unittest

from site_payload import payload


ROOT = Path(__file__).resolve().parents[1]


class CoverageParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage = payload("catalogue")["coverage"]
        cls.atlas = payload("annotation-evidence")
        cls.report = json.loads(re.search(
            r'<script id="data" type="application/json">(.*?)</script>',
            (ROOT / "reports/evo-evaluation-coverage.html").read_text(), re.S
        )[1])

    def test_all_report_public_assignments_match_the_evaluations_cells(self):
        report = self.report
        eligible = {(c["row"], c["col"]): c for c in report["cells"]}
        expected = defaultdict(set)
        for task in self.coverage["tasks"]:
            for m in task["mappings"]:
                for feature, origins in m["genomic"].items():
                    cell = (m["projectRow"], feature)
                    if cell not in eligible:
                        continue
                    for eid in set(m["collections"]) - {"evo-original", "evo1-original"}:
                        expected[cell].add((task["id"], eid, m["population"] or m["allSpeciesRow"]))
        actual = defaultdict(set)
        for cell in report["cells"]:
            self.assertTrue(cell["e"] or cell.get("d"), cell)
            key = (cell["row"], cell["col"])
            for owner, records in cell["p"].items():
                self.assertEqual(set(records), set(cell["mapped"][owner]))
                for t, detail in cell["mapped"][owner].items():
                    for e, populations in detail["byCollection"].items():
                        actual[key].update((t, e, p) for p in populations)
        self.assertEqual(dict(expected), dict(actual))

    def test_derived_species_preserve_evaluation_classes_and_collections(self):
        selected = {t for t, s in self.atlas["species"].items() if s.get("selected")}
        primary = set(self.atlas["features"])
        expected = defaultdict(lambda: (set(), set()))
        for task in self.coverage["tasks"]:
            for m in task["mappings"]:
                taxid = str(m.get("speciesId"))
                if taxid in selected:
                    for feature, source in m["genomic"].items():
                        if feature in primary:
                            origins, collections = expected[task["id"], taxid, feature]
                            origins.update(source)
                            collections.update(m["collections"])
        actual = {(t["id"], species, f): (set(source), set(t["collections"][species][f]))
                  for t in self.atlas["planning"]["tasks"]
                  for species, classes in t["species"].items() for f, source in classes.items()}
        self.assertEqual(dict(expected), actual)

    def test_regulatory_and_ncrna_evaluations_respect_reported_scope(self):
        tasks = {t["id"]: t for t in self.coverage["tasks"]}
        planning = {t["id"]: t["species"] for t in self.atlas["planning"]["tasks"]}
        self.assertEqual(planning["trednet-silencer-mpra"], {"9606": {"silencer": ["silencer"]}})
        self.assertEqual(
            set(planning["enbed-function"]["9606"]), {"cds", "lncrna", "snrna", "snorna"}
        )
        self.assertEqual(planning["snobird-genomes"]["4896"], {"snorna": ["snorna"]})
        self.assertEqual(planning["rnu4-2-sge-variants"], {"9606": {"snrna": ["snrna"]}})
        self.assertEqual(planning["feelnc-shuffle"]["3702"], {"lncrna": ["lncrna"]})
        self.assertEqual(tasks["aido2-human-elements"]["mode"], 3)
        self.assertTrue({"snrna", "snorna"} <= set(planning["aido2-human-elements"]["9606"]))
        for task in ("parm-design", "chen-embryo-enhancers-design"):
            self.assertNotIn(task, planning)
            self.assertEqual([m["allSpeciesRow"] for m in tasks[task]["mappings"]], ["synthetic"])
        for task in ("mncr-rnacentral", "mncr-plants", "mncr-rfam", "you-liu-rna-sequence-classification"):
            self.assertNotIn(task, planning)
            self.assertTrue(all(m.get("speciesId") is None for m in tasks[task]["mappings"]))
        self.assertEqual(set(tasks["mncr-rfam"]["features"]), {"trna", "rrna", "snorna"})
        self.assertIn("10090", planning["trnascan-se2-mitochondrial-loci"])

    def test_splice_boundary_and_training_only_scope(self):
        tasks = {t["id"]: t for t in self.coverage["tasks"]}
        for end in ("donors", "acceptors"):
            task = tasks[f"nt-original-splice_sites_{end}"]
            frog = next(m for m in task["mappings"] if m.get("speciesId") == 8364)
            paramecium = next(m for m in task["mappings"] if m["name"] == "Paramecium tetraurelia")
            self.assertEqual(frog["projectRow"], "group-amphibians")
            self.assertEqual(frog["genomic"], {"intron": ["splice"]})
            self.assertFalse(paramecium["evaluated"])
            self.assertEqual(paramecium["genomic"], {})

    def test_curated_original_evo_claims_and_rows_survive_the_rebuild(self):
        seed = json.loads((ROOT / "data/support/research/catalog/evo-coverage-report.json").read_text())["data"]
        def evo_cells(d):
            return {(c["row"], c["col"]): c["e"] for c in d["cells"] if c["e"]}
        self.assertEqual(self.report["evo"], seed["evo"])
        self.assertEqual(evo_cells(self.report), evo_cells(seed))
        self.assertEqual({r["id"] for r in self.report["rows"]}, {r["id"] for r in seed["rows"]})
