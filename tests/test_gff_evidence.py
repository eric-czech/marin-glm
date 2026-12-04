"""Synthetic coordinates only. Evidence must stay local to the feature it supports."""

import gzip
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.project import CACHE, ROOT


@unittest.skipUnless(shutil.which("c++"), "C++17 compiler required")
class GffEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CACHE.mkdir(parents=True, exist_ok=True)
        cls.work = tempfile.TemporaryDirectory(dir=CACHE)
        cls.addClassCleanup(cls.work.cleanup)
        cls.path = Path(cls.work.name)
        subprocess.run(
            ["c++", "-std=c++17", ROOT / "scripts/annotations/gff.cpp", "-lz", "-o", cls.path / "gff"],
            check=True,
        )

    def read(self, rows, family="ncbi"):
        gff = "##sequence-region contig 1 20000\n"
        for kind, start, end, strand, attrs in rows:
            gff += f"contig\t.\t{kind}\t{start}\t{end}\t.\t{strand}\t.\t{attrs}\n"
        (self.path / "test.gz").write_bytes(gzip.compress(gff.encode()))
        (self.path / "accessions").write_text("reviewed.1\n")
        out = subprocess.check_output(
            ["./gff", "test.gz", "sizes", "accessions", family, ""], text=True, cwd=self.path
        )
        return {
            (f, int(lo), int(hi), rule)
            for _, _, _, f, lo, hi, _, rule in (r.split("\t") for r in out.splitlines())
        }

    def test_short_fragment_vs_single_base_model(self):
        got = self.read(
            [
                ("CDS", 1, 1, "+", "Parent=A"),
                ("CDS", 20, 27, "+", "Parent=A"),
                ("CDS", 60, 60, "+", "Parent=B;protein_id=reviewed.1"),
            ]
        )
        self.assertIn(("cds", 0, 1, "P.model"), got)
        self.assertIn(("cds", 59, 60, "O.short"), got)

    def test_experimental_support_is_feature_specific(self):
        got = self.read(
            [
                (
                    "mRNA",
                    1,
                    90,
                    "-",
                    "ID=A;experiment=cap analysis;model_evidence=support for all annotated introns",
                ),
                ("exon", 1, 20, "-", "Parent=A"),
                ("exon", 81, 90, "-", "Parent=A"),
                ("CDS", 5, 20, "-", "Parent=A"),
                ("CDS", 81, 88, "-", "Parent=A"),
            ]
        )
        self.assertEqual(
            got,
            {
                ("promoter", 89, 90, "C.cap"),
                ("intron", 20, 80, "C.junction"),
                ("5utr", 88, 90, "P.model"),
                ("3utr", 0, 4, "P.model"),
                ("cds", 4, 20, "P.model"),
                ("cds", 80, 88, "P.model"),
            },
        )

    def test_review_does_not_override_failure(self):
        got = self.read(
            [
                ("CDS", 1, 10, "+", "ID=A;protein_id=reviewed.1;partial=true"),
                ("CDS", 30, 39, "+", "ID=B;protein_id=reviewed.1"),
                ("CDS", 50, 59, "+", "ID=C;protein_id=reviewed.2"),
                ("CDS", 19995, 20001, "+", "ID=D;protein_id=reviewed.1"),
            ]
        )
        self.assertEqual(
            got,
            {
                ("cds", 0, 10, "O.partial"),
                ("cds", 29, 39, "C.review"),
                ("cds", 49, 59, "P.model"),
                ("cds", 19994, 20001, "O.range"),
            },
        )
