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
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 9:
            from reference_catalog import migrate

            migrate(other)
        sql = "select name,sql from sqlite_master where sql is not null order by name"
        self.assertEqual(list(map(tuple, self.db.execute(sql))), list(other.execute(sql)))
        self.assertFalse(
            self.db.execute("select name from sqlite_master where name like 'split_%'").fetchone()
        )
        project.validate(self.db)

    def test_tier_examples_and_provider_scope(self):
        from site_payload import payload

        atlas = payload("annotation-evidence")
        counts = {
            (p, rule): n for p, rule, n in self.db.execute("""
            SELECT r.provider_id, j.key, count(DISTINCT e.ncbi_taxid)
            FROM annotation_evidence e JOIN releases r ON e.release_id=r.id,
                 json_each(e.context,'$.why') j
            WHERE e.ncbi_taxid IN (SELECT ncbi_taxid FROM primary_species)
            GROUP BY r.provider_id,j.key""")
        }
        self.assertEqual(counts, {
            (p, rule): n for p, d in atlas["providers"].items()
            for rule, n in d["ruleCounts"].items()
        })
        for tier in atlas["tiers"]:
            cases = tier["examples"]
            ranked = sorted(
                (n for (_, k), n in counts.items() if atlas["rules"][k][2] == tier["id"]),
                reverse=True,
            )
            # Include the four most frequent cases, even when more examples are chosen.
            self.assertEqual([ex["count"] for ex in cases[:4]], ranked[:4])
            for ex in cases:
                self.assertEqual(ex["count"], counts[ex["provider"], ex["rule"]])
        for p, ns, nc in self.db.execute("""
            SELECT r.provider_id,count(DISTINCT e.ncbi_taxid),count(DISTINCT s.taxon_id)
            FROM annotation_evidence e JOIN releases r ON r.id=e.release_id
            JOIN primary_species s ON s.ncbi_taxid=e.ncbi_taxid GROUP BY r.provider_id"""):
            d = atlas["providers"][p]
            self.assertEqual((d["speciesCount"], len(d["taxa"])), (ns, nc))
            self.assertEqual(d["single"] is not None, ns == 1)

    def test_carbon_benchmark_scope(self):
        from scripts.annotations.carbon_policy import benchmark_applies

        self.assertTrue(benchmark_applies("plant", 1, False))
        for group, code, warning in [
            ("plant", 1, None), ("plant", 1, True), ("plant", 6, False),
            ("unknown", 1, False),
        ]:
            self.assertFalse(benchmark_applies(group, code, warning))
        import json
        for meta, rule in self.db.execute("""
                SELECT provenance, decision_id FROM releases JOIN annotation_evidence
                  ON releases.id=release_id WHERE provider_id='Carbon-A' AND tier_id < 4"""):
            m = json.loads(meta)
            self.assertIsInstance(m["genetic_code_confidence_warning"], bool)
            self.assertTrue(any(url.endswith("metadata.json") for url in m["inputs"]))
            self.assertEqual(benchmark_applies(m["division"], m["genetic_code"],
                                               m["genetic_code_confidence_warning"]),
                             rule in ("carbon.pass", "carbon.below"))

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
        self.assertEqual(self.db.execute("select count(*) from tasks").fetchone()[0], 797)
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

    def test_core_and_hierarchy_joins(self):
        tables = {r[0] for r in self.db.execute("select name from sqlite_master where type='table'")}
        core = {t for t in tables if not t.startswith("detail_")}
        exact = self.db.execute("PRAGMA user_version").fetchone()[0] == 9
        self.assertEqual(len(core), 23 + exact)
        self.assertEqual("annotation_files" in core, exact)
        self.assertTrue({"domains", "divisions", "branches", "taxa", "species"} <= core)
        self.assertTrue({"taxonomy_node_refs", "taxonomy_tags", "taxonomy_node_tags", "taxonomy_notes"} <= core)
        self.assertFalse({"settings", "taxon_groups", "clades"} & tables)
        tree = project.taxonomy(self.db)
        rows = self.db.execute("""
            SELECT s.ncbi_taxid, t.id, b.id, d.id, x.id FROM species s
            JOIN taxa t ON t.id=s.taxon_id JOIN branches b ON b.id=t.branch_id
            JOIN divisions d ON d.id=b.division_id JOIN domains x ON x.id=d.domain_id
        """).fetchall()
        self.assertEqual(len(rows), self.db.execute("SELECT count(*) FROM species").fetchone()[0])
        self.assertEqual(len(rows), len({r[0] for r in rows}))
        self.assertEqual({r[2] for r in rows}, set(tree["branches"]))
        self.assertEqual({r[3] for r in rows}, set(tree["divisions"]))
        self.assertEqual({r[4] for r in rows}, set(tree["domains"]))
        for _, t, b, d, x in rows:
            self.assertEqual(tree["taxa"][t]["branch"], b)
            self.assertEqual(tree["branches"][b]["division"], d)
            self.assertEqual(tree["divisions"][d]["domain"], x)
        self.assertEqual(tree["taxa"]["grasses"]["branch"], "monocots")
        self.assertEqual(tree["taxa"]["green-algae"]["branch"], "other-plants")

    def test_split_ungulate_taxon(self):
        decisions = project.config(self.db, "atlas")["decisions"]
        self.assertEqual(decisions["ungulates"], {"ID": 9823, "OD": 9913})
        self.assertNotIn("ID", decisions["cetaceans"])
        self.assertEqual(dict(self.db.execute("""
            SELECT p.taxon_id, count(*) FROM primary_species p
            WHERE p.taxon_id IN ('ungulates','cetaceans') GROUP BY p.taxon_id
        """)), {"ungulates":129,"cetaceans":51})
