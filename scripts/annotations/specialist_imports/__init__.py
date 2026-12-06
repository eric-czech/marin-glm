"""Optional imports of native annotation coordinates from specialist providers.

These programs emit per-reference counts under data/support/cache. They
do not change the project database or run during a site build.
"""

import subprocess

import project

CACHE = project.CACHE / "plants"
digest = project.sha


def fetch(url, path):
    if path.exists() and path.stat().st_size:
        return path
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(path.suffix + ".part")
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--max-time",
            "180",
            "--connect-timeout",
            "20",
            "--retry",
            "4",
            "--retry-all-errors",
            "--output",
            str(tmp),
            url,
        ],
        check=True,
    )
    tmp.replace(path)
    return path
