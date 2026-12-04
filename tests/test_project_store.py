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
            self.db.execute("select count(*) from holdouts where ncbi_taxid=focal_ncbi_taxid").fetchone()[0], 170
        )
        self.assertEqual(self.db.execute("select count(*) from evaluation_selections").fetchone()[0], 6)
        self.assertEqual(self.db.execute("select count(*) from tasks").fetchone()[0], 742)
        self.assertEqual(self.db.execute("select sum(track_count) from tasks").fetchone()[0], 37130)
        for path, checksum in self.db.execute(
            "select path,sha256 from detail_assets where access='repository'"
        ):
            self.assertEqual(project.sha(project.ROOT / path), checksum)

    def test_distinct_species(self):
        self.assertFalse(
            self.db.execute("""select ncbi_taxid,feature_id from annotation_coverage
            group by ncbi_taxid,feature_id having count(*)>1""").fetchall()
        )
        self.assertEqual(self.db.execute("select count(*) from training_mixtures").fetchone()[0], 0)

    def test_duplicate_child_does_not_silently_disappear(self):
        data = {"tasks": [
            {"id": "x", "counts": [{"ordinal": 0}]},
            {"id": "y", "counts": [{"ordinal": 0}]},
        ]}
        with self.assertRaisesRegex(ValueError, "Duplicate ordinal in counts"):
            project.unnest(data, "counts", "tasks", "task_id")

    def test_core_and_ancestor_joins(self):
        tables = {r[0] for r in self.db.execute("select name from sqlite_master where type='table'")}
        core = {t for t in tables if not t.startswith("detail_")}
        self.assertEqual(len(core), 20)
        self.assertTrue({"branches","clades","species"} <= core)
        self.assertFalse({"settings","taxon_groups"} & tables)
        tree = project.taxonomy(self.db)
        expected = [(ancestor,k) for k,c in tree["clades"].items()
                    for ancestor in [c["branch"],*tree["branches"][c["branch"]]["ancestors"]]]
        pairs = [tuple(row) for row in self.db.execute("SELECT * FROM branch_clades")]
        self.assertCountEqual(expected,pairs)
        self.assertEqual(len(pairs),len(set(pairs)))
        for k in ("gymnosperms","grasses"):
            self.assertIn(("land-plants",k),pairs)
        self.assertNotIn(("land-plants","green-algae"),pairs)
        self.assertEqual(dict(self.db.execute("""
          select b.id,count(*) from branches b join branch_clades c on c.branch_id=b.id
          where b.parent_id is null group by b.id""")),
          {"eukaryotes":57,"bacteria":25,"archaea":3,"viruses":2})

    def test_parent_cycles_rejected(self):
        self.db.execute("SAVEPOINT cycle")
        try:
            self.db.execute("UPDATE branches SET parent_id='monocots' WHERE id='land-plants'")
            with self.assertRaisesRegex(ValueError,"Cycle"):
                project.validate(self.db)
        finally:
            self.db.execute("ROLLBACK TO cycle")
            self.db.execute("RELEASE cycle")
