"""Recount previously reviewed genomic studies and retain normalized intervals locally."""

import sys
import json
import hashlib
from multiprocessing import get_context
from intervals import CACHE, ROOT, counts, save, load_tsv

sys.path.insert(0, str(ROOT / "scripts"))
import regulatory_counts as releases
import transcript_ends

FAMILIES = {
    "EPD": ("EPD", "C.init"),
    "Villar": ("Villar liver atlas", "P.chromatin"),
    "SCREEN": ("ENCODE SCREEN", "P.chromatin"),
    "FANTOM enhancer": ("FANTOM5", "P.cage"),
    "csRNA": ("Plant csRNA-seq", "C.init"),
    "Smar2C2": ("Smar2C2", "C.init"),
    "Ss-STARR": ("Ss-STARR-seq", "C.reporter"),
    "Fly silencer": ("Silencer-seq", "C.reporter"),
    "Pig repressor": ("Pig repressor atlas", "P.chromatin"),
    "Plant STARR": ("Plant STARR-seq", "C.reporter"),
    "Rice STARR": ("Rice STARR-seq", "C.reporter"),
}
OUT = CACHE / "regulatory"


def capture(rows, lens=None, extent=None):
    return dict(rows=list(rows), sizes=lens or {}, extent=extent or {})


def run(job):
    key = hashlib.sha256(repr(job).encode()).hexdigest()[:16]
    dest = OUT / (key + ".json")
    if dest.exists():
        return
    try:
        output = []
        if job[1] == "ends":
            evidence = transcript_ends.bacterial(job[0], *job[2:], summarize=capture)
        elif job[1] == "yeast":
            evidence = transcript_ends.yeast(summarize=capture)
        else:
            evidence = releases.collect(*job, summarize=capture)
        for name, feature, record in evidence:
            provider, basis = FAMILIES.get(
                record["k"], (name + " transcript map", "C.ends" if feature != "promoter" else "C.init")
            )
            alias = hashlib.sha256((name + feature + record["u"] + record["m"]).encode()).hexdigest()[:20]
            extent = record.pop("extent")
            sizes = record.pop("sizes")
            rows = sorted(set(record.pop("rows")))
            for c, lo, hi, d in rows:
                extent[c] = max(hi, extent.get(c, 0))
            tmp = OUT / (alias + ".tsv")
            with tmp.open("w") as stream:
                for c, lo, hi, d in rows:
                    length = sizes.get(c, extent[c])
                    code = basis if 0 <= lo < hi <= length else "O.range"
                    stream.write(
                        f"{c}\t{length}\t{int(c not in sizes)}\t{feature}\t{lo}\t{hi}\t{d}\t{code}\n"
                    )
            table = load_tsv(tmp)
            tmp.unlink()
            output.append(
                dict(
                    species=name,
                    provider=provider,
                    family=record["k"],
                    label=record["m"],
                    url=record["u"],
                    asset=save(table, f"regulatory/{alias}.parquet"),
                    stats=counts(table),
                )
            )
        dest.write_text(json.dumps(output))
    except Exception as err:
        print(job[:2], str(err), flush=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    species = json.loads((CACHE / "baseline.json").read_text())["species"]
    jobs = [j for j in releases.jobs(species) if j[1] in FAMILIES]
    jobs += [
        ("Bacteroides thetaiotaomicron", "ends", "PMC7366714", "41467_2020_17348_MOESM3_ESM.xlsx"),
        ("Corynebacterium glutamicum", "ends", "PMC3890552", "1471-2164-14-888-S1.zip"),
        ("Saccharomyces cerevisiae", "yeast"),
    ]
    with get_context("spawn").Pool(2, maxtasksperchild=8) as pool:
        list(pool.imap_unordered(run, jobs))
