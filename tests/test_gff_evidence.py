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
            [
                "c++",
                "-std=c++17",
                ROOT / "scripts/annotations/gff.cpp",
                "-lz",
                "-o",
                cls.path / "gff",
            ],
            check=True,
        )

    def read(self, rows, family="ncbi"):
        gff = "##sequence-region contig 1 20000\n"
        for kind, start, end, strand, attrs in rows:
            gff += f"contig\t.\t{kind}\t{start}\t{end}\t.\t{strand}\t.\t{attrs}\n"
        (self.path / "test.gz").write_bytes(gzip.compress(gff.encode()))
        (self.path / "accessions").write_text("reviewed.1\n")
        out = subprocess.check_output(
            ["./gff", "test.gz", "sizes", "accessions", family, ""],
            text=True,
            cwd=self.path,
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

    def tier_rows(self, rows, statuses="", provider="RefSeq"):
        text = (
            "##sequence-region contig 1 20000\n"
            + "\n".join(
                f"contig\t{method}\t{kind}\t{lo}\t{hi}\t.\t+\t.\t{attrs}"
                for method, kind, lo, hi, attrs in rows
            )
            + "\n"
        )
        (self.path / "test.gz").write_bytes(gzip.compress(text.encode()))
        (self.path / "status").write_text(statuses)
        family = "carbon" if provider == "Carbon-A" else "ncbi"
        result = subprocess.check_output(
            ["./gff", "test.gz", "sizes", "status", family, "", "native", provider],
            cwd=self.path,
            text=True,
        )
        return {(v[3], v[7]) for v in (row.split("\t") for row in result.splitlines())}

    def test_full_coding_evidence_is_not_end_evidence(self):
        rows = [
            (
                "Gnomon",
                "mRNA",
                1,
                66,
                "ID=X;model_evidence=2 Proteins%2C and 100%25 coverage by RNAseq alignments%2C support for all annotated introns",
            ),
            ("Gnomon", "exon", 1, 18, "Parent=X"),
            ("Gnomon", "exon", 49, 66, "Parent=X"),
            ("Gnomon", "CDS", 4, 18, "Parent=X"),
            ("Gnomon", "CDS", 49, 63, "Parent=X"),
        ]
        self.assertEqual(
            self.tier_rows(rows),
            {
                ("cds", "ref.triple"),
                ("intron", "C.junction"),
                ("5utr", "ref.align"),
                ("3utr", "ref.align"),
            },
        )

    def test_refseq_accession_must_be_the_transcript_id(self):
        for acc in ("ENSB:NM_abc", "NM_x123.1", "ENSB:NR_123.4", "NM_123.4q", "NM_123.4"):
            rows = [
                ("provider", "mRNA", 4, 63, "ID=X;transcript_id=" + acc),
                ("provider", "CDS", 4, 63, "Parent=X"),
            ]
            self.assertEqual(("cds", "ref.placement") in self.tier_rows(rows), acc == "NM_123.4")

    def test_separate_products_directly_under_a_gene(self):
        rows = [
            ("BestRefSeq", "gene", 1, 90, "ID=G"),
            ("BestRefSeq", "CDS", 1, 81, "Parent=G;protein_id=NP_A.1"),
            ("BestRefSeq", "CDS", 1, 60, "Parent=G;protein_id=NP_B.1"),
        ]
        result = self.tier_rows(rows)
        self.assertNotIn(("cds", "open.frame"), result)
        self.assertIn(("cds", "ref.placement"), result)

    def test_native_carbon_confidence(self):
        for value, rule in [
            ("0.1", "carbon.pass"),
            ("0.09", "carbon.below"),
            ("0.95error", "open.score"),
            ("NA", "open.score"),
        ]:
            rows = [
                ("M", "gene", 4, 36, "ID=G;status=complete;confidence=" + value),
                ("M", "mRNA", 4, 36, "ID=X;Parent=G"),
                ("M", "CDS", 4, 36, "Parent=X"),
            ]
            self.assertIn(("cds", rule), self.tier_rows(rows, provider="Carbon-A"))

    def test_accession_version_and_gene_must_match(self):
        rows = [
            ("BestRefSeq", "mRNA", 1, 66, "ID=X;transcript_id=NM_A.1;Dbxref=GeneID:9"),
            ("BestRefSeq", "CDS", 4, 63, "Parent=X;protein_id=NP_A.1"),
        ]
        for key, rule in [
            ("9\\tNM_A.1\\tNP_A.1", "ref.review"),
            ("9\\tNM_A.1\\tNP_A.2", "ref.placement"),
            ("8\\tNM_A.1\\tNP_A.1", "ref.placement"),
        ]:
            self.assertIn(
                ("cds", rule),
                self.tier_rows(rows, key.replace("\\t", "\t") + "\tREVIEWED\t-\n"),
            )
