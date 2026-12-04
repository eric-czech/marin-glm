"""Verify public choices, identity rules and, locally, the actual exclusion sets."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import project
from annotations import clock, placements
from annotations.selection import RETAIN, Panel, published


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
        for name in ["A_realis_complex_lineage_II", "A_realis_x_proxy", "A", "A_proxy"]:
            self.assertIsNone(clock.identify(name, s))

    def test_species_distance_and_boundary(self):
        tree = clock.read_tree(
            "((X:2,Y:2):3,(Z:3,W:3):2);", {"X": 1, "W": 1, "Y": 2, "Z": 3}
        )
        ids, d = clock.distances(tree, [1, 2, 3])
        np.testing.assert_equal(d, [[0, 2, 3], [2, 0, 5], [3, 5, 0]])
        p = Panel.__new__(Panel)
        p.rows = {1: 0, 2: 1, 3: 2}
        p.cols, p.dist = ids, d
        self.assertEqual(p.option(2, 5).held, {1, 2})
        self.assertEqual(p.option(2, 0).held, {2})

    def test_inventory(self):
        db = project.connect()
        held = {r["ncbi_taxid"]: r for r in db.execute("select * from holdouts")}
        self.assertEqual(len(held), 399)
        self.assertEqual(
            {
                t: json.loads(r["supplemental_features"])
                for t, r in held.items()
                if r["supplemental_features"] != "{}"
            },
            {28526: {"cds": 1}, 59689: {"lncrna": 2}},
        )
        self.assertTrue(held.keys().isdisjoint(RETAIN))
        self.assertTrue(all(held[t]["role"] == k for t, k in published(db).items()))
        self.assertEqual(
            db.execute("""select count(*) from species where json_extract(context,'$.genome')
                      and ncbi_taxid not in (select ncbi_taxid from holdouts)""").fetchone()[
                0
            ],
            24355,
        )
        self.assertEqual(
            db.execute("""select count(*) from species join holdouts using(ncbi_taxid)
                     where reviewed=0""").fetchone()[0],
            95,
        )
        self.assertFalse(
            db.execute("""select 1 from species where json_extract(context,'$.genome')
                     and not json_extract(context,'$.placed')""").fetchone()
        )
        atlas = project.config(db, "atlas")
        self.assertEqual(
            sum(d["common"][0] > 0 for d in atlas["decisions"].values()), 41
        )
        self.assertTrue(
            all(
                d["common"][1] > 0 and d["coding"] >= 2
                for d in atlas["decisions"].values()
            )
        )
        self.assertEqual(
            sum(d["genomeMatched"] for d in atlas["decisions"].values()), 79
        )


@unittest.skipUnless(
    (clock.SOURCE / "tips.json.gz").exists(), "Private TimeTree exports"
)
class TimeTreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = project.connect()
        cls.p = Panel(cls.db, clock.load())
        cls.held = {
            r["ncbi_taxid"]: r for r in cls.db.execute("select * from holdouts")
        }
        cls.p.extend(cls.held)

    def test_anchor_concordance(self):
        p = self.p
        cross = json.loads(clock.asset("tips.json.gz"))["backbone"]
        tree = clock.read_tree(clock.asset("backbone.nwk.gz"), cross)
        targets = sorted(clock.tips(tree) & p.rows.keys())
        cols, d = clock.distances(tree, targets)
        whole = p.dist[np.ix_([p.rows[q] for q in targets], [p.col[q] for q in cols])]
        self.assertTrue(np.allclose(whole, d, atol=0.001, rtol=0))

    def test_all_reservations(self):
        p = self.p
        members = {}
        for t, h in self.held.items():
            if h["focal_ncbi_taxid"] != t:
                continue
            for j, q in enumerate(p.cols):
                if t == q or p.dist[p.rows[t], j] < h["radius_myr"]:
                    self.assertNotIn(q, members)
                    members[q] = t
        self.assertEqual(
            members, {t: h["focal_ncbi_taxid"] for t, h in self.held.items()}
        )
        self.assertEqual({t for t, s in p.ctx.items() if s.get("genome")}, p.pool)

    def test_nearest_candidates(self):
        # Independent SQL donor pools and direct minima rather than cached tie ordering.
        p = self.p
        keep = p.pool - self.held.keys()
        pools = {("Genome", "Genome"): keep}
        for f in p.features:
            for k, mode in enumerate(("T1", "T12", "T123"), 1):
                eligible = {
                    r[0]
                    for r in self.db.execute(
                        "select ncbi_taxid from annotation_coverage where feature_id=? and best_counted_tier<=?",
                        (f, k),
                    )
                }
                pools[f, mode] = keep & eligible
        for (f, mode), ids in pools.items():
            cols = [p.col[q] for q in ids]
            for t in self.held:
                for x in p.ctx[t]["near"].get(f, []):
                    if x["k"] != mode:
                        continue
                    self.assertIn(x["donor"], ids)
                    self.assertEqual(
                        p.d(t, x["donor"]), np.min(p.dist[p.rows[t], cols])
                    )
