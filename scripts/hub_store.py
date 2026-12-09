"""Publish verified release files and locate them from the project catalog.

Usage: uv run --with huggingface_hub python scripts/hub_store.py --help
"""

import argparse
import json
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote

if __package__:
    from . import hub_assets, project
else:
    import hub_assets
    import project

REPOS = {
    "public": "eczech/marin-glm-annotations",
    "private": "eczech/marin-glm-annotations-private",
}
LOCAL = PurePosixPath("data/support/local")
REFERENCE = LOCAL / "references"


def logical_path(value):
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or value != str(path)
        or ".." in path.parts
        or not path.parts
        or "\\" in value
        or any(ord(ch) < 32 for ch in value)
    ):
        raise ValueError(f"Invalid project asset name: {value!r}")
    return path


def catalog_path(name):
    path = logical_path(name)
    base = LOCAL if path.parts[0] in {"timetree", "reviews", "archives"} else REFERENCE
    return str(base / path)


def sharded_name(name, digest):
    """Store new content-addressed assets under a directory per SHA prefix."""
    path = logical_path(name)
    if (
        len(path.parts) == 2
        and path.parts[0] in {
            "annotations", "sequences", "genomes", "provenance",
            "source", "reconciliation", "placement-detail", "metadata",
        }
        and re.fullmatch(r"[0-9a-f]{64}", digest)
        and path.name.startswith(digest + ".")
    ):
        return str(path.parent / digest[:2] / path.name)
    return name


def locator(visibility, revision, name):
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use a full immutable Hub commit")
    return f"https://huggingface.co/datasets/{REPOS[visibility]}/resolve/{revision}/{quote(str(logical_path(name)))}"


def unpack(row):
    scope = row["access"].removeprefix("hf-")
    if scope not in REPOS:
        raise ValueError(f"Unknown registered Hub visibility for {row['path']}")
    url = row["hub_url"]
    prefix = f"https://huggingface.co/datasets/{REPOS[scope]}/resolve/"
    if not url or not url.startswith(prefix):
        raise ValueError(f"Unexpected Hub location for {row['path']}")
    revision, _, encoded = url[len(prefix) :].partition("/")
    name = unquote(encoded)
    path = logical_path(row["path"])
    if path.is_relative_to(REFERENCE):
        canonical = str(path.relative_to(REFERENCE))
    elif path.is_relative_to(LOCAL):
        canonical = str(path.relative_to(LOCAL))
    else:
        raise ValueError(f"Invalid registered Hub path {path}")
    if (
        catalog_path(canonical) != row["path"]
        or name not in {canonical, sharded_name(canonical, row["sha256"])}
        or locator(scope, revision, name) != url
    ):
        raise ValueError(f"Invalid registered Hub asset {row['path']}")
    return scope, revision, name


def record(db, entry, revision):
    name = entry["remote_path"]
    scope = entry["visibility"]
    path = catalog_path(name)
    digest, size, rid = entry["sha256"], entry["bytes"], entry.get("release_id")
    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or type(size) is not int
        or size < 0
    ):
        raise ValueError(f"Invalid checksum or length for {name}")
    stored_name = entry.get("stored_name", name)
    if stored_name not in {name, sharded_name(name, digest)}:
        raise ValueError(f"Unexpected storage path for {name}")
    url = locator(scope, revision, stored_name)
    old = db.execute("SELECT * FROM detail_assets WHERE path=?", (path,)).fetchone()
    if old:
        if (old["sha256"], old["bytes"], old["release_id"]) != (digest, size, rid):
            raise ValueError(f"Conflicting catalog entry for {path}")
        if old["access"].startswith("hf-"):
            if unpack(old)[0] != scope:
                raise ValueError(f"Storage visibility changed for {path}")
            return False  # Keep the earliest verified, immutable revision.
        if old["hub_url"]:
            raise ValueError(f"Preserve existing storage location for {path}")
        db.execute(
            "UPDATE detail_assets SET access=?,hub_url=? WHERE path=?",
            ("hf-" + scope, url, path),
        )
    else:
        db.execute(
            """INSERT INTO detail_assets(path,release_id,sha256,bytes,access,hub_url)
                      VALUES(?,?,?,?,?,?)""",
            (path, rid, digest, size, "hf-" + scope, url),
        )
    return True


def prepare_upload(db, row):
    """Choose a remote path for an upload while retaining its catalog path."""
    item = dict(row)
    name = item["remote_path"]
    existing = db.execute(
        "SELECT * FROM detail_assets WHERE path=? AND hub_url IS NOT NULL",
        (catalog_path(name),),
    ).fetchone()
    if existing:
        _, _, stored_name = unpack(existing)
    else:
        stored_name = sharded_name(name, item["sha256"])
    item["stored_name"] = stored_name
    return item


def read_inventories(paths, db, *, for_upload=False):
    entries = {}
    for manifest in paths:
        inventory = json.loads(manifest.read_text())
        rows = inventory["files"] if isinstance(inventory, dict) else inventory
        for row in rows:
            name, scope = row["remote_path"], row["visibility"]
            key = catalog_path(name)
            if scope not in REPOS:
                raise ValueError(f"Missing storage visibility for {name}")
            if scope == "public" and PurePosixPath(name).parts[0] in {
                "timetree",
                "reviews",
                "archives",
            }:
                raise ValueError(
                    f"Private supporting file listed for public storage: {name}"
                )
            source = (project.ROOT / row["local_path"]).resolve(strict=True)
            if (
                not source.is_relative_to(project.ROOT.resolve())
                or not source.is_file()
            ):
                raise ValueError(f"Expected a local project file for {name}")
            item = dict(row, local_path=str(source))
            if for_upload:
                item = prepare_upload(db, item)
            if key in entries and entries[key][0] != item:
                raise ValueError(f"Conflicting manifest entries for {key}")
            # Check constraints and conflicts before publishing any files.
            record(db, item, "0" * 40)
            entries[key] = (
                item,
                hub_assets.Asset(
                    source, item.get("stored_name", name), item["sha256"], item["bytes"]
                ),
            )
    if not entries:
        raise ValueError("Empty upload inventory")
    return entries.values()


