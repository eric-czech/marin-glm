"""Recount primary data deposits for start sites and enhancer activity."""

import gzip
import hashlib
import json
import re

from annotations.specialist_imports import digest, fetch
from annotations.specialist_imports.atlas import lengths
from annotations.specialist_imports.native import CACHE, DIR, counted, member_path
from annotations.specialist_imports.regulatory import release

GHOST = "Ghost"
SZN = "https://bioinfo.szn.it/ciona-robusta/"
KY = "https://ghost.zool.kyoto-u.ac.jp/"
PROVIDERS = [
    dict(
        id=GHOST,
        name="Ghost (Kyoto)",
        notes="Kyoto Ciona robusta models. KH 2012 is also distributed by ANISEED. Its redistributed copy has the same origin.",
        reference=KY,
    ),
    dict(
        id="Agro-STARR",
        name="Arabidopsis Agro-STARR-seq",
        notes="In vivo reporter peaks in GSE292465. These are separate from the seedling study GSE157030.",
        reference="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE292465",
    ),
]


def ciona():
    t, s = 1774208, "Ciona robusta"
    paper = "https://doi.org/10.2108/zs210102"
    for fn, url, version, v, method, ref in [
        (
            "KH.KHGene.2012.gff",
            "https://bioinfo.szn.it/genoma-repo/Crobusta/ANISEED/KH.KHGene.2012.gff.tbz2",
            "KH 2012",
            "KH",
            "KH evidence-based cDNA models. SZN distributes the ANISEED copy. Ciona intestinalis type A is Ciona robusta.",
            KY + "download_kh.html",
        ),
        (
            "HT.gff",
            KY + "datas/HT.KY21Gene.2.gff3.zip",
            "KY21.2",
            "HT",
            "Satou et al. manually inspected the prior KY set using cDNA and RNA-seq evidence. Only the nonSL code identifies experimentally determined transcript starts for promoter evidence. SL is a trans-splice acceptor and ND is an inferred end.",
            paper,
        ),
    ]:
        path = member_path(
            url, "KH.KHGene.2012.gff3" if v == "KH" else "HT.KY21Gene.2.gff3", fn
        )
        promoters = []
        models = {}
        with open(path) as f:
            for line in f:
                if "\tmRNA\t" not in line:
                    continue
                ch, _, _, lo, hi, _, strand, _, attr = line.split("\t")
                tx = re.search(r"\bID=([^;]+)", attr).group(1)
                if ".ND" in tx:
                    models[tx, "5utr", "open.origin"] = "submit.build"
                if v == "HT" and ".nonSL" in tx:
                    assert strand in ("+", "-")
                    b = int(lo if strand == "+" else hi)
                    promoters.append((ch, b - 1, b, strand, "promoter", "C.cap"))
        row = counted(
            t,
            s,
            v,
            version,
            GHOST,
            "Kyoto University",
            url,
            path,
            method,
            ref,
            models=models,
        )
        row["release"]["provenance"]["digest_scope"] = "Extracted GFF"
        if promoters:
            assert len(promoters) == 27888
            block = release(
                t, v, s, GHOST, GHOST, url, version, path, promoters, {}, method, paper
            )
            row["counts"]["promoter"] = block["counts"]["promoter"]
        else:
            row["release"]["provenance"]["redistribution"] = SZN
        yield row


def agro():
    url = "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE292nnn/GSE292465/suppl/GSE292465_Agro-STARR-Seq_merged.narrowPeak.gz"
    path = fetch(url, DIR / "at.starr.gz")
    _, sizes = lengths("at")
    rows = []
    with gzip.open(path, "rt") as f:
        for line in f:
            ch, a, b, _, _, sgn, _, _, logq, _ = line.split()
            if ch in ["Mt", "Pt"]:
                continue
            assert float(logq) >= 1.30
            rows.append((ch, int(a), int(b), sgn, "enhancer", "C.reporter"))
    return release(
        3702,
        "TAIR10",
        "Arabidopsis thaliana",
        "Agro-STARR",
        "GSE292465",
        url,
        "GSE292465 · merged peaks",
        path,
        rows,
        {},
        "Nuclear peaks in the deposited Agro-STARR-seq output versus input library (q ≤ 0.05). Reporter activity supports enhancement in this assay context.",
        "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSM8859563",
        sizes=sizes,
    )


