"""Save or restore the two most recent private integration database checkpoints."""

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

import hub_assets
import project

REPO = "eczech/marin-glm-checkpoints"
MANIFEST = "checkpoints.json"
CARD = b"""---
viewer: false
---

# Marin gLM integration checkpoints

The current and previous working database snapshots. Use checkpoints.json to locate and verify them.
"""
WORKING = project.DATA / "support/local/reference-integration-resume/working.sqlite.gz"
DIRECTORY = "catalog"
DIGEST = re.compile("[0-9a-f]{64}")


def entry(digest, size):
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("Invalid checkpoint SHA-256")
    if type(size) is not int or size <= 0:
        raise ValueError("Invalid checkpoint size")
    return {"sha256": digest, "bytes": size, "path": f"{DIRECTORY}/{digest}.sqlite.gz"}


def read_manifest(api, revision):
    paths = hub_assets._files(api, REPO, revision, [MANIFEST])
    if not paths:
        return []
    with hub_assets._stream(api, REPO, revision, MANIFEST) as chunks:
        raw = b"".join(chunks)
    document = json.loads(raw)
    if not isinstance(document, list) or not 1 <= len(document) <= 2:
        raise ValueError("Expected one or two checkpoint records")
    if any(x != entry(x["sha256"], x["bytes"]) for x in document):
        raise ValueError("Invalid checkpoint record")
    if len({x["sha256"] for x in document}) != len(document):
        raise ValueError("Duplicate checkpoint")
    return document


def asset(path, row):
    return hub_assets.Asset(path, row["path"], row["sha256"], row["bytes"])


def snapshot(source):
    path = source.resolve(strict=True)
    contents = path.read_bytes()
    db = sqlite3.connect(":memory:")
    try:
        db.row_factory = sqlite3.Row
        db.deserialize(gzip.decompress(contents))
        project.validate(db)
    finally:
        db.close()
    row = entry(hashlib.sha256(contents).hexdigest(), len(contents))
    return row, asset(path, row)


def verify(api, revision, expected):
    hub_assets._dataset(api, REPO, True, revision)
    files = hub_assets._files(api, REPO, revision, [row["path"] for row in expected])
    for row in expected:
        item = files.get(row["path"])
        if item is None or item.lfs is None:
            raise ValueError(f"Hub must expose a SHA-256 for {row['path']}")
        hub_assets._remote(asset(WORKING, row), item)


def dedicated_main(api):
    head = hub_assets._dataset(api, REPO, True, "main")
    refs = api.list_repo_refs(REPO, repo_type="dataset", include_pull_requests=True)
    if [r.name for r in refs.branches] != ["main"] or refs.tags or refs.pull_requests:
        raise ValueError("Use the dedicated checkpoint dataset with only a main branch")
    return head


