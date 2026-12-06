"""Coverage is a species union. Window intersections are reference-local."""

import unittest
from scripts import project
from scripts.annotations.tier_counts import summarize
from scripts.annotations.intervals import counts, rows_table


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = project.connect()
        cls.atlas = project.atlas(cls.db)
        cls.by = {s["ncbi_taxid"]: s for s in cls.atlas["species"].values()}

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
        for t, f, best, counted, excluded in self.db.execute(
            "select * from annotation_coverage"
        ):
            if t not in self.by:
                self.assertIsNone(best)
                continue
            items = self.by[t]["features"][f]
            usable = [e for e in items if e["cat"] in ("T1", "T2", "T3")]

            def minimum(rows):
                return min((int(e["cat"][1:]) for e in rows), default=None)

            self.assertEqual(best, minimum(usable))
            self.assertEqual(counted, minimum(e for e in usable if e.get("t")))
            self.assertEqual(excluded, any(e["cat"] == "T4" for e in items))
            self.assertLessEqual({e["cat"] for e in items}, {"T1","T2","T3","T4"})
            if usable:
                self.assertEqual(items[0]["cat"], "T" + str(best))
            for e in items:
                self.assertIn(e["rule"], e["why"])
                if e["cat"] == "T4":
                    self.assertNotIn("t", e)
                if e["provider"] == "Carbon-A":
                    self.assertNotEqual(e["cat"], "T1")
                if e["provider"] == "TOGA":
                    self.assertTrue(e["transfer"])

    def test_cumulative_tiers(self):
        import pyarrow as pa

        data = pa.table(
            dict(
                sequence=["a", "a"],
                strand=["+", "+"],
                length=[8192] * 2,
                lower_bound=[0, 0],
                record_id=["a", "b"],
                feature=[["cds", "cds", "intron"], ["cds", "cds", "cds"]],
                start=[[1, 2050, 70], [2050, 4097, 6500]],
                end=[[70, 2090, 2050], [2090, 4200, 6600]],
                decision=[["A", "A", "B"], ["B", "B", "unknown"]],
            )
        )
        c = summarize(data, {"A": 1, "B": 2, "unknown": None})
        self.assertEqual(c["cds"]["2"]["through"], (3, 3, 0))
        self.assertEqual(c["cds"]["1"]["records"], 1)
        self.assertEqual(c["cds"]["2"]["t"], 2)
        self.assertNotIn("t", c["cds"]["0"])
        self.assertEqual(list(c["intron"]), ["2"])
        with self.assertRaises(KeyError):
            summarize(data, {"A": 1, "B": 2})

    def test_potato_feature_scope(self):
        d = self.by[4113]["features"]
        coding = {
            e["cat"]: e["records"] for e in d["cds"] if e["assembly"] == "Stuberosum_686_v6.1" and e["provider"] == "Phytozome"
        }
        self.assertEqual(coding, {"T1": 35923, "T2": 8859, "T4": 69})
        for f in ("intron", "5utr", "3utr"):
            self.assertFalse(
                any(e["provider"] == "Phytozome" and e["cat"] == "T1" for e in d[f])
            )

    def test_competing_evidence_keeps_independent_tiers(self):
        potato = self.by[4113]["features"]["cds"]
        self.assertTrue(any(e["cat"]=="T1" and e["provider"]=="Phytozome" for e in potato))
        for t,s in self.by.items():
            self.assertNotIn("cross",s)
            if s.get("selected"):
                self.assertNotIn("owner",self.by[s["nearest"]])
                self.assertTrue(self.by[s["nearest"]]["annotated"])

    def test_dolphin_host_mismatch(self):
        for f in ("promoter", "enhancer"):
            got = [
                e
                for e in self.by[9739]["features"][f]
                if e["provider"] == "Villar liver atlas"
            ]
            self.assertTrue(got)
            self.assertTrue(
                all(e["cat"] == "T4" and e["rule"] == "O.dolphin" for e in got)
            )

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
                    e["provider"] == p
                    and e["cat"] == ("T2" if t == 2242 else "T1")
                    and e.get("t", 0) > 0
                    for e in self.by[t]["features"][f]
                ),
                (t, f, p),
            )

    def test_intron_artifacts_are_excluded_per_feature(self):
        data = rows_table(
            [
                ("a", 8192, 0, "cds", 10, 11, "+", "C.review"),
                ("a", 8192, 0, "intron", 11, 12, "+", "C.junction"),
                ("a", 8192, 0, "intron", 13, 18, "+", "P.model"),
                ("a", 8192, 0, "intron", 20, 22, "+", "O.mapping"),
                ("a", 8192, 0, "intron", 4096, 4146, "+", "C.review"),
            ]
        )
        stats = counts(data)
        self.assertEqual(stats["cds"]["C"]["n"], 1)
        self.assertEqual(stats["intron"]["O"]["why"], {"O.microgap": 2, "O.mapping": 1})
        self.assertEqual(stats["intron"]["C"]["t"], 1)
        self.assertNotIn("P", stats["intron"])
        self.assertTrue(
            any(e["rule"]=="O.microgap" and e["cat"]=="T4" for e in self.by[5661]["features"]["intron"])
        )

    def test_sparse_enhancers_use_verified_reference_lengths(self):
        for tax in (9685, 8364, 176946):
            (e,) = [
                e
                for e in self.by[tax]["features"]["enhancer"]
                if e["provider"] == "VISTA"
            ]
            self.assertEqual((e["n"], e["t"], e["full"]), (1, 1, 1))
            self.assertFalse(e.get("bound", False))
            self.assertTrue(self.atlas["provenance"][e["release"]]["inputs"])
        (tomato,) = [
            e
            for e in self.by[4081]["features"]["enhancer"]
            if e["provider"] == "Plant STARR-seq"
        ]
        self.assertIn("M82", tomato["assembly"])

    def test_submitted_feature_rules(self):
        from scripts.annotations.submission import decide

        self.assertEqual(decide("open.origin", "cds", ""), "open.origin")
        self.assertEqual(decide("open.origin", "cds", "augustus"), "model.ab")
        self.assertEqual(
            decide("open.origin", "cds", "augustus", "aligned"), "study.align"
        )
        self.assertEqual(
            decide("open.partial", "cds", "augustus", "aligned"), "open.partial"
        )
        self.assertEqual(decide("open.origin", "intron", "isoseq"), "submit.long")
        self.assertEqual(decide("open.origin", "cds", "", "silk", True), "silk.named")
        self.assertEqual(
            decide("open.origin", "cds", "", "silk", False), "silk.unfiltered"
        )
