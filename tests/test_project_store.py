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
            on r.id=e.release_id where e.taxid!=r.taxid""").fetchall()
        )
        self.assertEqual(
            self.db.execute("select count(*) from holdouts where taxid=focal_taxid").fetchone()[0], 170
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
            self.db.execute("""select taxid,feature_id from annotation_coverage
            group by taxid,feature_id having count(*)>1""").fetchall()
        )
        self.assertEqual(self.db.execute("select count(*) from training_mixtures").fetchone()[0], 0)

    def test_duplicate_child_does_not_silently_disappear(self):
        data = {"tasks": [
            {"id": "x", "counts": [{"ordinal": 0}]},
            {"id": "y", "counts": [{"ordinal": 0}]},
        ]}
        with self.assertRaisesRegex(ValueError, "Duplicate ordinal in counts"):
            project.unnest(data, "counts", "tasks", "task_id")
