"""The Git catalog must be sufficient to locate, stage and evict a pinned asset."""

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import hub_assets
import hub_store as store


class HubRegistry(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript((store.project.DATA / "schema.sql").read_text())
        self.data = b"example"
        self.entry = {
            "remote_path": "annotations/example.parquet",
            "visibility": "private",
            "bytes": len(self.data),
            "sha256": hashlib.sha256(self.data).hexdigest(),
        }
        self.revision = "1" * 40
        self.relative = store.catalog_path(self.entry["remote_path"])

    def test_register_preserves_upstream_and_first_verified_revision(self):
        self.db.execute(
            """INSERT INTO detail_assets(path, access, sha256, bytes, external_url)
                           VALUES(?, 'local', ?, ?, 'https://example.org/input')""",
            (self.relative, self.entry["sha256"], self.entry["bytes"]),
        )
        self.assertTrue(store.record(self.db, self.entry, self.revision))
        self.assertFalse(store.record(self.db, self.entry, "2" * 40))
        ((row, scope, revision, name),) = store.stored(self.db, "annotations")
        self.assertEqual(
            (scope, revision, name),
            ("private", self.revision, self.entry["remote_path"]),
        )
        self.assertEqual(row["external_url"], "https://example.org/input")
        self.assertIn(revision, row["hub_url"])
        self.assertEqual(list(store.stored(self.db, "annot")), [])
        for update in ({"visibility": "public"}, {"sha256": "0" * 64}, {"bytes": -1}):
            with self.assertRaises(ValueError):
                store.record(self.db, dict(self.entry, **update), self.revision)
        self.db.execute(
            "UPDATE detail_assets SET hub_url=replace(hub_url, ?, 'main')",
            (self.revision,),
        )
        with self.assertRaises(ValueError):
            list(store.stored(self.db, ""))

    def test_batch_registration_writes_once_only_after_all_pins_verify(self):
        from contextlib import nullcontext
        from unittest.mock import Mock

        inventories = []
        for index in range(2):
            name = f"annotations/{index}.parquet"
            local = self.root / f"{index}.parquet"
            local.write_bytes(self.data)
            manifest = self.root / f"{index}.json"
            manifest.write_text(json.dumps([dict(self.entry, remote_path=name, local_path=local.name)]))
            inventories.append((str(index + 1) * 40, manifest))
        db_connect = lambda: nullcontext(self.db)
        check = Mock(side_effect=[None, ValueError("wrong Hub checksum")])
        with (
            patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(HfApi=object)}),
            patch.object(store.project, "ROOT", self.root),
            patch.object(store.project, "sha", return_value="source snapshot"),
            patch.object(store.project, "connect", db_connect),
            patch.object(store.project, "publish") as publish,
            patch.object(hub_assets, "verify_assets", check),
        ):
            with self.assertRaisesRegex(ValueError, "checksum"):
                store.register_pins(inventories)
            self.assertEqual(list(store.stored(self.db, "")), [])
            publish.assert_not_called()
            check.side_effect = None
            publish.side_effect = lambda db, expected: db.commit()
            self.assertEqual(store.register_pins(inventories), 2)
            self.assertEqual(store.register_pins(inventories), 0)
            self.assertEqual(len(list(store.stored(self.db, ""))), 2)
            publish.assert_called_once()

    def test_stage_and_evict_only_fetched_copy(self):
        store.record(self.db, self.entry, self.revision)
        self.db.row_factory = None

        def fetch(api, *, private, repo_id, revision, asset):
            self.assertEqual(
                (private, repo_id, revision),
                (True, store.REPOS["private"], self.revision),
            )
            asset.local_path.write_bytes(self.data)
            return asset.local_path

        with (
            patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(HfApi=object)}),
            patch.object(hub_assets, "restore_asset", side_effect=fetch) as remote,
        ):
            with (
                self.assertRaises(InterruptedError),
                store.staged_file(self.db, self.root, self.relative) as staged,
            ):
                self.assertEqual(staged.read_bytes(), self.data)
                raise InterruptedError()
            self.assertFalse(staged.exists())
            path = self.root / self.relative
            path.parent.mkdir(parents=True)
            path.write_bytes(self.data)
            with store.staged_file(self.db, self.root, self.relative) as kept:
                self.assertEqual(kept, path)
            self.assertTrue(path.exists())
            self.assertEqual(remote.call_count, 1)
            with (
                self.assertRaises(FileNotFoundError),
                store.staged_file(
                    self.db, self.root, store.catalog_path("annotations/missing")
                ),
            ):
                self.fail("missing asset supplied")

    def test_new_sha_files_use_remote_subfolders_and_original_catalog_paths(self):
        digest = self.entry["sha256"]
        name = f"annotations/{digest}.parquet"
        local = self.root / "bytes.parquet"
        local.write_bytes(self.data)
        manifest = self.root / "entry.json"
        entry = dict(self.entry, remote_path=name, local_path=local.name)
        manifest.write_text(json.dumps([entry]))
        with patch.object(store.project, "ROOT", self.root):
            ((item, upload),) = store.read_inventories(
                [manifest], self.db, for_upload=True
            )
        self.db.rollback()
        sharded = f"annotations/{digest[:2]}/{digest}.parquet"
        self.assertEqual(upload.remote_path, sharded)
        self.assertTrue(store.record(self.db, item, self.revision))
        ((row, scope, rev, remote),) = store.stored(self.db, name)
        self.assertEqual(row["path"], store.catalog_path(name))
        self.assertEqual((scope, rev, remote), ("private", self.revision, sharded))
        self.assertEqual(store.prepare_upload(self.db, entry)["stored_name"], sharded)
        with self.assertRaisesRegex(ValueError, "Unexpected storage path"):
            store.record(self.db, dict(entry, stored_name="annotations/xx/" + Path(name).name),
                         self.revision)

    def test_existing_flat_pins_keep_their_original_location(self):
        digest = self.entry["sha256"]
        entry = dict(self.entry, remote_path=f"annotations/{digest}.parquet")
        self.assertTrue(store.record(self.db, entry, self.revision))
        self.assertEqual(store.prepare_upload(self.db, entry)["stored_name"],
                         entry["remote_path"])

    def test_private_support_file_cannot_be_sent_to_public_repo(self):
        inventory = self.root / "entries.json"
        inventory.write_text(
            json.dumps(
                [
                    dict(
                        self.entry,
                        visibility="public",
                        remote_path="timetree/tree.nwk",
                        local_path="file",
                    )
                ]
            )
        )
        with self.assertRaisesRegex(ValueError, "Private supporting file"):
            list(store.read_inventories([inventory], self.db))
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM detail_assets").fetchone()[0], 0
        )