def horse():
    import pyBigWig

    tree = json.loads(
        fetch(
            "https://api.github.com/repos/FinnoLab/FAANGtracks/git/trees/4a648514bbf3a6134c553264582da857db12ec6d?recursive=1",
            DIR / "horse.json",
        ).read_text()
    )
    path = "hubDirectory/equCab3/bigBed/ChromHMM/"
    sha = tree["sha"]
    src = "https://github.com/FinnoLab/FAANGtracks/tree/" + sha + "/" + path
    sizes, files, rows = {}, [], []
    active = {
        "3_Active TSS": "promoter",
        "4_CTCF/Active TSS": "promoter",
        "9_Active promoter": "promoter",
        "8_Active enhancer": "enhancer",
        "10_CTCF/Active enhancer": "enhancer",
    }
    for k in tree["tree"]:
        if not k["path"].startswith(path):
            continue
        url = (
            f"https://raw.githubusercontent.com/FinnoLab/FAANGtracks/{sha}/" + k["path"]
        )
        raw = fetch(url, DIR / k["path"].split("/")[-1])
        data = raw.read_bytes()
        assert (
            hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == k["sha"]
        )
        files.append((raw.name, digest(raw)))
        with pyBigWig.open(str(raw)) as bb:
            for ch, size in bb.chroms().items():
                if ch not in {"chr" + str(n) for n in range(1, 32)} | {"chrX"}:
                    continue
                assert sizes.setdefault(ch, size) == size
                for a, b, info in bb.entries(ch, 0, size) or []:
                    feat = active.get(info.split("\t")[0])
                    if feat:
                        # Each BED12 record packs one state across an entire
                        # chromosome, with empty sentinel blocks at its bounds.
                        fields = info.split("\t")
                        widths = fields[7].rstrip(",").split(",")
                        offsets = fields[8].rstrip(",").split(",")
                        assert len(widths) == len(offsets) == int(fields[6])
                        for w, d in zip(widths, offsets):
                            if int(w) == 0:
                                continue
                            start = a + int(d)
                            end = start + int(w)
                            assert a <= start < end <= b
                            rows.append((ch, start, end, ".", feat, "P.chromatin"))
    assert len(files) == 12
    manifest = DIR / "equcab_hmm.json"
    manifest.write_text(json.dumps(files))
    method = "Primary chromosome locations from 12 tissues in the equine FAANG hub. Active promoter states 3, 4 and 9 and active enhancer states 8 and 10 follow the deposited ChromHMM labels. Poised, primed, flanking and nonspecific states are excluded."
    row = release(
        9796,
        "equCab3",
        "Equus caballus",
        "FAANG",
        "Finno Lab",
        src,
        "Equine FAANG · 12 tissues",
        manifest,
        rows,
        {},
        method,
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC10013926/",
        sizes,
    )
    row["release"]["provenance"].update(
        digest_scope="JSON list of file names and SHA-256 values",
        archive_commit=sha,
        tissues=[n.split("_")[0] for n, d in files],
    )
    return row


if __name__ == "__main__":
    with gzip.open(CACHE / "supplements.part.gz", "wt") as f:
        for row in [*ciona(), agro(), horse()]:
            print(
                row["scientific_name"],
                {
                    f: {k: x["n"] for k, x in c.items()}
                    for f, c in row["counts"].items()
                },
            )
            print(json.dumps(row), file=f)
    (CACHE / "supplements.part.gz").replace(CACHE / "supplements.jsonl.gz")
    (CACHE / "supplements-providers.json").write_text(json.dumps(PROVIDERS))
