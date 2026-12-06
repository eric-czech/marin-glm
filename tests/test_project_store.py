import sqlite3
import unittest
from scripts import project


class ProjectStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = project.connect()

    def test_schema(self):
        other = sqlite3.connect(":memory:")
        other.executescript((project.DATA / "schema.sql").read_text())
        sql = "select name,sql from sqlite_master where sql is not null order by name"
        self.assertEqual(list(map(tuple, self.db.execute(sql))), list(other.execute(sql)))
        self.assertFalse(
            self.db.execute("select name from sqlite_master where name like 'split_%'").fetchone()
        )
        project.validate(self.db)

    def test_joins(self):
        self.assertFalse(
            self.db.execute("""select e.id from annotation_evidence e join releases r
            on r.id=e.release_id where e.ncbi_taxid!=r.ncbi_taxid""").fetchall()
        )
        self.assertEqual(
            self.db.execute("select count(*) from holdouts where ncbi_taxid=focal_ncbi_taxid").fetchone()[
                0
            ],
            2 * sum("ID" in v for v in project.config(self.db, "atlas")["decisions"].values()),
        )
        self.assertLessEqual(
            self.db.execute("select count(*) from evaluation_selections").fetchone()[0], 10
        )
        self.assertEqual(self.db.execute("select count(*) from tasks").fetchone()[0], 742)
        self.assertEqual(self.db.execute("select sum(track_count) from tasks").fetchone()[0], 37130)
        for path, checksum in self.db.execute(
            "select path,sha256 from detail_assets where access='repository'"
        ):
            self.assertEqual(project.sha(project.ROOT / path), checksum)

    def test_coordinate_censuses_and_specialist_sources(self):
        # Guard against reintroducing the old, small reference-species screen.
        actual = dict(
            self.db.execute("""select provider_id,count(distinct r.ncbi_taxid)
            from annotation_evidence e join releases r on r.id=e.release_id
            where e.tier_id<=3 group by provider_id""")
        )
        for provider, minimum in {
            "RefSeq": 39000,
            "GenBank": 12000,
            "Ensembl": 13261,
            "Carbon-A": 14000,
            "Rfam": 10000,
            "TOGA": 1037,
            "Phytozome": 197,
            "Y1000+": 1042,
            "SilencerDB": 8,
            "EnhancerAtlas": 25,
            "Bacterial TSS atlas": 49,
            "BlackPepKB": 1,
            "Genome Warehouse": 342,
            "WormBase": 188,
            "LegumeInfo": 7,
            "NONCODE": 39,
            "GrameneOryza": 11,
            "tRNADB-CE": 17980,
            "Ghost": 1,
            "MarpolBase": 1,
        }.items():
            with self.subTest(provider=provider):
                self.assertGreaterEqual(actual.get(provider, 0), minimum)
        for provider, feature, tier, regions in [
            ("RegulonDB", "promoter", 1, 1795),
            ("DBTBS", "promoter", 1, 630),
            ("H. volcanii start map", "5utr", 2, 522),
            ("C. elegans DHS reporter panel", "enhancer", 1, 10),
        ]:
            with self.subTest(provider=provider):
                self.assertTrue(
                    self.db.execute(
                        """select 1 from annotation_evidence e
                    join releases r on e.release_id=r.id where provider_id=?
                    and feature_id=? and tier_id=? and regions=?""",
                        (provider, feature, tier, regions),
                    ).fetchone()
                )

    def test_reference_identity(self):
        # Historical labels can disagree with the producer's accession list.
        for ref, t in [("ci4", 1774208), ("GCA_000183065.1", 1774208), ("GCA_000310025.1", 1768030)]:
            taxa = {
                row[0]
                for row in self.db.execute("select ncbi_taxid from releases where assembly_id=?", (ref,))
            }
            self.assertEqual(taxa, {t})
        self.assertFalse(
            self.db.execute("select 1 from releases where assembly_id='GCA_947310255.1'").fetchone()
        )
        self.assertFalse(
            self.db.execute("""select 1 from annotation_evidence e join releases r
            on e.release_id=r.id where r.provider_id='Ensembl' and e.tier_id<=2
            and json_extract(e.context,'$.examples."ref.placement"') like '%ENSB:%'""").fetchone()
        )

    def test_taxids_resolve_to_named_organisms(self):
        from annotations.ncbi_taxa import unspecified

        for (name,) in self.db.execute(
            "select scientific_name from species join primary_species using(ncbi_taxid)"
        ):
            self.assertFalse(unspecified(name), name)

    def test_distinct_species(self):
        self.assertFalse(
            self.db.execute("""select ncbi_taxid,feature_id from annotation_coverage
            group by ncbi_taxid,feature_id having count(*)>1""").fetchall()
        )
        self.assertFalse(
            self.db.execute("select 1 from sqlite_master where name like 'training_%'").fetchone()
        )

    def test_duplicate_child_does_not_silently_disappear(self):
        data = {
            "tasks": [
                {"id": "x", "counts": [{"ordinal": 0}]},
                {"id": "y", "counts": [{"ordinal": 0}]},
            ]
        }
        with self.assertRaisesRegex(ValueError, "Duplicate ordinal in counts"):
            project.unnest(data, "counts", "tasks", "task_id")

    def test_core_and_ancestor_joins(self):
        tables = {r[0] for r in self.db.execute("select name from sqlite_master where type='table'")}
        core = {t for t in tables if not t.startswith("detail_")}
        self.assertEqual(len(core), 17)
        self.assertTrue({"branches", "clades", "species"} <= core)
        self.assertFalse({"settings", "taxon_groups"} & tables)
        tree = project.taxonomy(self.db)
        expected = [
            (ancestor, k)
            for k, c in tree["clades"].items()
            for ancestor in [c["branch"], *tree["branches"][c["branch"]]["ancestors"]]
        ]
        pairs = [tuple(row) for row in self.db.execute("SELECT * FROM branch_clades")]
        self.assertCountEqual(expected, pairs)
        self.assertEqual(len(pairs), len(set(pairs)))
        for k in ("gymnosperms", "grasses"):
            self.assertIn(("land-plants", k), pairs)
        self.assertNotIn(("land-plants", "green-algae"), pairs)
        roots = dict(
            self.db.execute("""
          select b.id,count(*) from branches b join branch_clades c on c.branch_id=b.id
          where b.parent_id is null group by b.id""")
        )
        self.assertEqual(set(roots), {"eukaryotes", "bacteria", "archaea", "viruses"})
        self.assertEqual(sum(roots.values()), len(tree["clades"]))

    def test_parent_cycles_rejected(self):
        self.db.execute("SAVEPOINT cycle")
        try:
            self.db.execute("UPDATE branches SET parent_id='monocots' WHERE id='land-plants'")
            with self.assertRaisesRegex(ValueError, "Cycle"):
                project.validate(self.db)
        finally:
            self.db.execute("ROLLBACK TO cycle")
            self.db.execute("RELEASE cycle")
