"""Verify public choices, identity rules and, locally, the actual exclusion sets."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import project
from annotations import clock, placements
from annotations.selection import Neighbors, similar


class PlacementTests(unittest.TestCase):
    def test_plausible_names_are_insufficient(self):
        raw = (
            '<circle rank="species" otu="true" name="A realis"/>'
            "<p>A proxy (replaced with A realis)</p>"
            '<circle rank="genus" otu="true" name="A"/>'
        )
        self.assertEqual(placements.upload_labels(raw), ({"a realis"}, {"a proxy"}))
        s = {"a realis": 1, "a realis complex lineage ii": 1}
        self.assertEqual(clock.identify("A_realis_subsp._realis", s), 1)
        self.assertEqual(clock.identify("'A realis (nom. inval.)'", s), 1)
        for name in ["A_realis_complex_lineage_II", "A_realis_x_proxy", "A", "A_proxy"]:
            self.assertIsNone(clock.identify(name, s))

    def test_species_distance_and_boundary(self):
        tree = clock.read_tree("((X:2,Y:2):3,(Z:3,W:3):2);", {"X": 1, "W": 1, "Y": 2, "Z": 3})
        ids, d = clock.distances(tree, [1, 2, 3])
        np.testing.assert_equal(d, [[0, 2, 3], [2, 0, 5], [3, 5, 0]])
        p = Neighbors(tree, {1, 2, 3})
        self.assertEqual(p.nearby(2, 5), {1, 2})
        self.assertEqual(p.nearby(2, 0), {2})
        self.assertEqual(p.nearest(3, p.eligible({1, 2}), {1}), (2, 5))

    def test_pairs_share_counted_evidence(self):
        db = project.connect()
        self.addCleanup(db.close)
        atlas = project.config(db, "atlas")
        supported = {}
        counts = {1: 0, 2: 0}
        for t, f, k in db.execute("""select e.ncbi_taxid,e.feature_id,min(e.tier_id)
            from annotation_evidence e join holdouts h using(ncbi_taxid)
            where h.selected and e.through_windows>0 and e.tier_id<=2
            group by e.ncbi_taxid,e.feature_id"""):
            supported.setdefault(t, {})[f] = k
        self.assertEqual(
            {t for (t,) in db.execute("select ncbi_taxid from holdouts where selected")}, supported.keys()
        )
        for c, v in atlas["decisions"].items():
            if "ID" not in v:
                self.assertTrue(v["reason"])
                continue
            i, o = [supported[v[role]] for role in ("ID", "OD")]
            self.assertTrue(i.keys() & o.keys(), c)
            for k in counts:
                counts[k] += any(max(i[f], o[f]) <= k for f in i.keys() & o.keys())
        self.assertEqual(counts, {k: atlas["comparison"]["T" + str(k)] for k in counts})


@unittest.skipUnless((clock.SOURCE / "tips.json.gz").exists(), "Local TimeTree exports")
class TimeTreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = project.connect()
        cls.held = {r["ncbi_taxid"]: r for r in cls.db.execute("select * from holdouts")}
        cls.primary = {
            t: bool(ann)
            for t, ann in cls.db.execute("select ncbi_taxid,has_annotations from primary_species")
        }
        cls.tree = clock.load()
        cls.back = clock.read_tree(
            clock.asset("backbone.nwk.gz"), json.loads(clock.asset("tips.json.gz"))["backbone"]
        )
        chosen = {t for t, h in cls.held.items() if h["selected"]}
        # Use an independent matrix of actual MRCA ages. This oracle never
        # calls Neighbors, Panel.first, Panel.option or the optimizer.
        anchors = clock.tips(cls.back)
        targets = sorted(chosen | anchors)
        cls.ids, cls.d = clock.distances(cls.tree, targets)
        cls.rows = {t: i for i, t in enumerate(targets)}
        cls.cols = {t: i for i, t in enumerate(cls.ids)}

    def test_anchor_concordance(self):
        ts = sorted(clock.tips(self.back))
        cols, d = clock.distances(self.back, ts)
        whole = self.d[np.ix_([self.rows[q] for q in ts], [self.cols[q] for q in cols])]
        np.testing.assert_allclose(whole, d, atol=0.001, rtol=0)

    def test_exclusions_and_optional_species(self):
        owners = {}
        for t, h in self.held.items():
            if not h["selected"]:
                continue
            actual = {self.ids[i] for i in np.flatnonzero(self.d[self.rows[t]] < h["radius_myr"])}
            excluded = (actual & self.primary.keys()) | {t}
            if h["focal_ncbi_taxid"] != t:
                self.assertTrue(
                    all(self.held[q]["focal_ncbi_taxid"] == h["focal_ncbi_taxid"] for q in excluded)
                )
            else:
                self.assertFalse(owners.keys() & excluded)
                owners.update({q: t for q in excluded})
        self.assertEqual(owners, {t: r["focal_ncbi_taxid"] for t, r in self.held.items()})
        matched = {t for (t,) in self.db.execute("select ncbi_taxid from species where timetree_match")}
        self.assertEqual(matched, self.primary.keys() & self.cols.keys())

    def test_nearest_annotated_species(self):
        retained = {t for t in self.cols if self.primary.get(t) and t not in self.held}
        keep = [self.cols[t] for t in retained]
        ages = {}
        info = {}
        for (
            t,
            raw,
        ) in self.db.execute("""select ncbi_taxid,context from species join holdouts using(ncbi_taxid)
                                       where selected"""):
            info[t] = x = json.loads(raw)
            row = self.d[self.rows[t]]
            q = x["nearest"]
            self.assertIn(q, retained)
            ages[t] = np.min(row[keep])
            self.assertEqual(row[self.cols[q]], ages[t])
            relatives = [
                self.cols[u]
                for u, r in self.held.items()
                if self.primary[u] and u != t and r["focal_ncbi_taxid"] == self.held[t]["focal_ncbi_taxid"]
            ]
            self.assertEqual(x["widened"], bool(relatives and min(row[relatives]) < ages[t]))
        for t, x in info.items():
            self.assertEqual(x["similar"], similar(ages[t], ages[x["peer"]]))
        js = (clock.LOCAL / "annotation-ages.js").read_text()
        self.assertEqual(
            json.loads(js.split("window.annotationAges=")[1].split(";")[0]),
            {str(t): age for t, age in ages.items()},
        )
