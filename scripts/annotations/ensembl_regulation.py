"""Count primary placements in Ensembl Regulation 2026-08 (requires pyBigWig)."""

import collections
import gzip
import json
import re
from concurrent.futures import ThreadPoolExecutor

import project
from annotations.ensembl import ROOT, fetch, ident

VERSION = "2026-08"
REG = ROOT / "reg"
URL = "https://regulation.ensembl.org/" + VERSION + "/trackhub/"
IDS = {
    "hg38": 9606,
    "mm39": 10090,
    "susScr11": 9823,
    "ARS-UCD2.0": 9913,
    "bGalGal1.mat.broiler.GRCg7b": 9031,
    "Ssal_v3.1": 8030,
    "USDA_OmykA_1.1": 8022,
    "Cypcar_WagV4.0": 7962,
    "dlabrax2021": 13489,
    "ASM1334776v1": 52904,
}
ASM = {"hg38": "GRCh38", "mm39": "GRCm39", "susScr11": "Sscrofa11.1"}


def download():
    fetch(URL + "genomes.txt", REG / "genomes.txt")
    tasks = []
    with ThreadPoolExecutor(3) as jobs:
        for acc, track in re.findall(r"genome (\S+)\s+trackDb (\S+)", (REG / "genomes.txt").read_text()):
            name = track.split("/")[0]
            path = REG / (name + ".txt")
            fetch(URL + track, path)
            link = re.search(r"bigDataUrl (\S+)", path.read_text())[1]
            tasks.append((name, acc, link, jobs.submit(fetch, link, REG / (name + ".bb"))))
        for name, acc, link, job in tasks:
            job.result()
            print(name, acc, link, flush=True)
            yield name, acc, link


PROVIDER = "Ensembl Regulation"
METHODS = {
    "promoter": "Ensembl promoter core. An open chromatin peak overlaps the annotated transcription start of a coding or long noncoding transcript. Accessibility supports activity, but the start and boundaries remain inferred.",
    "enhancer": "Ensembl enhancer. Accessible chromatin with an H3K27ac or H3K4me1 signature. The provider derives enhancer intervals from these experimental signals without requiring a functional reporter or perturbation.",
}


def specifications():
    rules = [
        {
            "id": "ensreg." + f,
            "version": 1,
            "tier_id": 2,
            "status": "assessed",
            "scope": {PROVIDER: [f]},
            "reason": reason,
            "citation": "https://regulation.ensembl.org/2026-08/trackhub/docs/trackhub.html",
        }
        for f, reason in METHODS.items()
    ]
    providers = [
        {
            "id": PROVIDER,
            "name": PROVIDER,
            "notes": "Ensembl integrates ENCODE, FAANG and other species-specific epigenomic experiments with Ensembl/GENCODE transcript starts. Count only its promoter cores and enhancer calls. Broader chromatin regions, EMARs and CTCF sites supply neither label. Input experiments may also underlie other providers.",
            "reference": "https://doi.org/10.21203/rs.3.rs-8007521/v1",
        }
    ]
    (ROOT / "reg-providers.json").write_text(json.dumps(providers, indent=2))
    (ROOT / "reg-decisions.json").write_text(json.dumps(rules, indent=2))


def bigbed(file):
    import pyBigWig

    # Verify the magic footer before passing a download to a native library.
    with file.open("rb") as src:
        start = src.read(4)
        src.seek(-4, 2)
        if start != src.read(4):
            raise ValueError("Truncated bigBed")
    with pyBigWig.open(str(file)) as bb:
        if not bb.isBigBed() or b"featureType" not in bb.SQL():
            raise ValueError("Unrecognized regulatory track")
        for chrom, n in bb.chroms().items():
            for begin, end, data in bb.entries(chrom, 0, n) or ():
                name, _, _, lo, hi, _, kind, _ = data.split("\t", 7)
                if kind not in METHODS:
                    continue
                # BED thick columns mark the core when extended coordinates
                # differ. Ensembl also explicitly exports the core in GFF3.
                left, right = int(lo), int(hi)
                if not (0 <= begin <= left < right <= end <= n):
                    raise ValueError((name, kind, begin, left, right, end, n))
                yield kind, chrom, n, left, right, name


def summary(rows):
    groups = collections.defaultdict(lambda: collections.defaultdict(list))
    lengths, examples = {}, {}
    for kind, chrom, n, lo, hi, name in rows:
        groups[kind][chrom].append((lo, hi))
        lengths[chrom] = n
        examples.setdefault(kind, name)
    counts = {}
    for f, chroms in groups.items():
        records = regions = 0
        widths = (2048, 131072)
        windows = [0, 0]
        for c, ranges in chroms.items():
            records += len(ranges)
            coords = sorted(set(ranges))
            regions += len(coords)
            for i, width in enumerate(widths):
                prev = 0
                for lo, hi in coords:
                    start = lo // width
                    end = min((hi - 1) // width + 1, lengths[c] // width)
                    windows[i] += max(0, end - max(prev, start))
                    prev = max(end, prev)
        key = "ensreg." + f
        counts[f] = {
            "2": {
                "records": records,
                "n": regions,
                "t": windows[0],
                "full": windows[1],
                "through": [regions, *windows],
                "why": {key: records},
                "examples": {key: examples[f]},
            }
        }
    return counts


def pack(name, acc, link, db):
    t = IDS[name]
    asm = ASM.get(name, name)
    species = db.execute("select scientific_name from species where ncbi_taxid=?", (t,)).fetchone()[0]
    if species.lower().replace(" ", "_") not in link:
        raise ValueError("Provider name does not match TaxID")
    raw = REG / (name + ".bb")
    counts = summary(bigbed(raw))
    if counts.keys() != METHODS.keys():
        raise ValueError("Incomplete feature set")
    k = ident({"url": link})
    method = "Core promoters and enhancers from the Ensembl Regulatory Build. The two BED thick fields delimit the core. ENCODE and FAANG inputs may be shared."
    release = {
        "id": k,
        "ncbi_taxid": t,
        "provider_id": PROVIDER,
        "assembly_id": acc,
        "url": link,
        "version": VERSION,
        "sha256": project.sha(raw),
        "name": PROVIDER + " · " + asm + " · " + VERSION,
        "producer": "Ensembl",
        "origin_id": k,
        "provenance": {
            "basis": "bigBed placements",
            "method": method,
            "project_url": URL + name + "/trackDb.txt",
        },
    }
    return {"release": release, "counts": counts, "scientific_name": species, "assembly_name": asm}


def collect():
    specifications()
    db = project.connect()
    staging = ROOT / "regulation.part"
    tracks = list(download())
    with gzip.open(staging, "wt") as out:
        for name, acc, uri in tracks:
            row = pack(name, acc, uri, db)
            print(name, [(k, v["2"]["n"]) for k, v in row["counts"].items()])
            out.write(project.compact(row) + "\n")
    db.close()
    staging.replace(ROOT / "regulation.gz")
    for name, _, _ in tracks:
        (REG / (name + ".bb")).unlink()


if __name__ == "__main__":
    collect()
