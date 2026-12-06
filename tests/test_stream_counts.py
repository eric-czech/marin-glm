"""Cross-check the streaming census against a set-based interval oracle."""

from collections import defaultdict
import gzip
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.bulk import gff_counts, CACHE


@unittest.skipUnless(shutil.which("c++"), "C++17 compiler required")
class StreamingCounts(unittest.TestCase):
    def test_gwh_method_is_local_to_the_model(self):
        examples = ["PASA", "EVM", "GETA", "geneid_v1.4", "GeneMark.HMM", "GlimmerHMM", "unknown"]
        rows = ["##sequence-region s 1 24000\n"]
        for i, method in enumerate(examples):
            rows.append(f"s\t{method}\tCDS\t{300 * i + 1}\t{300 * i + 150}\t.\t+\t0\tParent=m{i}\n")
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "build.gz"
            path.write_bytes(gzip.compress("".join(rows).encode()))
            groups = gff_counts(path, "Genome Warehouse")["cds"]
        self.assertEqual(groups["2"]["why"], {"model.align": 1})
        self.assertEqual(groups["3"]["why"], {"submit.build": 2, "model.ab": 3})
        self.assertEqual(groups["4"]["why"], {"open.origin": 1})

    def test_gwh_transcript_support(self):
        examples = [
            ("maker", "_AED=0.49"),
            ("maker", "_AED=0.50"),
            ("maker", "_AED=1"),
            ("maker", "_AED=nan"),
            ("maker", "_AED=0.12bad"),
            ("GETA", "source=transfrag0002.t01"),
            ("GETA", "source=genewise0023"),
            ("GETA", "source=genewise0024;Pseudo=TRUE"),
            ("GETA", "source=augustus123;transcript_Ratio=100.00%25"),
            ("GETA", "source=transfrag003;integrity=5prime_partial"),
            (".", "Name=EVM_prediction_chr_3"),
            (".", "_AED=0.0"),
        ]
        rows = ["##sequence-region s 1 24000\n"]
        for i, (method, evidence) in enumerate(examples):
            interval = f"{300 * i + 1}\t{300 * i + 150}\t.\t+"
            rows.append(f"s\t{method}\tmRNA\t{interval}\t.\tID=m{i};{evidence}\n")
            rows.append(f"s\t{method}\tCDS\t{interval}\t0\tParent=m{i}\n")
        rules = {"gwh.aed": 2, "gwh.geta": 2, "gwh.unsupported": 3, "open.partial": 4, "open.origin": 4}
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "build.gz"
            path.write_bytes(gzip.compress("".join(rows).encode()))
            groups = gff_counts(path, "Genome Warehouse", extra_rules=rules)["cds"]
            other = gff_counts(path, "GenBank", extra_rules=rules)["cds"]
        self.assertEqual(groups["2"]["why"], {"gwh.aed": 1, "gwh.geta": 2})
        self.assertEqual(groups["3"]["why"], {"submit.build": 5, "gwh.unsupported": 1})
        self.assertEqual(groups["4"]["why"], {"open.origin": 1, "open.partial": 1, "O.pseudo": 1})
        self.assertNotIn("2", other)

    def test_gwh_p10k_genomic_build_required(self):
        from annotations.specialist_imports.warehouse import p10k_sizes

        record = dict(
            assemblyMethod="De novo genome", assemblyId="A", totalSize=0.001, scaffoldNumber=1, geneNumber=1
        )
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path, index = Path(tmp) / "a.gff.gz", Path(tmp) / "a.fai.gz"
            path.write_bytes(
                gzip.compress(b"#OriSeqID=s:scaffold_1\tAccession=X\nX\tEVM\tgene\t20\t990\t.\t+\t.\tID=g1\n")
            )
            index.write_bytes(gzip.compress(b"s|scaffold_1\t1000\t0\t80\t80\n"))
            self.assertEqual(p10k_sizes(path, index, record, "A", 0.001), {"X": 1000})
            for change in (
                dict(assemblyMethod="De novo transcriptome"),
                dict(geneNumber=3),
                dict(assemblyId="B"),
                dict(scaffoldNumber=2),
            ):
                with self.assertRaises(ValueError):
                    p10k_sizes(path, index, record | change, "A", 0.001)

    def test_cycas_pfam_requires_identical_placement(self):
        from annotations.specialist_imports.warehouse import cycas_support

        study = (
            "chr1\tEVM\tmRNA\t1\t30\t.\t+\t.\tID=m1\n"
            "chr1\tEVM\tCDS\t1\t30\t.\t+\t0\tParent=m1\n"
        )
        deposited = "#OriSeqID=chr1\tAccession=X\n" + study.replace("chr1", "X").replace("m1", "A")
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            gff, supplied, domains = (Path(tmp) / name for name in ("gff.gz", "evm.gz", "hits.gz"))
            supplied.write_bytes(gzip.compress(study.encode()))
            domains.write_bytes(gzip.compress(b"m1\tPF00123\tPfam\t1\t10\t1E-9\n"))
            gff.write_bytes(gzip.compress(deposited.encode()))
            self.assertEqual(
                cycas_support(gff, supplied, domains), {("A", "cds", "open.origin"): "model.homology"}
            )
            gff.write_bytes(gzip.compress(deposited.replace("\t+\t", "\t-\t").encode()))
            self.assertEqual(cycas_support(gff, supplied, domains), {})
            gff.write_bytes(gzip.compress(deposited.replace("\t30\t", "\t27\t").encode()))
            with self.assertRaises(ValueError):
                cycas_support(gff, supplied, domains)

    def test_legume_aed_requires_identical_structure(self):
        from annotations.specialist_imports.legumes import supported_models

        original_rows = (
            "Chr1\tmaker\tmRNA\t1\t99\t.\t+\t.\tID=m1;_AED=0.1\n"
            "Chr1\tmaker\texon\t1\t99\t.\t+\t.\tParent=m1\n"
            "Chr1\tmaker\tCDS\t4\t90\t.\t+\t0\tParent=m1\n"
        )
        main_rows = (
            original_rows.replace("Chr1", "glyfa.G1718.gnm1.Chr01")
            .replace("m1;_AED=0.1", "new;Name=m1")
            .replace("Parent=m1", "Parent=new")
        )
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            main = Path(tmp) / "main.gz"
            raw = Path(tmp) / "original.gz"
            raw.write_bytes(gzip.compress(original_rows.encode()))
            main.write_bytes(gzip.compress(main_rows.encode()))
            self.assertEqual(supported_models(main, raw), {"new"})
            for old, new in (("Chr01", "Chr03"), ("CDS\t4", "CDS\t7"), ("exon\t1", "exon\t2")):
                main.write_bytes(gzip.compress(main_rows.replace(old, new).encode()))
                self.assertEqual(supported_models(main, raw), set())

    def test_gwh_individual_placement_support(self):
        from annotations.specialist_imports.warehouse import model_support

        rows = [
            "x\tEverDB\tmRNA\t11\t90\t.\t+\t.\tID=A;coverage=90;identity=100",
            "x\tEverDB\tmRNA\t11\t90\t.\t+\t.\tID=B;coverage=100;identity=100",
            "x\t.\tmRNA\t11\t90\t.\t+\t.\tID=C;IntronSupport=1/1;Integrity=complete",
            "x\t.\tmRNA\t11\t90\t.\t+\t.\tID=D;IntronSupport=2/2;Integrity=complete",
            "x\t.\texon\t11\t29\t.\t+\t.\tParent=C,D",
            "x\t.\texon\t44\t90\t.\t+\t.\tParent=C,D",
        ]
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "release.gz"
            path.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))
            for rule, valid in (("gwh.everdb", "B"), ("gwh.introns", "C")):
                self.assertEqual(model_support(path, rule), {(valid, "*", "open.origin"): rule})

    def test_gwh_aliases_and_submitted_rna_families(self):
        rows = [
            "#OriSeqID=Mt_1\tAccession=A",
            "A\tbarrnap:0.9\trRNA\t1\t30\t.\t+\t.\tID=mitochondrial",
            "#OriSeqID=Chr4\tAccession=B",
            "B\tbarrnap:0.9\trRNA\t1\t30\t.\t+\t.\tID=nuclear",
            "B\tRfam\tncRNA\t41\t120\t.\t+\t.\tID=x;rfam-acc=RF00003",
            "B\tRfam\tncRNA\t211\t251\t.\t+\t.\tID=y;rfam-acc=RF99999",
            "B\tmaker\ttRNA\t311\t370\t.\t+\t.\tID=trnascan-001",
        ]
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "rna.gz"
            path.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))
            families = Path(tmp) / "families.tsv"
            families.write_text("RF00003\tsnrna\n")
            groups = gff_counts(path, "Genome Warehouse", families=families)
        self.assertEqual(groups["rrna"]["4"]["why"], {"O.nonprimary": 1})
        for kind in ("rrna", "snrna", "trna"):
            self.assertEqual(groups[kind]["2"]["why"], {"rna.profile": 1})

    def test_overlapping_coordinates_and_assembly_tails(self):
        size = 2 * 131072 + 2500
        rng = random.Random(991)
        rows = [f"##sequence-region s 1 {size}\n"]
        by = defaultdict(list)
        redirects = {}
        codes = {f"x{i}": i for i in range(1, 5)}
        # Deliberate duplicates and both strands. The same tile may qualify at
        # multiple tiers. Last partial tiles are never counted as full.
        for i in range(800):
            tier = rng.randrange(1, 5)
            a = rng.randrange(size // 991) * 991
            b = a + 3 * min((size - a) // 3, rng.choice([77, 330, 699]))
            strand = rng.choice("+-")
            rows.append(f"s\t.\tCDS\t{a + 1}\t{b}\t.\t{strand}\t0\tParent=m{i}\n")
            by[tier].append((a, b, strand))
            redirects[f"m{i}", "cds", "open.origin"] = f"x{tier}"

        def counts(intervals):
            out = [len(set(intervals))]
            for step in [2048, 131072]:
                out.append(
                    len(
                        {
                            j
                            for a, b, s in intervals
                            for j in range(a // step, (b - 1) // step + 1)
                            if (j + 1) * step <= size
                        }
                    )
                )
            return out

        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "example.gz"
            path.write_bytes(gzip.compress("".join(rows).encode()))
            d = gff_counts(path, "GenBank", family="submitted", model_remap=redirects, extra_rules=codes)[
                "cds"
            ]
        self.assertEqual(set(d), {"1", "2", "3", "4"})
        cumulative = []
        for k in range(1, 5):
            exact = d[str(k)]
            self.assertEqual(exact["records"], len(by[k]))
            self.assertEqual(exact["n"], len(set(by[k])))
            self.assertEqual(exact["why"], {f"x{k}": len(by[k])})
            if k < 4:
                cumulative.extend(by[k])
                self.assertEqual([exact["n"], exact["t"], exact["full"]], counts(by[k]))
                self.assertEqual(exact["through"], counts(cumulative))
            else:
                self.assertNotIn("through", exact)
