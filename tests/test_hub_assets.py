"""Exercise Hub storage checks without a network connection or project data."""

import hashlib
import tempfile
import unittest
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from scripts import hub_assets as hub

REPO = "eczech/fixture"
FIRST, SECOND = "1" * 40, "2" * 40
CONTENT = b"test content\n"
# Result of git hash-object on the literal above (including its final newline).
GIT_BLOB = "d670460b4b4aece5915caf5c68d12f560a9fe3e4"
SHA = hashlib.sha256(CONTENT).hexdigest()
SIZE = len(CONTENT)


def file(
    remote="labels/example.txt", *, lfs=True, blob=GIT_BLOB, sha=SHA, size=SIZE
):
    return NS(
        path=remote,
        size=size,
        blob_id=blob,
        xet_hash=None,
        lfs=NS(sha256=sha, size=size) if lfs else None,
    )


class FakeHub:
    endpoint = "https://huggingface.co"

    def __init__(self):
        self.head = FIRST
        self.refs = {FIRST: {}}
        self.private = True
        self.owner = "eczech"
        self.paths = []
        self.writes = []
        self.lost_ack = False

    def dataset_info(self, *, repo_id, revision):
        assert repo_id == REPO
        return NS(
            id=repo_id,
            author=self.owner,
            private=self.private,
            sha=self.head if revision == "main" else revision,
        )

    def get_paths_info(self, *, repo_id, repo_type, revision, paths):
        assert repo_id == REPO and repo_type == "dataset" and revision in self.refs
        self.paths.append((revision, tuple(paths)))
        return [self.refs[revision][p] for p in paths if p in self.refs[revision]]

    def create_commit(
        self, *, repo_id, repo_type, revision, parent_commit, operations, commit_message
    ):
        assert (
            repo_id == REPO
            and repo_type == "dataset"
            and revision == "main"
            and parent_commit == self.head
        )
        self.writes.append([op.remote_path for op in operations])
        self.refs[SECOND] = dict(self.refs[self.head])
        for op in operations:
            self.refs[SECOND][op.remote_path] = file(
                op.remote_path, lfs=op.remote_path.endswith(".parquet")
            )
        self.head = SECOND
        if self.lost_ack:
            self.lost_ack = False
            raise TimeoutError("reply lost after commit")
        return NS(oid=SECOND)


