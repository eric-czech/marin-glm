"""Coverage is a species union. Window intersections are reference-local."""

import unittest
from scripts import project
from scripts.annotations.intervals import counts, rows_table


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = project.connect()
        cls.atlas = project.atlas(cls.db)
        cls.by = {s["tax"]: s for s in cls.atlas["species"].values()}

    def test_tile_union_and_other(self):
        data = rows_table(
            [
                ("a", 8192, 0, "cds", a, b, s, k)
                for a, b, s, k in [
                    (2047, 2050, "+", "C.review"),
                    (2047, 2050, "+", "C.review"),
                    (2048, 2050, "-", "C.review"),
                    (4090, 4100, "+", "P.model"),
                    (7050, 7051, "+", "O.short"),
                ]
            ]
        )
        d = counts(data)["cds"]
        self.assertEqual(d["C"]["n"], 2)
        self.assertEqual(d["overlap"], [1, 1, 1])
        self.assertNotIn("t", d["O"])

    def test_species_union_and_preference(self):
        for t, f, c, p, o in self.db.execute("select * from annotation_coverage"):
            items = self.by[t]["features"][f]
            cats = {e["cat"] for e in items}
            self.assertEqual([c, p, o], [x in cats for x in ("Curated", "Predicted", "Other")])
            self.assertEqual(items[0]["cat"], "Curated" if c else "Predicted" if p else "Other")
            self.assertTrue(all(e["why"] and e["rule"] in e["why"] for e in items))
            for e in items:
                if e["cat"] == "Other":
                    self.assertNotIn("t", e)
                if e["provider"] == "Carbon-A":
                    self.assertNotEqual(e["cat"], "Curated")
                if e["provider"] == "TOGA":
                    self.assertTrue(e["transfer"])

    def test_named_counted_training_references(self):
        for s in self.by.values():
            for f, links in s.get("near", {}).items():
                if f == "Genome":
                    continue
                for x in links:
                    if "donor" not in x:
                        continue
                    donor = self.by[x["donor"]]
                    self.assertFalse(donor.get("owner"))
                    self.assertTrue(
                        any(
                            e["assembly"]
                            and e.get("t", 0) > 0
                            and (e["cat"] == "Curated" or x["k"] == "Usable" and e["cat"] == "Predicted")
                            for e in donor["features"][f]
                        )
                    )

    def test_cross_provider_overlap(self):
        cross = 0
        for t, s in self.by.items():
            for f, groups in s.get("cross", {}).items():
                for g in groups:
                    cross += 1
                    entries = [
                        e for e in s["features"][f] if e["release"] in g["releases"] and e["cat"] != "Other"
                    ]
                    self.assertEqual({e["assembly"] for e in entries}, {g["assembly"]})
                    self.assertEqual({e["release"] for e in entries}, set(g["releases"]))
                    c, b, p = g["mix"]
                    for e in entries:
                        self.assertLessEqual(e["t"], b + (c if e["cat"] == "Curated" else p))
        self.assertGreater(cross, 0)

    def test_dolphin_host_mismatch(self):
        for f in ("promoter", "enhancer"):
            got = [e for e in self.by[9739]["features"][f] if e["provider"] == "Villar liver atlas"]
            self.assertTrue(got)
            self.assertTrue(all(e["cat"] == "Other" and e["rule"] == "O.dolphin" for e in got))

    def test_curated_specialist_evidence(self):
        for t, f, p in [
            (4530, "cds", "RAP-DB"),
            (10090, "trna", "Pol III atlas"),
            (9913, "promoter", "BovReg"),
            (3702, "intron", "AtRTD"),
            (2242, "5utr", "Halobacterium transcript map"),
            (4896, "cds", "PomBase"),
        ]:
            self.assertTrue(
                any(
                    e["provider"] == p and e["cat"] == "Curated" and e.get("t", 0) > 0
                    for e in self.by[t]["features"][f]
                ),
                (t, f, p),
            )

    def test_intron_artifacts_are_excluded_per_feature(self):
        data = rows_table([
            ("a", 8192, 0, "cds", 10, 11, "+", "C.review"),
            ("a", 8192, 0, "intron", 11, 12, "+", "C.junction"),
            ("a", 8192, 0, "intron", 13, 18, "+", "P.model"),
            ("a", 8192, 0, "intron", 20, 22, "+", "O.mapping"),
            ("a", 8192, 0, "intron", 4096, 4146, "+", "C.review"),
        ])
        stats = counts(data)
        self.assertEqual(stats["cds"]["C"]["n"], 1)
        self.assertEqual(stats["intron"]["O"]["why"], {"O.microgap": 2, "O.mapping": 1})
        self.assertEqual(stats["intron"]["C"]["t"], 1)
        self.assertNotIn("P", stats["intron"])
        self.assertTrue(all(e["cat"] == "Other" for e in self.by[5661]["features"]["intron"]))

    def test_sparse_enhancers_use_verified_reference_lengths(self):
        for tax in (9685, 8364, 176946):
            (e,) = [e for e in self.by[tax]["features"]["enhancer"] if e["provider"] == "VISTA"]
            self.assertEqual((e["n"], e["t"], e["full"]), (1, 1, 1))
            self.assertFalse(e.get("bound", False))
            self.assertTrue(e["inputs"])
        (tomato,) = [e for e in self.by[4081]["features"]["enhancer"] if e["provider"] == "Plant STARR-seq"]
        self.assertIn("M82", tomato["assembly"])
