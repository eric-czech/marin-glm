"""Independent fixture checks for the public reference-catalog contract."""

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reference_catalog import (
    AnnotationFile,
    Placement,
    PrimaryAssembly,
    artifact_path,
    migrate,
    stage_release,
    validate_release,
)

DIGEST = "a" * 64
REVISION = "b" * 40


def empty_catalog():
    con = sqlite3.connect(":memory:")
    con.executescript((ROOT / "data/schema.sql").read_text())
    con.executescript("""
        INSERT INTO domains VALUES ('e','Eukaryotes',0);
        INSERT INTO divisions VALUES ('d','e','Division',0);
        INSERT INTO branches VALUES ('b','d','Branch',0);
        INSERT INTO taxa VALUES ('c','b','Taxon','',0);
        INSERT INTO species(ncbi_taxid,scientific_name,taxon_id)
        VALUES (1,'One','c'),(2,'Two','c'),(3,'Three','c'),(4,'Published only','c'),(5,'Registry only','c');
        INSERT INTO assemblies VALUES (1,'v1','Build'),(2,'v1','Build'),(3,'v1','Build'),(2,'v2','Other build');
        INSERT INTO providers VALUES ('p','Provider','',NULL);
        INSERT INTO releases(id,provider_id,ncbi_taxid,assembly_id,name,producer,url)
        VALUES ('r1','p',1,'v1','First','p','source'),('r2','p',2,'v1','Second','p','source'),
               ('r3','p',3,'v1','Third','p','source');
        INSERT INTO functional_classes VALUES ('cds','CDS','transcript',1,''),
                                              ('intron','Intron','transcript',2,'');
        INSERT INTO evidence_tiers VALUES (2,'T2','','[]'),(4,'T4','','[]');
        INSERT INTO annotation_decisions VALUES ('yes',1,2,'{}','',''),('no',1,4,'{}','',''),('alternate',1,2,'{}','',''),('unrelated',1,2,'{}','','');
        INSERT INTO annotation_evidence(id,ncbi_taxid,feature_id,release_id,tier_id,decision_id,regions,context)
        VALUES (11,1,'cds','r1',2,'yes',4,'{"why":{"yes":1,"alternate":1}}'),(12,1,'intron','r1',2,'yes',1,'{}'),
               (21,2,'cds','r2',2,'yes',2,'{}'),(31,3,'cds','r3',2,'yes',1,'{}'),
               (13,1,'cds','r1',4,'no',0,'{}');
        INSERT INTO detail_documents(id,title,kind,url,retrieved) VALUES ('d','Source','paper','url','2026-12-01');
        INSERT INTO detail_citations VALUES ('c','d','loc','url','paper','source','2026-12-01');
        INSERT INTO tasks VALUES ('[]','[]','[]','[]','[]','{}',0,'t','t','d','target','','type','basis','public','c',NULL,'','');
        INSERT INTO task_targets VALUES (4,'[]','target','t',NULL,'paper','c','{}','','','','{}');
        INSERT INTO holdout_policies VALUES ('p','Policy');
        INSERT INTO holdouts VALUES (1,1,'p','ID',5,1);
    """)
    con.commit()
    return con


class ReferenceCatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        table = pa.table(
            {
                "sequence": ["chrA"],
                "length": [12],
                "upper_case_sequence_sha256": [DIGEST],
                "assembly_role": ["Primary"],
            }
        )
        self.seq_path, self.seq_digest = self.write_parquet("sequences", [table])
        self.primary = [self.assembly(1), self.assembly(3)]
        self.rows = [
            self.row(1, "cds"),
            self.row(1, "cds", rule="alternate"),
            self.row(1, "intron"),
        ]
        self.files = self.make_files([self.rows])
        self.receipt = self.receipt_file(
            [
                {
                    "ncbi_taxid": 2,
                    "reason": "No verified reference",
                    "findings": [
                        {
                            "releases": {"r2": "v1"},
                            "source": "https://example.org/builds/v1",
                            "finding": "The provider names v1 but publishes only the v2 reference genome.",
                        }
                    ],
                }
            ]
        )
        self.loss_files = {}
        for third_loss in (0, 2):
            rows = []
            for taxid, feature, n in [
                (1, "cds", 2),
                (1, "intron", 1),
                (3, "cds", third_loss),
            ]:
                rows.extend(
                    self.row(taxid, feature)
                    | {"reason": "alignment gap", "record_id": f"r-{i}"}
                    for i in range(n)
                )
            sink = pa.BufferOutputStream()
            pq.write_table(pa.Table.from_pylist(rows), sink)
            self.loss_files[third_loss] = self.detail_file(
                "placement-detail", "parquet", sink.getvalue().to_pybytes()
            )

    def detail_file(self, directory, suffix, data):
        digest = hashlib.sha256(data).hexdigest()
        relative = f"data/support/local/references/{directory}/{digest}.{suffix}"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return relative

    def receipt_file(self, rows):
        return self.detail_file("reconciliation", "json", json.dumps(rows).encode())

    def database(self):
        import hub_store

        db = empty_catalog()
        db.execute("UPDATE releases SET sha256=?", (DIGEST,))
        for path in (self.root / "data/support/local/references").glob("*/*"):
            name = f"{path.parent.name}/{path.name}"
            db.execute(
                """INSERT INTO detail_assets(path,access,sha256,bytes,hub_url)
                         VALUES(?, 'hf-private', ?, ?, ?)""",
                (
                    str(path.relative_to(self.root)),
                    path.stem,
                    path.stat().st_size,
                    hub_store.locator("private", REVISION, name),
                ),
            )
        db.execute(
            "INSERT INTO detail_settings VALUES ('reference_omissions',?)",
            (json.dumps([self.receipt]),),
        )
        db.commit()
        return db

    def write_parquet(self, kind, groups):
        buf = pa.BufferOutputStream()
        with pq.ParquetWriter(buf, groups[0].schema) as writer:
            for g in groups:
                writer.write_table(g)
        data = buf.getvalue().to_pybytes()
        digest = hashlib.sha256(data).hexdigest()
        relative = artifact_path(kind, digest)
        dest = self.root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return relative, digest

    def assembly(self, t, a="v1"):
        return PrimaryAssembly(
            t,
            a,
            f"https://example.org/releases/one/{t}/{a}.fa.gz",
            DIGEST,
            self.seq_path,
            self.seq_digest,
        )

    def row(self, t, feature, rule="yes"):
        return {
            "ncbi_taxid": t,
            "assembly_id": "v1",
            "release_id": f"r{t}",
            "feature_id": feature,
            "tier_id": 2,
            "decision_id": rule,
            "sequence": "chrA",
            "start": 1,
            "end": 5,
            "strand": "+",
            "record_id": "fixture",
            "parent_id": "fixture-parent",
        }

    def make_files(self, groups, claims=None):
        tables = [pa.Table.from_pylist(group) for group in groups]
        path, digest = self.write_parquet("annotations", tables)
        if claims is None:
            claims = [(g[0]["ncbi_taxid"], g[0]["assembly_id"], len(g)) for g in groups]
        return [
            AnnotationFile(path, index, t, a, digest, n)
            for index, (t, a, n) in enumerate(claims)
        ]

    def spec(self, **overrides):
        values = {
            "project_root": self.root,
            "version": "1",
            "release_date": "2026-12-07",
            "references": self.primary,
            "assembly_choices": {1: "v1", 2: None, 3: "v1"},
            "files": self.files,
            "evidence_counts": [(11, 2), (12, 1), (31, 0)],
        }
        spec = values | overrides
        pairs = spec.pop("evidence_counts")
        # These input counts represent original source parts before placement.
        # The same locus may occur under multiple source records.
        inputs = {11: 4, 12: 2, 31: 2, 13: 1, 21: 2}
        detail = self.loss_files[0 if dict(pairs).get(31) == 2 else 2]
        spec.setdefault(
            "placements",
            [
                Placement(
                    id,
                    n,
                    inputs[id],
                    DIGEST,
                    {"alignment gap": inputs[id] - n} if inputs[id] > n else {},
                    detail if inputs[id] > n else None,
                )
                for id, n in pairs
            ],
        )
        return spec

    def test_sequence_must_exist_and_contain_the_interval_on_the_primary(self):
        for change in [
            {"sequence": "Un"},
            {"start": -1},
            {"start": 5, "end": 5},
            {"start": 6, "end": 5},
            {"end": 13},
        ]:
            files = self.make_files([[r | change for r in self.rows]])
            with self.subTest(change=change), self.database() as db:
                with self.assertRaisesRegex(
                    ValueError, "verified molecule dictionary|half-open interval"
                ):
                    stage_release(db, **self.spec(files=files))
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        files = self.make_files([[r | {"start": 11, "end": 12} for r in self.rows]])
        with self.database() as db:
            stage_release(db, **self.spec(files=files))

    def test_strand_and_source_identity_checked_in_annotation_rows(self):
        for change, error in [
            ({"strand": "."}, "Invalid feature strand"),
            ({"strand": None}, "Missing provenance"),
            ({"record_id": "   "}, "Empty source record identifier"),
            ({"record_id": None}, "Missing provenance"),
        ]:
            files = self.make_files([[self.rows[0] | change, *self.rows[1:]]])
            with self.subTest(change=change), self.database() as db:
                with self.assertRaisesRegex(ValueError, error):
                    stage_release(db, **self.spec(files=files))
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        rows = [
            self.rows[0] | {"strand": "-", "parent_id": None},
            self.rows[1] | {"strand": "unknown"},
            self.rows[2],
        ]
        files = self.make_files([rows])
        with self.database() as db:
            stage_release(db, **self.spec(files=files))

        parentless = [{k: v for k, v in row.items() if k != "parent_id"} for row in rows]
        files = self.make_files([parentless])
        with self.database() as db:
            with self.assertRaisesRegex(ValueError, "Missing parent_id for transcript"):
                stage_release(db, **self.spec(files=files))
        standalone = [row | {"feature_id": "rrna"} for row in parentless]
        only_rna = self.make_files([standalone])
        transcript = self.make_files([[self.row(3, "cds")]])
        files = [*only_rna, *transcript]
        with self.database() as db:
            # The first species' transcript geometry doubles as synthetic standalone RNA.
            db.execute("INSERT INTO functional_classes VALUES ('rrna','rRNA','rna',3,'')")
            db.execute("DELETE FROM annotation_evidence WHERE id=12")
            db.execute("UPDATE annotation_evidence SET feature_id='rrna', regions=3 WHERE id=11")
            first, _, last = self.spec()["placements"]
            complete = first._replace(accepted=3, source_parts=3, dropped={}, loss_file=None)
            complete_third = last._replace(accepted=1, source_parts=1, dropped={}, loss_file=None)
            stage_release(db, **self.spec(files=files, placements=[complete, complete_third]))

    def test_cds_phase_must_be_valid_and_belong_to_a_coding_feature(self):
        rows = [row | {"cds_phase": None} for row in self.rows]
        coding = next(i for i, row in enumerate(rows) if row["feature_id"] == "cds")
        intron = next(i for i, row in enumerate(rows) if row["feature_id"] == "intron")
        rows[coding]["cds_phase"] = 2
        with self.database() as db:
            stage_release(db, **self.spec(files=self.make_files([rows])))
        for index, phase in ((coding, 3), (intron, 0)):
            broken = [dict(r) for r in rows]
            broken[index]["cds_phase"] = phase
            with self.subTest(index=index, phase=phase), self.database() as db:
                with self.assertRaisesRegex(ValueError, "Invalid CDS phase"):
                    stage_release(db, **self.spec(files=self.make_files([broken])))

    def test_distribution_choice_distinguishes_svevo_products_under_the_same_accession(
        self,
    ):
        import project
        from reference_catalog import _check_primary_distributions

        with self.database() as db:
            migrate(db)
            r = json.loads(
                (project.RESEARCH / "catalog/svevo-assembly-sequences.json").read_text()
            )
            t, a = r["ncbi_taxid"], r["assembly_accession"]
            correct = r["assembly_products"][r["primary_product"]]
            wrong_url = r["assembly_products"]["ensembl_genomic_fasta"]["url"]
            # Create an independent species with the measured wheat pins.
            db.execute(
                "INSERT INTO species(ncbi_taxid,scientific_name,taxon_id) VALUES(?,?,'c')",
                (t, "Triticum turgidum"),
            )
            db.execute(
                "INSERT INTO assemblies(ncbi_taxid,id,fasta_url,fasta_sha256,sequence_manifest_sha256) VALUES (?,?,?,?,?)",
                (
                    t,
                    a,
                    correct["url"],
                    correct["compressed_file_sha256"],
                    correct["sequence_manifest_sha256"],
                ),
            )
            db.execute(
                "UPDATE species SET primary_assembly_id=? WHERE ncbi_taxid=?", (a, t)
            )
            _check_primary_distributions(db)
            db.execute(
                "INSERT INTO detail_assets(path,access,sha256,bytes,hub_url) VALUES(?,?,?,?,?)",
                (
                    "data/support/local/references/source/wrong.fna.gz",
                    "hf-private",
                    correct["compressed_file_sha256"],
                    correct["bytes"],
                    wrong_url,
                ),
            )
            # Even a contradictory registry entry cannot relabel the known 15-sequence product.
            for field, invalid, message in [
                ("fasta_sha256", "f" * 64, "verified FASTA or molecule dictionary"),
                (
                    "sequence_manifest_sha256",
                    "e" * 64,
                    "verified FASTA or molecule dictionary",
                ),
                ("fasta_url", wrong_url, "Known different FASTA distribution"),
            ]:
                with self.subTest(field=field):
                    db.execute("SAVEPOINT invalid")
                    db.execute(
                        f"UPDATE assemblies SET {field}=? WHERE ncbi_taxid=? AND id=?",
                        (invalid, t, a),
                    )
                    with self.assertRaisesRegex(ValueError, message):
                        _check_primary_distributions(db)
                    db.execute("ROLLBACK TO invalid")
                    db.execute("RELEASE invalid")
            mirror = (
                f"https://huggingface.co/datasets/o/d/resolve/{REVISION}/wheat.fna.gz"
            )
            db.execute(
                "UPDATE assemblies SET fasta_url=? WHERE ncbi_taxid=? AND id=?",
                (mirror, t, a),
            )
            db.execute(
                "INSERT INTO detail_assets(path,access,sha256,bytes,hub_url) VALUES(?,?,?,?,?)",
                (
                    "data/support/local/references/source/wheat.fna.gz",
                    "hf-private",
                    correct["compressed_file_sha256"],
                    correct["bytes"],
                    mirror,
                ),
            )
            _check_primary_distributions(db)
            db.execute("UPDATE detail_assets SET bytes=1 WHERE hub_url=?", (mirror,))
            with self.assertRaisesRegex(ValueError, "Unverified mirror"):
                _check_primary_distributions(db)

    def test_missing_distribution_receipt_stops_staging(self):
        from unittest.mock import patch

        with self.database() as db, patch("project.RESEARCH", self.root):
            with self.assertRaises(FileNotFoundError):
                stage_release(db, **self.spec())
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)

    def test_only_known_nonprimary_target_sequences_prevent_staging(self):
        # KI270803.1 is the alternate GRCh38 sequence hit by real hg19 regulatory assertions.
        for accession, role, unit, reject in [
            ("KI270803.1", "alt-scaffold", "ALT_REF_LOCI_1", True),
            ("fix", "fix-patch", None, True),
            ("novel", "novel-patch", None, True),
            ("mitochondrion", "assembled-molecule", "non-nuclear", True),
            ("KI270706.1", "unlocalized-scaffold", "Primary Assembly", False),
            ("unit-only", None, "ALT_REF_LOCI_2", True),
            ("without-metadata", None, None, False),
        ]:
            with self.subTest(accession=accession):
                values = {"sequence": [accession, "unused-alt"], "length": [12, 10]}
                if role is not None:
                    values["assembly_role"] = [role, "alt-scaffold"]
                if unit is not None:
                    values["assembly_unit"] = [unit, "ALT_REF_LOCI_1"]
                self.seq_path, self.seq_digest = self.write_parquet(
                    "sequences", [pa.table(values)]
                )
                references = [self.assembly(1), self.assembly(3)]
                files = self.make_files(
                    [[r | {"sequence": accession} for r in self.rows]]
                )
                with self.database() as db:
                    kw = self.spec(references=references, files=files)
                    if reject:
                        with self.assertRaisesRegex(
                            ValueError, "Accepted interval on nonprimary sequence"
                        ):
                            stage_release(db, **kw)
                        self.assertEqual(
                            db.execute("PRAGMA user_version").fetchone()[0], 8
                        )
                    else:
                        stage_release(db, **kw)
                        self.assertEqual(
                            db.execute(
                                "SELECT sum(intervals) FROM annotation_files"
                            ).fetchone()[0],
                            3,
                        )

    def test_reference_files_loaded_only_while_their_bytes_are_needed(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        import hub_store
        from annotations.reference_totals import store_window_totals

        with self.database() as db:
            blobs = {}
            for relative in (self.seq_path, self.files[0].path):
                path = self.root / relative
                name = path.relative_to(
                    self.root / "data/support/local/references"
                ).as_posix()
                blobs[name] = path.read_bytes()
                path.unlink()
            calls = []
            cache = (self.root / "data/support/cache/hub").resolve()

            def restore(api, *, repo_id, private, revision, asset):
                self.assertEqual(
                    (repo_id, private, revision),
                    (hub_store.REPOS["private"], True, REVISION),
                )
                self.assertTrue(asset.local_path.is_relative_to(cache))
                self.assertFalse(
                    any(cache.rglob("*.parquet")), "previous file still occupies disk"
                )
                asset.local_path.write_bytes(blobs[asset.remote_path])
                calls.append(asset.remote_path)
                return asset.local_path

            with (
                patch.dict(
                    sys.modules, {"huggingface_hub": SimpleNamespace(HfApi=object)}
                ),
                patch("hub_assets.restore_asset", side_effect=restore),
            ):
                stage_release(db, **self.spec())
                self.assertEqual(len(calls), 2)
                self.assertEqual(list(cache.iterdir()), [])
                # Catalog checks for public pages must never fetch interval data.
                validate_release(db)
                self.assertEqual(len(calls), 2)
                counts = store_window_totals(db, self.root)
                self.assertEqual(counts["ID"]["2"]["counts"]["8192"], [1, 12])
                self.assertEqual(list(cache.iterdir()), [])

                def interrupt(taxid, lengths, features, batches, *, assembly_id):
                    next(batches)
                    raise RuntimeError("interrupted during interval validation")

                with patch(
                    "annotations.reference_totals.count_species_windows",
                    side_effect=interrupt,
                ):
                    try:
                        store_window_totals(db, self.root)
                    except RuntimeError as exc:
                        # The traceback still owns the consumer's generator references.
                        self.assertIn("interrupted", str(exc))
                        self.assertEqual(list(cache.iterdir()), [])
                    else:
                        self.fail("Interrupted count unexpectedly succeeded")

                name = next(k for k in blobs if k.startswith("annotations/"))
                blobs[name] += b"changed"
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    stage_release(db, **self.spec(version="2"))
                self.assertEqual(list(cache.iterdir()), [])
                self.assertIn(
                    '"version": "1"',
                    db.execute(
                        "SELECT value FROM detail_settings WHERE key='reference_release'"
                    ).fetchone()[0],
                )
                self.assertFalse((self.root / self.seq_path).exists())
                self.assertFalse((self.root / self.files[0].path).exists())

    def test_window_summary_joins_roles_after_measurement(self):
        from annotations.reference_totals import (
            reference_counts,
            store_window_totals,
            summarize_species,
        )

        with self.database() as db:
            stage_release(db, **self.spec())

            def deny_policy(action, arg1, arg2, dbname, trigger):
                blocked = action == sqlite3.SQLITE_READ and arg1 in (
                    "holdouts",
                    "evaluation_selections",
                    "detail_data_licenses",
                )
                return sqlite3.SQLITE_DENY if blocked else sqlite3.SQLITE_OK

            db.set_authorizer(deny_policy)
            counts = list(reference_counts(db, self.root))
            db.set_authorizer(None)
            first = store_window_totals(db, self.root)
            self.assertEqual(first["ID"]["2"]["counts"]["8192"], [1, 12])
            self.assertEqual(first["ID"]["2"]["by_division"]["d"]["counts"]["8192"], [1, 12])
            self.assertEqual(first["unmapped"]["3"]["by_division"]["d"]["total_species"], 3)
            self.assertEqual(first["unmapped"]["3"]["total_species"], 3)
            self.assertEqual(first["unmapped"]["3"]["species"], 0)
            db.execute("UPDATE holdouts SET role='OD'")
            self.assertEqual(counts, list(reference_counts(db, self.root)))
            changed = summarize_species(db, counts)
            self.assertEqual(changed["OD"]["2"]["counts"], first["ID"]["2"]["counts"])
            with self.assertRaisesRegex(ValueError, "Missing window counts"):
                summarize_species(db, counts[:1])
            with self.assertRaisesRegex(ValueError, "repeated reference species"):
                summarize_species(db, counts + counts)

    def test_new_release_can_only_use_its_own_site_counts(self):
        import project
        from annotations.reference_totals import store_window_totals

        with self.database() as db:
            db.execute("INSERT INTO detail_settings VALUES ('window_counts','{}')")
            stage_release(db, **self.spec())
            with self.assertRaisesRegex(ValueError, "no measured window totals"):
                project.reference_volumes(db)
            totals = store_window_totals(db, self.root)
            release, actual = project.reference_volumes(db)
            self.assertEqual(actual, totals)
            self.assertEqual(release["version"], "1")
            with db:
                db.execute(
                    "UPDATE detail_assets SET hub_url=replace(hub_url,?,'main') WHERE path=?",
                    (REVISION, self.seq_path),
                )
                with self.assertRaises(ValueError):
                    project.reference_volumes(db)
                db.execute(
                    "DELETE FROM detail_assets WHERE path=?", (self.files[0].path,)
                )
                with self.assertRaisesRegex(ValueError, "no matching immutable"):
                    project.reference_volumes(db)
            import json

            measured = json.loads(
                db.execute("SELECT context FROM species WHERE ncbi_taxid=1").fetchone()[
                    0
                ]
            )
            self.assertEqual(
                measured["reference_features"]["cds"], [[0, 0], [1, 0], [1, 0]]
            )
            stage_release(db, **self.spec(version="2"))
            with self.assertRaisesRegex(ValueError, "no measured window totals"):
                project.reference_volumes(db)

    def test_internal_reference_files_use_the_same_release_checks(self):
        import project
        from annotations.reference_totals import store_window_totals

        with self.database() as db:
            db.execute("""UPDATE detail_assets SET access='local',hub_url=NULL
                          WHERE path IN (?,?)""", (self.files[0].path, self.loss_files[2]))
            stage_release(db, **self.spec())
            totals = store_window_totals(db, self.root)
            self.assertEqual(project.reference_volumes(db)[1], totals)
            (self.root / self.loss_files[2]).unlink()
            with self.assertRaises(FileNotFoundError):
                stage_release(db, **self.spec(version="2"))

    def test_only_catalog_vetted_omissions_can_reconcile_species(self):
        # A coordinate-processing job cannot make all its outstanding work disappear.
        with self.database() as db:
            db.execute("DELETE FROM detail_settings WHERE key='reference_omissions'")
            with self.assertRaisesRegex(ValueError, "missing reference decision"):
                stage_release(db, **self.spec(references=[], files=[], placements=[]))
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (8,))

        checked = {
            "releases": {"r2": "v1"},
            "source": "https://archive.example/builds/one",
            "finding": "Only v2 is available.",
        }
        genuine = {
            "ncbi_taxid": 2,
            "reason": "No verified reference",
            "findings": [checked],
        }
        for changed in (
            genuine | {"reason": "unprocessed"},
            genuine | {"reason": "pending file"},
            genuine | {"findings": [checked | {"releases": {"r1": "v1"}}]},
            genuine | {"findings": [checked | {"source": ""}]},
            genuine | {"findings": [checked | {"releases": {"r2": "wrong-build"}}]},
            genuine | {"findings": [checked | {"finding": ""}]},
            genuine | {"ncbi_taxid": 4},
        ):
            with self.subTest(changed=changed):
                self.receipt = self.receipt_file([changed])
                with self.database() as db, self.assertRaises(ValueError):
                    stage_release(db, **self.spec())
        self.receipt = self.receipt_file([genuine])
        with self.database() as db:
            stage_release(db, **self.spec())
            # A new release invalidates the old omission even on an offline site build.
            db.execute(
                "INSERT INTO releases(id,ncbi_taxid,provider_id,name,producer,url,assembly_id) VALUES('r2-new',2,'p','another','p','source','v1')"
            )
            db.execute("""INSERT INTO annotation_evidence(id,ncbi_taxid,release_id,feature_id,tier_id,decision_id,regions,context)
                          VALUES(22,2,'r2-new','cds',2,'yes',1,'{}')""")
            with self.assertRaisesRegex(ValueError, "does not cover source"):
                validate_release(db)

    def test_loss_assembly_accession_is_proved_for_the_original_release(self):
        from annotations.reference_batch import load_reconciled_batch

        accession = "GCA_005887515.1"
        summary = self.receipt_file({"releases": [{
            "release_id": "r3", "ncbi_taxid": 3, "source_assembly_id": accession,
            "assembly_id": "v1", "source_url": "source", "source_sha256": DIGEST,
            "source_metadata": {
                "provider": "RNAcentral", "release_id": "r3", "ncbi_taxid": 3,
                "published_source_assembly_name": "v1", "source": accession,
                "source_annotation_sha256": DIGEST, "source_assembly_report_sha256": "c" * 64,
            },
            "evidence": [{"id": 31, "feature_id": "cds", "tier_id": 2, "accepted": 0, "eligible_parts": 2}],
            "source_eligible_parts": 2, "accepted": 0,
        }]})
        root = Path("data/support/local/references")
        rows = pq.read_table(self.root / self.loss_files[2]).to_pylist()
        for original, other, succeeds in [
            (accession, "v1", True),
            ("v1", "v1", True),
            ("GCA_005887515.2", "v1", False),
            (accession, accession, False),  # Only r3 has this verified crosswalk.
        ]:
            with self.subTest(original=original, other=other):
                sink = pa.BufferOutputStream()
                pq.write_table(pa.Table.from_pylist([
                    row | {"assembly_id": original if row["release_id"] == "r3" else other}
                    for row in rows
                ]), sink)
                loss = self.detail_file("placement-detail", "parquet", sink.getvalue().to_pybytes())
                placements = [p._replace(loss_file=loss) for p in self.spec()["placements"]]
                raw = placements[-1]._asdict()
                raw.pop("loss_assembly_proof")
                stage = self.receipt_file({
                    "public_summary_sha256": Path(summary).stem,
                    "stage_inputs": {"references": [], "files": [], "placements": [raw]},
                })
                with self.database() as db:
                    batch = load_reconciled_batch(db, self.root, str(Path(stage).relative_to(root)))
                    placements[-1], = batch.placements
                    self.assertEqual(placements[-1].loss_assembly_proof, str(Path(summary).relative_to(root)))
                    if succeeds:
                        stage_release(db, **self.spec(placements=placements))
                    else:
                        with self.assertRaisesRegex(ValueError, "Physical placement losses disagree"):
                            stage_release(db, **self.spec(placements=placements))

    def test_paired_loss_uses_original_assembly_and_exclusive_sequence_end(self):
        from reference_catalog import _verify_loss_files

        published = "GCF_003984885.1"
        original = "GCA_003984885.2"
        dictionary, digest = self.write_parquet("sequences", [pa.table({
            "sequence": ["alternate"], "length": [5],
        })])
        proof = self.receipt_file({"releases": [{
            "release_id": "r3", "ncbi_taxid": 3, "source_assembly_id": original,
            "source_assembly_alias": published, "source_url": "source", "source_sha256": DIGEST,
            "source_metadata": {
                "provider": "TOGA",
                "ncbi_paired_coordinate_source": {
                    "release_id": "r3", "ncbi_taxid": 3, "source_annotation_sha256": DIGEST,
                    "source_dictionary": str(Path(dictionary).relative_to("data/support/local/references")),
                    "source_dictionary_sha256": digest,
                    "provider_overview": {"sha256": DIGEST, "row": {
                        "Assembly name": "Original build", "NCBI accession / source": published,
                        "Species Taxonomy ID": "3",
                    }},
                    "assemblies": {
                        own: {"paired_accession": paired, "ncbi_taxid": 3,
                              "assembly_report_sha256": DIGEST, "fasta_sha256": DIGEST}
                        for own, paired in [(published, original), (original, published)]
                    },
                },
            },
        }]})
        for assembly, sequence, end, error in (
            (original, "alternate", 5, None),
            (original, "alternate", 6, "outside paired source sequence"),
            (original, "absent", 5, "outside paired source sequence"),
            (published, "alternate", 5, "differs from paired source"),
        ):
            with self.subTest(assembly=assembly, sequence=sequence, end=end):
                sink = pa.BufferOutputStream()
                pq.write_table(pa.Table.from_pylist([
                    self.row(3, "cds") | {
                        "assembly_id": assembly, "sequence": sequence, "start": 4,
                        "end": end, "strand": "-", "reason": "ambiguous alignment",
                    },
                ]), sink)
                loss = self.detail_file("placement-detail", "parquet", sink.getvalue().to_pybytes())
                context = {"reference_placement": {
                    "loss_file": loss, "dropped": {"ambiguous alignment": 1},
                    "loss_assembly_proof": str(Path(proof).relative_to("data/support/local/references")),
                    "source_sha256": DIGEST,
                }}
                with self.database() as db:
                    db.execute("INSERT INTO assemblies VALUES (3,?,?)", (published, "Published build"))
                    db.execute("UPDATE releases SET assembly_id=? WHERE id='r3'", (published,))
                    db.execute("UPDATE annotation_evidence SET context=? WHERE id=31", (json.dumps(context),))
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            _verify_loss_files(db, self.root.resolve())
                    else:
                        _verify_loss_files(db, self.root.resolve())

    def test_measured_loss_requires_original_fingerprint_and_matching_source_parts(
        self,
    ):
        zero = self.spec()["placements"][-1]
        for changed in (
            zero._replace(source_sha256="c" * 64),
            zero._replace(loss_file=None),
            zero._replace(loss_file=self.loss_files[0]),
            zero._replace(dropped={"unprocessed": 2}),
        ):
            with (
                self.subTest(changed=changed),
                self.database() as db,
                self.assertRaises(ValueError),
            ):
                measurements = self.spec()["placements"]
                stage_release(db, **self.spec(placements=[*measurements[:-1], changed]))
        with self.database() as db:
            db.execute("UPDATE annotation_evidence SET regions=5 WHERE id=31")
            with self.assertRaisesRegex(ValueError, "smaller than"):
                stage_release(db, **self.spec())

    def test_stage_accepts_only_the_original_immutable_reference_ledger(self):
        source_sha = "e" * 64
        exact_path = f"data/support/local/references/source/{source_sha}.parquet"
        hub = (
            "https://huggingface.co/datasets/eczech/marin-glm-annotations-private/"
            f"resolve/{REVISION}/source/{source_sha}.parquet"
        )
        for owner, path, pin, succeeds in (
            ("r3", exact_path, hub, True),
            ("r3", exact_path, None, False),
            ("r1", exact_path, hub, False),
            ("r3", exact_path.replace("/source/", "/sequences/"), hub, False),
        ):
            with self.subTest(owner=owner, path=path, pin=pin), self.database() as db:
                db.execute("UPDATE releases SET sha256=NULL WHERE id='r3'")
                db.execute(
                    """INSERT INTO detail_assets(path,release_id,sha256,bytes,access,hub_url)
                       VALUES (?,?,?,?,?,?)""",
                    (path, owner, source_sha, 1, "hf-private" if pin else "local", pin),
                )
                placements = self.spec()["placements"]
                placements[-1] = placements[-1]._replace(source_sha256=source_sha)
                if succeeds:
                    stage_release(db, **self.spec(placements=placements))
                    validate_release(db)
                else:
                    with self.assertRaisesRegex(ValueError, "Source fingerprint differs"):
                        stage_release(db, **self.spec(placements=placements))

    def test_dispositions_and_source_counts(self):
        with self.database() as db:
            stage_release(db, **self.spec())
            self.assertEqual(
                list(
                    db.execute(
                        "SELECT id,regions,reference_intervals FROM annotation_evidence ORDER BY id"
                    )
                ),
                [(11, 4, 2), (12, 1, 1), (13, 0, None), (21, 2, None), (31, 1, 0)],
            )
            self.assertEqual(
                list(db.execute("SELECT ncbi_taxid FROM primary_species ORDER BY 1")),
                [(1,), (2,), (3,), (4,)],
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM annotation_files").fetchone(), (1,)
            )
            # Site builds can validate catalog metadata with no private data on disk.
            (self.root / self.files[0].path).unlink()
            (self.root / self.seq_path).unlink()
            validate_release(db)
            migrate(db)
            with self.assertRaisesRegex(ValueError, "already been staged"):
                stage_release(db, **self.spec())

    def test_zero_requires_every_original_part_to_be_accounted_for(self):
        original = self.spec()["placements"]
        zero = original[-1]
        for changed in (
            zero._replace(source_parts=0, dropped={}),
            zero._replace(dropped={}),
            zero._replace(dropped={"": 2}),
            zero._replace(source_sha256="missing"),
        ):
            with (
                self.subTest(changed=changed),
                self.database() as db,
                self.assertRaises(ValueError),
            ):
                stage_release(db, **self.spec(placements=[*original[:-1], changed]))
        with self.database() as db:
            stage_release(db, **self.spec())
            self.assertEqual(
                db.execute("""SELECT json_extract(context,'$.reference_placement.source_parts')
                                         FROM annotation_evidence WHERE id=31""").fetchone(),
                (2,),
            )
            db.execute("UPDATE annotation_evidence SET context='{}' WHERE id=31")
            with self.assertRaisesRegex(ValueError, "Missing source reconciliation"):
                validate_release(db)

    def test_pins_must_consume_complete_assembly_choices(self):
        from annotations.reference_choice import write_choices

        path = self.root / "choices.tsv.gz"
        write_choices(path, {1: "v1", 2: None, 3: "v1"})
        with self.database() as db:
            stage_release(db, **self.spec(assembly_choices=path))
        for choices, message in [
            ({1: "v2", 2: None, 3: "v1"}, "disagrees with primary choice"),
            ({1: "v1", 2: "v1", 3: "v1"}, "despite the no-reference finding"),
            ({1: "v1", 3: "v1"}, "exactly the annotated species"),
            ({1: "v1", 2: "v1", 3: "v1", 4: "v1"}, "exactly the annotated species"),
        ]:
            with self.subTest(choices=choices), self.database() as db:
                with self.assertRaisesRegex(ValueError, message):
                    stage_release(db, **self.spec(assembly_choices=choices))
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)

    def test_manifest_and_evidence_completeness(self):
        f = self.files[0]
        cases = [
            self.spec(references=[self.assembly(1, "v2"), self.assembly(3)]),
            self.spec(evidence_counts=[(11, 2), (12, 1)]),
            self.spec(evidence_counts=[(11, 2), (12, 1), (31, 0), (31, 0)]),
            self.spec(evidence_counts=[(11, 2), (12, 1), (13, 0), (31, 0)]),
            self.spec(evidence_counts=[(11, 2), (12, 1), (21, 0), (31, 0)]),
            self.spec(files=[f._replace(row_group=1)]),
            self.spec(files=[f._replace(intervals=4)]),
            self.spec(files=[f._replace(assembly_id="v2")]),
            self.spec(files=[f._replace(ncbi_taxid=2)]),
            self.spec(
                references=[
                    self.assembly(1)._replace(fasta_sha256="0"),
                    self.assembly(3),
                ]
            ),
            self.spec(
                references=[
                    self.assembly(1)._replace(
                        fasta_url=f"https://huggingface.co/datasets/o/d/resolve/main/f/resolve/{REVISION}/x.fa"
                    ),
                    self.assembly(3),
                ]
            ),
            self.spec(files=[f._replace(path="../escape")]),
            self.spec(
                files=[f._replace(path=f"https://example.org/{f.sha256}.parquet")]
            ),
            self.spec(release_date="2026-02-30"),
        ]
        for i, kwargs in enumerate(cases):
            with self.subTest(i=i), self.database() as db:
                with self.assertRaises((ValueError, sqlite3.IntegrityError)):
                    stage_release(db, **kwargs)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (8,))
                self.assertIsNone(
                    db.execute(
                        "SELECT 1 FROM sqlite_master WHERE name='annotation_files'"
                    ).fetchone()
                )

    def test_correct_species_total_can_conceal_wrong_provenance(self):
        bad_patches = [
            {"release_id": "r2"},
            {"ncbi_taxid": 3},
            {"feature_id": "intron"},
            {"tier_id": 3},
            {"assembly_id": "v2"},
            {"decision_id": "no"},
            {"decision_id": "unrelated"},
            {"release_id": None},
        ]
        for change in bad_patches:
            with self.subTest(change=change), self.database() as db:
                rows = [self.rows[0] | change, *self.rows[1:]]
                files = self.make_files([rows], claims=[(1, "v1", 3)])
                with self.assertRaises(ValueError):
                    stage_release(db, **self.spec(files=files))
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (8,))
        # Swapped counts per feature keep the implied species total unchanged.
        with (
            self.database() as db,
            self.assertRaisesRegex(ValueError, "Physical assertion count"),
        ):
            stage_release(db, **self.spec(evidence_counts=[(11, 1), (12, 2), (31, 0)]))
        with (
            self.database() as db,
            self.assertRaisesRegex(ValueError, "Missing or duplicate column"),
        ):
            metadata_only = [
                {k: v for k, v in row.items() if k != "start"} for row in self.rows
            ]
            stage_release(db, **self.spec(files=self.make_files([metadata_only])))

    def test_tampering_and_unadvertised_row_group(self):
        f = self.files[0]
        with self.database() as db:
            files = self.make_files([self.rows, [self.row(3, "cds")]])
            with self.assertRaisesRegex(ValueError, "Physical row-group count"):
                stage_release(db, **self.spec(files=files[:1]))
            for relative in (f.path, self.seq_path):
                path = self.root / relative
                original = path.read_bytes()
                path.write_bytes(original + b"altered")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    stage_release(db, **self.spec())
                path.write_bytes(original)

    def test_shared_shard_and_atomic_refresh(self):
        with self.database() as db:
            files = self.make_files([self.rows, [self.row(3, "cds")] * 2])
            stage_release(
                db,
                **self.spec(files=files, evidence_counts=[(11, 2), (12, 1), (31, 2)]),
            )
            with self.assertRaisesRegex(ValueError, "checksum or row-group"):
                stage_release(
                    db,
                    **self.spec(
                        version="2",
                        files=[files[0], files[1]._replace(sha256="b" * 64)],
                        evidence_counts=[(11, 2), (12, 1), (31, 2)],
                    ),
                )
            self.assertEqual(
                db.execute(
                    "SELECT count(*),sum(intervals) FROM annotation_files"
                ).fetchone(),
                (2, 5),
            )
            stage_release(db, **self.spec(version="2"))
            self.assertEqual(
                db.execute(
                    "SELECT count(*),sum(intervals) FROM annotation_files"
                ).fetchone(),
                (1, 3),
            )

    def test_role_and_publication_policy_independence(self):
        snapshots = []
        for role in ("ID", "OD", None):
            with self.database() as db:
                if role:
                    db.execute("UPDATE holdouts SET role=?", (role,))
                else:
                    db.execute("DELETE FROM holdouts")
                if role:
                    db.execute(
                        """INSERT INTO detail_data_licenses(release_id,scope,terms,policy_url)
                               VALUES ('r1','publication',?,'https://example.org/policy')""",
                        ("summary only" if role == "OD" else "public",),
                    )
                db.set_authorizer(
                    lambda op, tbl, col, name, origin: (
                        sqlite3.SQLITE_DENY
                        if op == sqlite3.SQLITE_READ
                        and (
                            tbl in {"holdouts", "evaluation_selections"}
                            or ("licen" in (tbl or "").lower())
                        )
                        else sqlite3.SQLITE_OK
                    )
                )
                stage_release(db, **self.spec())
                snapshots.append(
                    tuple(
                        tuple(db.execute(q))
                        for q in (
                            "SELECT ncbi_taxid,primary_assembly_id,reference_omission_reason FROM species ORDER BY 1",
                            "SELECT * FROM annotation_files ORDER BY path,row_group",
                            "SELECT id,reference_intervals FROM annotation_evidence ORDER BY id",
                        )
                    )
                )
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertEqual(snapshots[0], snapshots[2])


if __name__ == "__main__":
    unittest.main()