class HubAssets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name).resolve()
        source = self.directory / "source"
        source.write_bytes(CONTENT)
        self.asset = hub.Asset(source, "labels/example.txt", SHA, len(CONTENT))
        self.api = FakeHub()

    def upload(self, *assets, repo_id=REPO, private=True):
        with (
            patch.object(hub, "_operation", side_effect=lambda a: a),
            patch.object(hub, "_stream", side_effect=AssertionError),
        ):
            return hub.upload_assets(
                self.api,
                repo_id=repo_id,
                private=private,
                assets=assets,
                message="Fixture",
            )

    def restore(self, asset, revision=FIRST):
        return hub.restore_asset(
            self.api, repo_id=REPO, private=True, revision=revision, asset=asset
        )

    def test_mixed_commit_checks_git_and_lfs_and_deduplicates(self):
        parquet = replace(self.asset, remote_path="labels/other.parquet")
        self.assertEqual(self.upload(self.asset, parquet, self.asset), SECOND)
        self.assertEqual(
            self.api.writes, [[self.asset.remote_path, parquet.remote_path]]
        )
        self.assertEqual([r for r, p in self.api.paths], [FIRST, SECOND])
        self.assertEqual(self.upload(self.asset, parquet), SECOND)
        self.assertEqual(len(self.api.writes), 1)

    def test_verify_pinned_files_without_download_or_upload(self):
        self.api.refs[FIRST][self.asset.remote_path] = file(lfs=False)
        verify = lambda revision: hub.verify_assets(
            self.api, repo_id=REPO, private=True, revision=revision, assets=[self.asset]
        )
        verify(FIRST)
        with self.assertRaises(ValueError):
            verify("main")
        self.api.refs[FIRST][self.asset.remote_path] = file(lfs=False, blob="0" * 40)
        with self.assertRaisesRegex(ValueError, "Git blob mismatch"):
            verify(FIRST)
        self.assertEqual(self.api.writes, [])

    def test_lost_response_can_be_retried_without_a_duplicate_commit(self):
        self.api.lost_ack = True
        with self.assertRaises(TimeoutError):
            self.upload(self.asset)
        self.assertEqual(self.upload(self.asset), SECOND)
        self.assertEqual(len(self.api.writes), 1)

    def test_refuses_remote_mismatch_or_unverifiable_identity(self):
        name = self.asset.remote_path
        records = [
            file(size=1),
            file(sha="0" * 64),
            file(lfs=False, blob="0" * 40),
            file(lfs=False, blob=SHA),
        ]
        records.append(file())
        records[-1].lfs.size -= 1
        records.append(file(lfs=False))
        records[-1].xet_hash = SHA
        records.append(NS(path=name, tree_id=GIT_BLOB))
        for r in records:
            with self.subTest(r=r), self.assertRaises(ValueError):
                self.api.refs[FIRST][name] = r
                self.upload(self.asset)
        self.assertEqual(self.api.writes, [])

    def test_rechecks_new_commit_even_when_hub_claims_success(self):
        original = self.api.get_paths_info

        def wrong(**kw):
            files = original(**kw)
            return (
                [file(lfs=False, blob="0" * 40)] if kw["revision"] == SECOND else files
            )

        with (
            patch.object(self.api, "get_paths_info", side_effect=wrong),
            self.assertRaisesRegex(ValueError, "Git blob mismatch"),
        ):
            self.upload(self.asset)

    def test_refuses_unsafe_destinations_and_wrong_visibility(self):
        for name in (
            "../escape",
            "foo/../bar",
            "/root",
            "x//y",
            ".git/config",
            "cfg\\..\\file",
            "a%2fb",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.upload(replace(self.asset, remote_path=name))
        for repo in ("other/fixture", "eczech/fixture/extra", "fixture"):
            with self.subTest(repo=repo), self.assertRaises(ValueError):
                self.upload(self.asset, repo_id=repo)
        with self.assertRaisesRegex(ValueError, "visibility"):
            self.upload(self.asset, private=False)
        self.api.owner = "other"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.upload(self.asset)
        self.assertEqual(self.api.writes, [])

    def test_verifies_all_local_inputs_even_if_present_or_repeated(self):
        self.api.refs[FIRST][self.asset.remote_path] = file()
        for asset in (
            replace(self.asset, sha256="0" * 64),
            replace(self.asset, size=0),
        ):
            with self.assertRaises(ValueError):
                self.upload(self.asset, asset)
        alias = self.directory / "alias"
        alias.symlink_to(self.asset.local_path)
        with self.assertRaisesRegex(ValueError, "Unsafe local"):
            self.upload(replace(self.asset, local_path=alias))
        self.assertEqual(self.api.writes, [])

    def test_only_explicit_restore_streams_at_full_sha(self):
        dst = replace(self.asset, local_path=self.directory / "out" / "result")
        self.api.refs[FIRST][dst.remote_path] = file(lfs=False)
        with patch.object(
            hub, "_stream", return_value=nullcontext(iter((CONTENT[:4], CONTENT[4:])))
        ) as stream:
            self.assertEqual(self.restore(dst), dst.local_path)
            self.restore(dst)
            stream.assert_called_once_with(self.api, REPO, FIRST, dst.remote_path)
        self.assertEqual(dst.local_path.read_bytes(), CONTENT)
        self.assertEqual(list(dst.local_path.parent.iterdir()), [dst.local_path])
        with self.assertRaises(ValueError):
            self.restore(dst, revision="main")

    def test_bad_or_truncated_download_leaves_no_file(self):
        dst = replace(self.asset, local_path=self.directory / "result")
        self.api.refs[FIRST][dst.remote_path] = file(lfs=False)
        for chunks in ([CONTENT + b"!"], [CONTENT[:-1]], [b"x" * len(CONTENT)]):
            with (
                self.subTest(chunks=chunks),
                patch.object(hub, "_stream", return_value=nullcontext(iter(chunks))),
                self.assertRaises(ValueError),
            ):
                self.restore(dst)
            self.assertEqual(list(self.directory.iterdir()), [self.asset.local_path])
        self.api.refs[FIRST][dst.remote_path] = file(lfs=False, blob="f" * 40)
        with (
            patch.object(hub, "_stream", return_value=nullcontext(iter([CONTENT]))),
            self.assertRaisesRegex(ValueError, "Git blob"),
        ):
            self.restore(dst)
        self.assertFalse(dst.local_path.exists())

    def test_restore_checks_capacity_and_preserves_existing_contents(self):
        dst = replace(self.asset, local_path=self.directory / "result")
        self.api.refs[FIRST][dst.remote_path] = file()
        with (
            patch.object(hub.shutil, "disk_usage", return_value=NS(free=0)),
            patch.object(hub, "_stream", side_effect=AssertionError),
            self.assertRaises(OSError),
        ):
            self.restore(dst)
        self.assertFalse(dst.local_path.exists())
        dst.local_path.write_bytes(b"existing")
        with (
            patch.object(hub, "_stream", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            self.restore(dst)
        self.assertEqual(dst.local_path.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
