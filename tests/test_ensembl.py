"""Only a provider's actual tag or a documented build can raise a tier."""

import gzip
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from annotations import ensembl_bacteria as bacteria
from annotations import ensembl_parasite as worms
from annotations import ensembl_signatures as core
from annotations.bulk import CACHE, gff_counts
from annotations.ensembl import DECISIONS, classify, inspect, protein_support
from annotations.ensembl_regulation import summary
from annotations.ncbi_taxa import named_species


class Ensembl(unittest.TestCase):
    @unittest.skipUnless(shutil.which("c++"), "C++17 compiler required")
    def test_clinical_reference_tags_and_incomplete_models(self):
        header = "##gff-version 3\n##sequence-region c 1 20000\n"
        rows = []
        for i, tag in enumerate(("MANE_Select", "MANE_Plus_Clinical", "cds_end_NF", "mRNA_start_NF", "")):
            cut = i * 1000
            t = f"transcript:T{i}"
            for kind, start, end, attrs in [
                ("mRNA", 1, 120, f"ID={t};tag={tag}"),
                ("exon", 1, 120, f"Parent={t}"),
                ("CDS", 10, 108, f"Parent={t}"),
            ]:
                rows.append(f"c\thavana\t{kind}\t{cut + start}\t{cut + end}\t.\t+\t.\t{attrs}")
        meta = {"t": 9606, "p": "ensembl", "acc": "example"}
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "synthetic.gz"
            path.write_bytes(gzip.compress((header + "\n".join(rows) + "\n").encode()))
            sources, models = inspect(path, meta)
            _, aliases = classify(meta, sources)
            counts = gff_counts(
                path,
                "Ensembl",
                family="ensembl",
                model_remap=models,
                remap=aliases,
                extra_rules={k: v[0] for k, v in DECISIONS.items()},
            )
        self.assertEqual(counts["cds"]["1"]["n"], 2)
        self.assertEqual(counts["cds"]["2"]["n"], 2)  # mRNA_start_NF alone leaves CDS intact.
        self.assertEqual(counts["5utr"]["2"]["n"], 1)
        self.assertEqual(counts["cds"]["2"]["why"], {"ens.havana": 2})

    @unittest.skipUnless(shutil.which("c++"), "C++17 compiler required")
    def test_parasite_interpro_support_is_transcript_and_feature_specific(self):
        rows = ["##gff-version 3", "##sequence-region c 1 8000"]
        for i, tag in enumerate(("info=method:InterPro accession:IPR000001", "description=InterPro")):
            offset = i * 2048
            tx = f"transcript:t{i}"
            for kind, lo, hi, attrs in [
                ("mRNA", 1, 301, f"ID={tx};{tag}"),
                ("exon", 1, 99, f"Parent={tx}"),
                ("CDS", 1, 99, f"Parent={tx}"),
                ("exon", 200, 301, f"Parent={tx}"),
                ("CDS", 200, 301, f"Parent={tx}"),
            ]:
                rows.append(f"c\tWormBase_imported\t{kind}\t{lo + offset}\t{hi + offset}\t.\t+\t.\t{attrs}")
        raw = gzip.compress(("\n".join(rows) + "\n").encode())
        meta = {
            "url": "example",
            "prj": "test",
            "date": "2022",
            "source": "Research project",
            "page": "",
            "acc": "assembly",
            "species_name": "synthetic",
            "asm": "assembly",
            "species": 0,
            "md5": hashlib.md5(raw).hexdigest(),
        }
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp, mock.patch.object(worms, "FOLDER", Path(tmp)):
            (Path(tmp) / (worms.ident(meta) + ".gz")).write_bytes(raw)
            counts = worms.one(meta)["counts"]
        self.assertEqual(counts["cds"]["2"]["why"], {"worm.interpro": 1})
        self.assertEqual(counts["cds"]["3"]["why"], {"worm.para": 1})
        self.assertEqual(counts["intron"]["3"]["why"], {"worm.para": 2})

    def test_interpro_requires_translation_specific_support(self):
        header = "gene_stable_id transcript_stable_id protein_stable_id db_name info_type source"
        rows = [header]
        features = ["##gff-version 3"]
        for i, source in enumerate(("InterPro:IPR000001:IEA", "UniProt:Q:IEA", "InterPro:IPR000002:IEA")):
            rows.append(f"g t{i} p{i} GO DEPENDENT {source}")
            features.append(f"c src mRNA 1 100 . + . ID=transcript:t{i};Parent=gene:g")
            protein = i if i != 2 else 1
            features.append(f"c src CDS 1 99 . + . Parent=transcript:t{i};protein_id=p{protein}")
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            xref = Path(tmp) / "xref.gz"
            gff = Path(tmp) / "gff.gz"
            for path, lines in [(xref, rows), (gff, features)]:
                path.write_bytes(gzip.compress(("\n".join(lines).replace(" ", "\t")).encode()))
            self.assertEqual(protein_support(xref, gff), {"t0": "IPR000001"})

    def test_core_signature_matches_strand_coordinates_and_peptide(self):
        features = ["##gff-version 3"]
        signatures = []
        for i in range(4):
            features.append(f"c src mRNA 1 100 . + . ID=transcript:t{i};Parent=gene:g")
            features.append(f"c src CDS 1 99 . + . Parent=transcript:t{i};protein_id=p{i}")
            pep = "other" if i == 1 else f"p{i}"
            start = 2 if i == 2 else 1
            strand = "-" if i == 3 else "+"
            signatures.append(f"t{i} {pep} c {start} 100 {strand} IPR000001")
        CACHE.mkdir(exist_ok=True, parents=True)
        with (
            tempfile.TemporaryDirectory(dir=CACHE) as tmp,
            mock.patch.object(core, "INDEX", Path(tmp)),
            mock.patch.object(core, "paths", return_value={"GCA_1.1": "example/core/"}),
        ):
            target = Path(tmp) / "core"
            target.mkdir()
            (target / "manifest.json").write_text(
                json.dumps({"sha256": {"protein_feature": "test", "interpro": "test"}})
            )
            raw = target / "genes.gz"
            for path, lines in [(raw, features), (target / "GCA_1.1.gz", signatures)]:
                path.write_bytes(gzip.compress(("\n".join(lines).replace(" ", "\t")).encode()))
            hits, info = core.links("GCA_1.1", raw)
            self.assertEqual(hits, {"t0": "IPR000001"})
            self.assertEqual(info["translations"], 1)

    def test_features_preceding_directives_are_included(self):
        attrs = "ID=transcript:example;Parent=gene:g"
        record = f"c\tmgnify\tmRNA\t1\t100\t.\t+\t.\t{attrs}\n"
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "synthetic.gz"
            path.write_bytes(gzip.compress(record.encode()))
            source, _ = inspect(path, {"t": 1, "p": "prokka"})
        self.assertEqual(source, {"mgnify": 1})

    def test_native_build_on_community_assembly_keeps_its_own_method(self):
        build = {"t": 35936, "acc": "GCA_030347555.1", "p": "ensembl"}
        native, aliases = classify(build, {"ensembl"})
        self.assertEqual(native, "Native Ensembl genebuild")
        self.assertNotIn(("cds", "ensembl.align"), aliases)
        _, community = classify(dict(build, p="community_lablab_gsc"), {"community"})
        self.assertEqual(community[("cds", "open.origin")], "ens.plant")

    @unittest.skipUnless(shutil.which("c++"), "C++17 compiler required")
    def test_mgnify_requires_an_unambiguous_whole_rna_label(self):
        rows = ["##gff-version 3", "##sequence-region c 1 10000"]
        for i, desc in enumerate(
            ("tRNA", "Selenocysteine transfer RNA", "ctRNA", "5S ribosomal RNA", "tRNA", "tRNA")
        ):
            pseudo = ";pseudo=true" if i == 1 else ""
            lo, hi = 1000 * i + 1, 1000 * i + 81
            gene = f"c\tMGnify\tncRNA_gene\t{lo}\t{hi}\t.\t+\t.\tID=G{i};biotype=ncRNA;description={desc}{pseudo}"
            end = hi + 1 if i == 4 else hi
            tx = f"c\tMGnify\tncRNA\t{lo}\t{end}\t.\t+\t.\tID=T{i};biotype=ncRNA;Parent=G{i}"
            rows += [gene, tx]
            if i == 5:
                rows.append(tx.replace("T5;", "T6;"))
        CACHE.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            path = Path(tmp) / "synthetic.gz"
            path.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))
            counts, _ = bacteria.refine(path)
        self.assertEqual(counts["trna"]["2"]["why"], {"ens.bacrna": 1})
        self.assertEqual(counts["trna"]["4"]["why"], {"O.pseudo": 1})
        self.assertEqual(counts["rrna"]["2"]["why"], {"ens.bacrna": 1})

    def test_mgnify_hashes_do_not_establish_refseq_placement(self):
        build = {"t": 68292, "acc": "GCA_003944755.1", "p": "prokka"}
        _, m = classify(build, {"mgnify"})
        self.assertEqual(m["ref.placement"], "ens.prokka")

    def test_plant_build_method_remains_assembly_specific(self):
        build = {"t": 3702, "acc": "GCA_000001735.1", "p": "community_araport11"}
        _, m = classify(build, {"ena"})
        self.assertEqual(m[("cds", "open.origin")], "ens.plant")
        _, wrong = classify(dict(build, acc="GCA_000001735.2"), {"ena"})
        self.assertNotIn(("cds", "open.origin"), wrong)
        self.assertNotIn(("lncrna", "open.origin"), m)

    def test_regulatory_counts_exclude_partial_final_tiles(self):
        d = summary(
            [
                ("promoter", "x", 4100, 2047, 2049, "a"),
                ("promoter", "x", 4100, 2047, 2049, "b"),
                ("promoter", "x", 4100, 4096, 4100, "c"),
            ]
        )
        self.assertEqual(d["promoter"]["2"]["through"], [2, 2, 0])
        self.assertEqual(d["promoter"]["2"]["records"], 3)

    def test_ncbi_names(self):
        for name in (
            "Rhodococcus (subgen. Prescottella) equi",
            "Malus x robusta",
            "[Ashbya] aceris (nom. inval.)",
        ):
            self.assertTrue(named_species(name))
        for name in ("Bos indicus x Bos taurus", "Pseudomonas sp.", "Aurelia sp. 4"):
            self.assertFalse(named_species(name))
