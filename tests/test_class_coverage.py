"""Classifier identity, nonoverlapping window semantics and scope of the derived plan."""

import json
import unittest
from pathlib import Path

from scripts.annotation_counts import measure, parse
from site_payload import features, payload

DATA = Path(__file__).resolve().parents[1] / "data"
IDS = "neutral cds 5utr 3utr intron promoter enhancer silencer trna rrna lncrna snrna snorna".split()


class LabelTests(unittest.TestCase):
    def test_registry(self):
        reg = json.loads((DATA / "support/site/genomic-classes.json").read_text())
        self.assertEqual([r["id"] for r in reg["classes"]], IDS)
        self.assertEqual([r["index"] for r in reg["classes"]], list(range(13)))
        self.assertTrue(
            all(
                r["parent_id"] in reg["parents"] and r["display_name"] and r["definition"]
                for r in reg["classes"]
            )
        )

    def test_windows(self):
        # A crossing interval covers two bins. Opposite strands count separately as
        # regions. Partial tails do not count toward full windows.
        xs = [(2047, 2049, "+"), (2047, 2049, "-"), (2047, 2049, "+"), (4096, 4300, "+")]
        self.assertEqual(measure(xs, 4300), [3, 2, 0])
        self.assertEqual(measure([(131071, 131073, "+")], 262144), [1, 2, 2])
        self.assertEqual(measure([(0, 2048, "+")], 2048), [1, 1, 0])

    def test_transcript_boundaries(self):
        lines = ["##sequence-region a 1 131072"]

        def row(k, a, b, d, attrs):
            lines.append(f"a\ttest\t{k}\t{a}\t{b}\t.\t{d}\t.\t{attrs}")

        row("gene", 1, 10000, "-", "ID=g;gene_biotype=protein_coding")
        row("mRNA", 1, 10000, "-", "ID=x;Parent=g")
        row("mRNA", 1, 10000, "-", "ID=y;Parent=g")
        for k, a, b in [
            ("exon", 1, 3000),
            ("exon", 9001, 10000),
            ("CDS", 2400, 3000),
            ("CDS", 9001, 9100),
        ]:
            row(k, a, b, "-", "Parent=x,y")
        row("gene", 1, 8000, "+", "ID=n;gene_biotype=lncRNA")
        row("ncRNA", 1, 8000, "+", "ID=w;Parent=n")
        for a, b in [(1, 5), (7500, 8000)]:
            row("exon", a, b, "+", "Parent=w")
        row("pseudogene", 1, 88, "+", "ID=p")
        row("tRNA", 1, 88, "+", "ID=z;Parent=p")
        counts, bound = parse(lines)
        self.assertFalse(bound)
        self.assertEqual(
            counts,
            {
                "cds": [2, 2, 1],
                "5utr": [1, 1, 1],
                "3utr": [1, 2, 1],
                "intron": [2, 5, 1],
                "lncrna": [2, 2, 1],
            },
        )
        self.assertEqual(parse(lines, excluded={"a"})[0], {})

    def test_source_units_and_coverage(self):
        a = payload("annotation-evidence")
        self.assertEqual(a["features"], IDS[1:])
        S = {n:{"features":features(t)} for n,t in [
            ("Mus musculus",10090),("Sus scrofa",9823),("Solanum lycopersicum",4081),
            ("Arabidopsis thaliana",3702),("Sorghum bicolor",4558),("Oryza sativa",4530)]}
        for s in a["species"].values():
            self.assertLessEqual(set(s["features"]),set(IDS[1:]))
        for n in ("Mus musculus", "Sus scrofa"):
            self.assertEqual(set(S[n]["features"]), set(IDS[1:]))
        self.assertEqual(S["Mus musculus"]["features"]["silencer"][0]["t"], 160671)
        pig={(e["provider"],e["cat"]):e.get("n") for e in S["Sus scrofa"]["features"]["silencer"]}
        self.assertEqual(pig["Pig repressor atlas","T2"],23301)
        self.assertEqual(pig["SilencerDB","T1"],1)
        for n, count in [("Solanum lycopersicum", 413), ("Arabidopsis thaliana", 916)]:
            self.assertEqual(
                next(e for e in S[n]["features"]["enhancer"] if e["provider"] == "Plant STARR-seq")["n"], count
            )
        self.assertEqual(S["Sorghum bicolor"]["features"]["promoter"][0]["t"], 12102)
        self.assertEqual(S["Oryza sativa"]["features"]["enhancer"][0]["n"], 9642)
