"""Verify vetted project assets on the Hub without downloading uploads.

Callers choose an existing dataset, its visibility, and each local/remote file
mapping. Repeating an upload after a conflict or lost response is safe.
"""

import hashlib
import os
import re
import shutil
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

CHUNK = 1024 * 1024


@dataclass(frozen=True)
class Asset:
    local_path: Path
    remote_path: str
    sha256: str
    size: int


def _asset(asset):
    remote = asset.remote_path
    if (
        not isinstance(remote, str)
        or any(
            part in ("", ".", "..") or part.casefold() == ".git"
            for part in remote.split("/")
        )
        or any(c in remote for c in ("\\", "?", "#", "%", ":"))
        or not remote.isprintable()
    ):
        raise ValueError(f"Unsafe remote path: {remote!r}")
    if (
        type(asset.size) is not int
        or asset.size < 0
        or not isinstance(asset.sha256, str)
        or not re.fullmatch("[0-9a-f]{64}", asset.sha256)
    ):
        raise ValueError(f"Invalid expected size or SHA-256: {remote}")
    path = Path(asset.local_path)
    if (
        ".." in path.parts
        or path.is_symlink()
        or any(p.is_symlink() for p in path.parents)
    ):
        raise ValueError(f"Unsafe local path: {path}")
    return path


def _revision(revision):
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Expected a full, immutable Hub commit SHA")
    return revision


def _dataset(api, repo_id, private, revision):
    if not isinstance(repo_id, str) or not re.fullmatch(
        r"eczech/[a-zA-Z0-9][a-zA-Z0-9._-]*", repo_id
    ):
        raise ValueError("Expected an exact dataset ID owned by eczech")
    if (
        type(private) is not bool
        or api.endpoint.rstrip("/") != "https://huggingface.co"
    ):
        raise ValueError(
            "Expected an explicit visibility and the Hugging Face Hub endpoint"
        )
    info = api.dataset_info(repo_id=repo_id, revision=revision)
    if (
        info.id != repo_id
        or info.private is not private
        or getattr(info, "author", "eczech") not in ("eczech", None)
    ):
        raise ValueError(f"Dataset identity or visibility mismatch: {repo_id}")
    head = _revision(info.sha)
    if revision != "main" and head != revision:
        raise ValueError(f"Hub did not return the requested commit: {repo_id}")
    return head


def _hashes(stream, size):
    sha = hashlib.sha256()
    blob = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
    n = 0
    while chunk := stream.read(CHUNK):
        n += len(chunk)
        if n > size:
            raise ValueError("Local file exceeds expected size")
        sha.update(chunk)
        blob.update(chunk)
    if n != size:
        raise ValueError("Local file size differs from expected size")
    return sha.hexdigest(), blob.hexdigest()


def _local_blob(asset):
    path = _asset(asset)
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != asset.size:
            raise ValueError(f"Expected a regular file of {asset.size} bytes: {path}")
        sha, blob = _hashes(stream, asset.size)
        if sha != asset.sha256:
            raise ValueError(f"Local SHA-256 mismatch: {path}")
        return blob


def _files(api, repo_id, revision, paths):
    out = {}
    paths = list(paths)
    for offset in range(0, len(paths), 250):
        batch = paths[offset : offset + 250]
        records = api.get_paths_info(
            repo_id=repo_id, repo_type="dataset", revision=revision, paths=batch
        )
        for r in records:
            if r.path not in batch or r.path in out or not hasattr(r, "blob_id"):
                raise ValueError(
                    f"Unexpected, duplicate or non-file Hub entry: {r.path}"
                )
            out[r.path] = r
    return out


def _remote(asset, record, blob=None):
    if record is None or type(record.size) is not int or record.size != asset.size:
        raise ValueError(f"Missing remote file or size mismatch: {asset.remote_path}")
    if record.lfs is not None:
        if record.lfs.sha256 != asset.sha256 or record.lfs.size != asset.size:
            raise ValueError(f"Remote LFS metadata mismatch: {asset.remote_path}")
    else:
        if getattr(record, "xet_hash", None) or not re.fullmatch(
            "[0-9a-f]{40}", record.blob_id or ""
        ):
            raise ValueError(
                f"Missing verifiable Git or LFS identity: {asset.remote_path}"
            )
        if blob is not None and record.blob_id != blob:
            raise ValueError(f"Remote Git blob mismatch: {asset.remote_path}")