def publish(paths):
    from huggingface_hub import HfApi

    expected = project.sha(project.SNAPSHOT)
    api = HfApi()
    if api.whoami()["name"] != "eczech":
        raise ValueError("Publishing requires the eczech Hub account")
    with project.connect() as db:
        entries = list(read_inventories(paths, db, for_upload=True))
        db.rollback()
        changed = False
        for scope in ("private", "public"):
            items = [(r, a) for r, a in entries if r["visibility"] == scope]
            if not items:
                continue
            revision = hub_assets.upload_assets(
                api,
                repo_id=REPOS[scope],
                private=scope == "private",
                assets=[a for _, a in items],
                message="Store verified project data",
            )
            for row, _ in items:
                changed = record(db, row, revision) or changed
            print(
                f"{REPOS[scope]}: {len(items)} verified files at {revision}", flush=True
            )
        if changed:
            project.publish(db, expected)


def register_pins(pins):
    """Verify already-uploaded inventories and update the compressed catalog once."""
    from huggingface_hub import HfApi

    api = HfApi()
    expected = project.sha(project.SNAPSHOT)
    with project.connect() as db:
        checked = []
        for revision, path in pins:
            entries = list(read_inventories([Path(path)], db))
            db.rollback()  # read_inventories checks conflicts using temporary rows.
            for scope in REPOS:
                scoped = [(row, asset) for row, asset in entries if row["visibility"] == scope]
                if scoped:
                    hub_assets.verify_assets(
                        api, repo_id=REPOS[scope], private=scope == "private",
                        revision=revision, assets=[asset for _, asset in scoped],
                    )
                    checked.extend((row, revision) for row, _ in scoped)
        added = sum(record(db, row, revision) for row, revision in checked)
        if added:
            project.publish(db, expected)
    return added


def stored(db, prefix):
    for row in db.execute("""SELECT * FROM detail_assets WHERE access IN ('hf-public','hf-private')
                             ORDER BY path"""):
        scope, revision, name = unpack(row)
        path = PurePosixPath(row["path"])
        base = REFERENCE if path.is_relative_to(REFERENCE) else LOCAL
        logical = str(path.relative_to(base))
        prefix = prefix.rstrip("/")
        if prefix and not any(
            candidate == prefix or candidate.startswith(prefix + "/")
            for candidate in (logical, name)
        ):
            continue
        yield row, scope, revision, name


@contextmanager
def staged_file(db, project_root, relative):
    """Supply one file for analysis and evict only a copy fetched by this call."""

    root = Path(project_root).resolve(strict=True)
    relative = logical_path(relative)
    if not relative.is_relative_to(LOCAL):
        raise ValueError(f"Expected a project data path: {relative}")
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Staged path would leave the project: {relative}")
    if path.is_file():
        yield path
        return
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    row = cursor.execute(
        "SELECT * FROM detail_assets WHERE path=? AND access IN ('hf-public','hf-private')",
        (str(relative),),
    ).fetchone()
    if row is None:
        raise FileNotFoundError(
            f"No local file or registered Hub location for {relative}"
        )
    from huggingface_hub import HfApi

    scope, revision, name = unpack(row)
    cache = root / "data/support/cache/hub"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temporary:
        asset = hub_assets.Asset(
            Path(temporary) / path.name, name, row["sha256"], row["bytes"]
        )
        yield hub_assets.restore_asset(
            HfApi(),
            repo_id=REPOS[scope],
            private=scope == "private",
            revision=revision,
            asset=asset,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    push = cmds.add_parser(
        "publish",
        help="Upload an explicitly scoped local inventory and record verified locations",
    )
    push.add_argument("inventories", type=Path, nargs="+")
    register = cmds.add_parser(
        "register", help="Verify existing Hub inventories and record them in one catalog update"
    )
    register.add_argument(
        "--at", nargs=2, action="append", required=True, metavar=("REVISION", "INVENTORY"),
        help="Pinned Hub revision and its local inventory. Repeat for additional batches.",
    )
    ls = cmds.add_parser(
        "list", help="Look up durable locations in the checked-in catalog"
    )
    ls.add_argument("prefix", nargs="?", default="")
    pull = cmds.add_parser(
        "restore",
        help="Fetch a file or directory at its pinned revision into the project",
    )
    pull.add_argument("prefix")
    args = parser.parse_args()
    if args.cmd == "register":
        print(f"{register_pins(args.at)} verified asset locations added")
        return
    if args.cmd == "publish":
        publish(args.inventories)
        return
    with project.connect() as db:
        entries = list(stored(db, args.prefix))
    if not entries:
        parser.exit(1, "No matching registered files.\n")
    if args.cmd == "list":
        for row, _, _, _ in entries:
            print(row["path"], row["bytes"], row["hub_url"], sep="\t")
        return
    from huggingface_hub import HfApi

    api = HfApi()
    for row, scope, revision, name in entries:
        path = project.ROOT / row["path"]
        if not path.resolve().is_relative_to(project.ROOT.resolve()):
            raise ValueError(f"Restore would leave the project: {path}")
        asset = hub_assets.Asset(path, name, row["sha256"], row["bytes"])
        hub_assets.restore_asset(
            api,
            repo_id=REPOS[scope],
            private=scope == "private",
            revision=revision,
            asset=asset,
        )
        print(row["path"])


if __name__ == "__main__":
    main()