def save(api, path, previous):
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete

    if api.whoami()["name"] != "eczech":
        raise ValueError("Checkpoint publishing requires the eczech account")
    latest, latest_asset = snapshot(path)
    initial = snapshot(previous) if previous else None
    api.create_repo(REPO, repo_type="dataset", private=True, exist_ok=True)
    head = dedicated_main(api)

    saved = read_manifest(api, head)
    if saved:
        verify(api, head, saved)
    if initial and saved and initial[0] not in saved:
        raise ValueError("--previous is for seeding a new checkpoint dataset")
    candidates = [latest]
    candidates.extend(row for row in saved if row != latest)
    sources = {latest["path"]: latest_asset}
    if initial and not saved and initial[0] != latest:
        candidates.append(initial[0])
        sources[initial[0]["path"]] = initial[1]
    keep = candidates[:2]
    needs_card = "README.md" not in hub_assets._files(api, REPO, head, ["README.md"])
    if keep != saved or needs_card:
        obsolete = [row["path"] for row in saved if row not in keep]
        project.CACHE.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=project.CACHE) as temp:
            manifest = Path(temp) / MANIFEST
            manifest.write_text(json.dumps(keep, indent=2) + "\n")
            manifest_asset = hub_assets.Asset(
                manifest, MANIFEST, project.sha(manifest), manifest.stat().st_size
            )
            operations = [
                hub_assets._operation(sources[row["path"]]) for row in keep if row not in saved
            ]
            operations.append(hub_assets._operation(manifest_asset))
            operations.extend(CommitOperationDelete(name) for name in obsolete)
            if needs_card:
                operations.append(CommitOperationAdd(path_in_repo="README.md", path_or_fileobj=CARD))
            commit = api.create_commit(
                repo_id=REPO, repo_type="dataset", revision="main", parent_commit=head,
                operations=operations, commit_message="Save verified integration checkpoints",
            )
            head = commit.oid
            hub_assets.verify_assets(
                api, repo_id=REPO, private=True, revision=head, assets=[manifest_asset]
            )
    verify(api, head, keep)

    # Only this disposable checkpoint history is compacted. Release asset pins
    # live in separate repositories and continue to resolve at their revisions.
    if len(api.list_repo_commits(REPO, repo_type="dataset", revision=head)) > 1:
        if hub_assets._dataset(api, REPO, True, "main") != head:
            raise ValueError("Checkpoint dataset changed. Retry after the other writer finishes.")
        api.super_squash_history(
            REPO, repo_type="dataset", branch="main", commit_message="Retain two integration checkpoints"
        )
        head = hub_assets._dataset(api, REPO, True, "main")
        if read_manifest(api, head) != keep:
            raise ValueError("Checkpoint dataset changed during compaction")
        verify(api, head, keep)
    print(json.dumps({"dataset": REPO, "revision": head, "checkpoints": keep}, indent=2))


def prune(api):
    """Drop expired checkpoint versions from the dedicated dataset."""
    if api.whoami()["name"] != "eczech":
        raise ValueError("Checkpoint cleanup requires the eczech account")
    head = dedicated_main(api)
    saved = read_manifest(api, head)
    if not saved:
        raise ValueError("No verified checkpoints to retain")
    verify(api, head, saved)
    current = {row["sha256"] for row in saved}
    expired = [
        file for file in api.list_lfs_files(REPO, repo_type="dataset")
        if file.file_oid not in current
        and file.filename == entry(file.file_oid, file.size)["path"]
    ]
    if expired:
        if len(api.list_repo_commits(REPO, repo_type="dataset", revision=head)) != 1:
            raise ValueError("Run save to compact the dataset before removing expired objects")
        if hub_assets._dataset(api, REPO, True, "main") != head:
            raise ValueError("Checkpoint dataset changed. Retry after the other writer finishes.")
        api.permanently_delete_lfs_files(
            REPO, expired, rewrite_history=False, repo_type="dataset"
        )
        verify(api, head, saved)
    print(f"Removed {len(expired)} expired database objects.")


def restore(api, destination, previous):
    head = hub_assets._dataset(api, REPO, True, "main")
    saved = read_manifest(api, head)
    if len(saved) <= int(previous):
        raise ValueError("Requested checkpoint is absent")
    row = saved[int(previous)]
    verify(api, head, [row])
    destination.parent.mkdir(parents=True, exist_ok=True)
    path = hub_assets.restore_asset(
        api, repo_id=REPO, private=True, revision=head, asset=asset(destination, row)
    )
    print(f"Restored {path} from {head} ({row['sha256']})")


def main():
    from huggingface_hub import HfApi

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save_command = commands.add_parser("save")
    save_command.add_argument("file", nargs="?", type=Path, default=WORKING)
    save_command.add_argument("--previous", type=Path, help="Seed the previous snapshot on first setup")
    restore_command = commands.add_parser("restore")
    restore_command.add_argument("file", nargs="?", type=Path, default=WORKING)
    restore_command.add_argument("--previous", action="store_true")
    commands.add_parser("prune")
    args = parser.parse_args()
    api = HfApi()
    if args.command == "save":
        save(api, args.file, args.previous)
    elif args.command == "restore":
        restore(api, args.file.absolute(), args.previous)
    else:
        prune(api)


if __name__ == "__main__":
    main()
