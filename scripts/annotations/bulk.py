"""Count a native GFF release without retaining a second copy of its intervals."""

import functools
import subprocess
import tempfile
from pathlib import Path

import project

SOURCE = Path(__file__).parent
CACHE = project.ROOT / "data/support/cache"


@functools.cache
def rules():
    db = project.connect()
    try:
        names = dict(db.execute("select id,tier_id from annotation_decisions"))
        names.update({"open." + k[8:]: 4 for k in list(names) if k.startswith("exclude.")})
        return names
    finally:
        db.close()


@functools.cache
def executable():
    import hashlib

    code = (SOURCE / "gff.cpp").read_bytes() + (SOURCE / "counts.h").read_bytes()
    cmd = CACHE / ("count-" + hashlib.sha256(code).hexdigest()[:16])
    CACHE.mkdir(parents=True, exist_ok=True)
    if not cmd.exists():
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            dest = Path(tmp) / "count"
            subprocess.run(
                ["c++", "-std=c++17", "-O3", str(SOURCE / "gff.cpp"), "-lz", "-o", str(dest)], check=True
            )
            dest.replace(cmd)
    return cmd


def gff_counts(
    raw,
    provider,
    producer="",
    family="ncbi",
    sizes=None,
    verified=None,
    remap=None,
    extra_rules=None,
    model_remap=None,
    families=None,
):
    """Apply documented release/feature/model corrections before distinct counting."""
    cmd = executable()
    with tempfile.NamedTemporaryFile(mode="w", dir=CACHE) as cfg:
        for k, tier in (rules() | (extra_rules or {})).items():
            print(k, tier or 0, sep="\t", file=cfg)
        for aliases in (remap, model_remap):
            for key, value in (aliases or {}).items():
                parts = [key] if isinstance(key, str) else list(key)
                print(*(["*"] * (3 - len(parts)) + parts + [value]), sep="\t", file=cfg)
        cfg.flush()
        lines = subprocess.check_output(
            [
                cmd,
                raw,
                sizes or "/dev/null",
                verified or "/dev/null",
                family,
                producer or "",
                "/dev/null",
                provider,
                cfg.name,
            ]
            + ([families] if families else []),
            text=True,
        )
    return parse_counts(lines)


def parse_counts(lines):
    """Decode the per-tier totals emitted by counts.h."""
    counts = {}
    for line in lines.splitlines():
        f, tier, kind, *columns = line.split("\t")
        v = counts.setdefault(f, {}).setdefault(tier, {"why": {}, "examples": {}})
        if kind == "counts":
            rec, n, t, full, nc, tc, fc, bound = map(int, columns)
            v.update(records=rec, n=n)
            if tier in ("1", "2", "3"):
                v.update(t=t, full=full, through=[nc, tc, fc], bound=bool(bound))
        else:
            reason, number, example = columns
            v["why"][reason] = int(number)
            v["examples"][reason] = example
    return counts