def verify_assets(api, *, repo_id, private, revision, assets):
    """Compare local bytes with the Git or LFS identity at an immutable revision."""
    _dataset(api, repo_id, private, _revision(revision))
    assets = list(assets)
    records = _files(api, repo_id, revision, {a.remote_path for a in assets})
    for asset in assets:
        _remote(asset, records.get(asset.remote_path), _local_blob(asset))


def _operation(asset):
    from huggingface_hub import CommitOperationAdd

    op = CommitOperationAdd(
        path_in_repo=asset.remote_path, path_or_fileobj=asset.local_path
    )
    if op.upload_info.size != asset.size or op.upload_info.sha256.hex() != asset.sha256:
        raise ValueError(
            f"Local file changed while preparing upload: {asset.local_path}"
        )
    return op


def upload_assets(api, *, repo_id, private, assets, message):
    """Return the verified commit. Existing remote paths must already match."""
    head = _dataset(api, repo_id, private, "main")
    files = {}
    for asset in assets:
        blob = _local_blob(asset)
        previous = files.get(asset.remote_path)
        if previous is not None and (previous[0].sha256, previous[0].size) != (
            asset.sha256,
            asset.size,
        ):
            raise ValueError(f"Conflicting assets for {asset.remote_path}")
        files[asset.remote_path] = (asset, blob)
    if not files:
        raise ValueError("Choose at least one asset")
    present = _files(api, repo_id, head, files)
    for name, record in present.items():
        asset, blob = files[name]
        _remote(asset, record, blob)
    additions = [
        _operation(asset) for name, (asset, _) in files.items() if name not in present
    ]
    if not additions:
        return head
    commit = api.create_commit(
        repo_id=repo_id,
        repo_type="dataset",
        revision="main",
        parent_commit=head,
        operations=additions,
        commit_message=message,
    )
    revision = _revision(commit.oid)
    _dataset(api, repo_id, private, revision)
    stored = _files(api, repo_id, revision, files)
    for name, (asset, blob) in files.items():
        _remote(asset, stored.get(name), blob)
    return revision


@contextmanager
def _stream(api, repo_id, revision, remote):
    import httpx
    from huggingface_hub import hf_hub_url
    from huggingface_hub.utils import build_hf_headers

    url = hf_hub_url(
        repo_id, remote, repo_type="dataset", revision=revision, endpoint=api.endpoint
    )
    headers = build_hf_headers(token=api.token)
    headers["Accept-Encoding"] = "identity"
    with httpx.stream(
        "GET", url, headers=headers, follow_redirects=True, timeout=60
    ) as response:
        response.raise_for_status()
        yield response.iter_bytes(CHUNK)


def restore_asset(api, *, repo_id, private, revision, asset):
    """Verify one pinned file, using at most its expected size in temporary disk space."""
    path = _asset(asset)
    _dataset(api, repo_id, private, _revision(revision))
    record = _files(api, repo_id, revision, [asset.remote_path]).get(asset.remote_path)
    _remote(asset, record)
    if path.exists():
        _remote(asset, record, _local_blob(asset))
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path.parent).free < asset.size:
        raise OSError(f"Insufficient local space to restore {asset.remote_path}")
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
        try:
            n = 0
            sha = hashlib.sha256()
            blob = hashlib.sha1(f"blob {asset.size}\0".encode(), usedforsecurity=False)
            with _stream(api, repo_id, revision, asset.remote_path) as chunks:
                for chunk in chunks:
                    n += len(chunk)
                    if n > asset.size:
                        raise ValueError(
                            f"Download exceeds expected size: {asset.remote_path}"
                        )
                    sha.update(chunk)
                    blob.update(chunk)
                    temp.write(chunk)
            if n != asset.size or sha.hexdigest() != asset.sha256:
                raise ValueError(
                    f"Downloaded size or SHA-256 mismatch: {asset.remote_path}"
                )
            _remote(asset, record, blob.hexdigest())
            temp.flush()
            os.fsync(temp.fileno())
            # Atomic no-clobber publication. Concurrent matching restores can share a result.
            try:
                os.link(tmp, path)
            except FileExistsError:
                _remote(asset, record, _local_blob(asset))
        finally:
            tmp.unlink(missing_ok=True)
    return path
