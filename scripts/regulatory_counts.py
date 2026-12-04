"""Coordinate releases used by the atlas. Run with scratch directory and source atlas."""

import csv
import io
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
from pathlib import Path

from annotation_counts import measure, parse, stream

PLANTS = {
    "Zm": "Zea mays",
    "Sb": "Sorghum bicolor",
    "Sl": "Solanum lycopersicum",
    "At": "Arabidopsis thaliana",
}
GEO = "https://ftp.ncbi.nlm.nih.gov/geo/"
PIG = "https://pmc-oa-opendata.s3.amazonaws.com/PMC11668954.1/zr-45-1313-S1.zip"
PLANT = "https://raw.githubusercontent.com/tobjores/plantGREP/main/data/supplementary_data/SupplementaryData1.xlsx"


def chrom(c):
    return c.removeprefix("chr")


def sizes(build):
    try:
        with stream(
            "https://genome-browser.s3.amazonaws.com/goldenPath/"
            + build
            + "/bigZips/"
            + build
            + ".chrom.sizes"
        ) as lines:
            return {chrom(r.split()[0]): int(r.split()[1]) for r in lines}
    except OSError:
        return {}


def summarize(rows, lens=None, extent=None):
    sums = [0, 0, 0]
    region = defaultdict(set)
    bound = False
    for c, l, h, d in rows:
        if 0 <= l < h and h <= (lens or {}).get(c, h):
            region[c].add((l, h, d))
    for c, xs in region.items():
        length = (lens or {}).get(c)
        if length is None:
            bound = True
            length = max((extent or {}).get(c, 0), max(h for _, h, _ in xs))
        for j, n in enumerate(measure(xs, length)):
            sums[j] += n
    assert sums[0]
    return dict(n=sums[0], t=sums[1], full=sums[2], bound=bound, unit="regions")


def bed(url, strand=False):
    with stream(url) as lines:
        for line in lines:
            a = line.split()
            if len(a) >= 3 and a[1].isdigit() and a[2].isdigit():
                yield chrom(a[0]), int(a[1]), int(a[2]), a[5] if strand else "."


def overlaps(rows):
    index = defaultdict(list)
    for c, l, h, d in rows:
        index[c].append((l, h))
    ends = {}
    for c, v in index.items():
        v.sort()
        ends[c] = list(accumulate((h for _, h in v), max))

    def test(r):
        c, l, h, d = r
        j = bisect_left(index[c], (h,)) - 1
        return j >= 0 and ends[c][j] > l

    return test


def xrows(z, sheets, skip_styles=()):
    shared = []
    for _, row in ET.iterparse(z.open("xl/sharedStrings.xml")):
        if row.tag.endswith("}si"):
            shared.append("".join(row.itertext()))
            row.clear()
    for i in sheets:
        for _, row in ET.iterparse(z.open(f"xl/worksheets/sheet{i}.xml")):
            if row.tag.endswith("}row"):
                if skip_styles and any(c.get("s") in skip_styles for c in row):
                    row.clear()
                    continue
                vals = {}
                for c in row:
                    if not c.get("r"):
                        continue
                    k = c.get("r").rstrip("0123456789")
                    raw = "".join(c.itertext())
                    vals[k] = shared[int(raw)] if c.get("t") == "s" else raw
                yield vals
                row.clear()


def binary(url):
    return io.BytesIO(subprocess.check_output(["curl", "-LfSs", "--max-time", "120", url]))


def plant_reference(species):
    accession, build = {
        "Rice": ("GCF_001433935.1", "IRGSP-1.0"),
        "Sorghum": ("GCF_000003195.3", "Sorghum_bicolor_NCBIv3"),
    }[species]
    a = accession
    name = a + "_" + build
    url = "https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF/" + "/".join(
        [a[4:7], a[7:10], a[10:13], name, name]
    )
    chromosomes = {}
    lens = {}
    with stream(url + "_assembly_report.txt") as lines:
        for row in lines:
            if row.startswith("#"):
                continue
            v = row.split("\t")
            if v[1] == "assembled-molecule" and v[2].isdigit():
                chromosomes[v[6]] = str(int(v[2]))
                lens[str(int(v[2]))] = int(v[8])
    return url, chromosomes, lens


def collect(n, fam, u, build, *, summarize=summarize):
    out = []

    def emit(f, m, summary, url=u, name=n):
        out.append((name, f, dict(k=fam, m=m, s="native", u=url, **summary)))

    if fam in ("Phytozome", "Ensembl"):

        def annotated(lines):
            # A Phytozome gene GFF can omit exon rows, while reporting all
            # of their CDS and terminal UTR pieces. Adjacent pieces join.
            for row in lines:
                yield row
                if fam == "Phytozome":
                    v = row.split("\t", 3)
                    if len(v) == 4 and v[2] in ("CDS", "five_prime_UTR", "three_prime_UTR"):
                        yield "\t".join([*v[:2], "exon", v[3]])

        with stream(u) as lines:
            counts, bound = parse(annotated(lines))
        for f, (r, w, b) in counts.items():
            emit(f, fam + " · " + u.split("/")[-1], dict(n=r, t=w, full=b, unit="regions", bound=bound))
    elif fam == "GENCODE":
        from annotation_counts import RNA

        lens = sizes(build)
        assert lens
        attrs = {}
        with stream(u.replace("CompV", "AttrsV")) as lines:
            for line in lines:
                fields = line.split("\t")
                attrs[fields[4]] = fields[2], fields[6]
        regions = defaultdict(set)
        with stream(u) as lines:
            for line in lines:
                _, tid, seq, d, _, _, l, h, _, starts, ends, *_ = line.split("\t")
                c = chrom(seq)
                if not re.fullmatch(r"\d+|X|Y", c) or c not in lens:
                    continue
                gene, tx = attrs[tid]
                if "pseudo" in gene or "pseudo" in tx:
                    continue
                left, right = int(l), int(h)
                prev = None
                for p, q in zip(starts.strip(",").split(","), ends.strip(",").split(",")):
                    x, y = int(p), int(q)
                    if prev is not None and x > prev:
                        regions["intron"].add((c, prev, x, d))
                    prev = y
                    if left == right:
                        if gene in RNA:
                            regions[RNA[gene]].add((c, x, y, d))
                    else:
                        if left < y and right > x:
                            regions["cds"].add((c, max(x, left), min(y, right), d))
                        if x < left:
                            regions["5utr" if d == "+" else "3utr"].add((c, x, min(y, left), d))
                        if y > right:
                            regions["3utr" if d == "+" else "5utr"].add((c, max(x, right), y, d))
        for f, xs in regions.items():
            emit(
                f,
                "GENCODE "
                + u.split("CompV")[1].split(".")[0]
                + " · "
                + build
                + " · comprehensive transcripts, nuclear chromosomes",
                summarize(xs, lens),
            )
    elif fam == "EPD":
        ref = u.split("_")[-1].split(".")[0]
        emit(
            "promoter",
            "EPDnew · " + ref + " · experimentally supported TSS intervals",
            summarize(bed(u, True), sizes(ref)),
        )
    elif fam == "csRNA":
        with stream(u) as lines:
            rows = [
                (r["chr"], int(r["start"]), int(r["end"]), r["strand"])
                for r in csv.DictReader(lines, delimiter="\t")
                if r["TSS status"].lower() == "valid"
                and r["Promoter Proximal/Distal"].lower() == "proximal"
            ]
        emit("promoter", "csRNA-seq · valid proximal initiation clusters", summarize(rows))
    elif fam == "FANTOM enhancer":
        emit("enhancer", "FANTOM5 · phases 1 and 2 · permissive CAGE candidates", summarize(bed(u)))
    elif fam == "Villar":
        code = {"hg19": "hsa", "mm10": "Mmus", "rn5": "rn5", "turTru1": "Delphinus"}.get(
            build, build.rstrip("0123456789")
        )
        base = "https://ftp.ebi.ac.uk/biostudies/fire/E-MTAB-/633/E-MTAB-2633/Files/" + code + "-H3"
        k4, k27 = [list(bed(base + k + "_replicated-peaks_macs")) for k in ("K4me3", "K27Ac")]
        assert k4 and k27
        extent = defaultdict(int)
        for c, _, h, _ in k4 + k27:
            extent[c] = max(h, extent[c])
        a, b = overlaps(k4), overlaps(k27)
        for f, rows, m in [
            ("promoter", filter(b, k4), "K4me3 overlapping K27ac"),
            ("enhancer", (x for x in k27 if not a(x)), "K27ac without K4me3"),
        ]:
            emit(
                f,
                "Liver · " + build + " · replicated " + m + " · derived candidates",
                summarize(rows, extent=extent),
            )
    elif fam == "SCREEN":
        lens = sizes(build)
        assert lens
        url = (
            "https://downloads.wenglab.org/Registry-V4/"
            + ("GRCh38" if build == "hg38" else build)
            + "-cCREs.bed"
        )
        r = defaultdict(list)
        with stream(url) as lines:
            for line in lines:
                c, l, h, _, _, k, *_ = line.split()
                if k in ("PLS", "pELS", "dELS") and re.fullmatch(r"chr(\d+|X|Y)", c):
                    r["promoter" if k == "PLS" else "enhancer"].append((chrom(c), int(l), int(h), "."))
        for f, x in r.items():
            emit(
                f,
                "SCREEN v4 · "
                + build
                + " · "
                + ("PLS" if f == "promoter" else "pELS + dELS")
                + " candidates",
                summarize(x, lens),
                url,
            )
    elif fam == "Ss-STARR":
        lens = sizes(build)
        assert lens
        series = u.split("=")[-1]
        cells = ["293T", "K562", "LNcap"] if build == "hg38" else ["MEFs", "mESCs"]

        def intervals():
            for cell in cells:
                url = f"{GEO}series/{series[:-3]}nnn/{series}/suppl/{series}_{cell}_silencer.bed.gz"
                with stream(url) as lines:
                    for line in lines:
                        a = line.split()
                        if len(a) != 4 or not a[1].isdigit() or not a[2].isdigit():
                            continue
                        c, l, h = chrom(a[0]), int(a[1]), int(a[2])
                        if re.fullmatch(r"\d+|X|Y", c) and c in lens and 0 < h - l <= 10000:
                            yield c, l, h, "."

        emit(
            "silencer",
            "Ss-STARR-seq · " + build + " · reporter repression in " + " / ".join(cells),
            summarize(intervals(), lens),
        )
    elif fam == "Pig repressor":
        z = zipfile.ZipFile(binary(PIG))
        t = zipfile.ZipFile(io.BytesIO(z.read("Supplementary Table S8.xlsx")))
        rows = []
        for r in xrows(t, [2, 3]):
            if r.get("A", "").startswith("chr"):
                c, l, h = r["A"].rsplit("_", 2)
                rows.append((chrom(c), int(l), int(h), "."))
        assert len(set(rows)) == 23301
        emit(
            "silencer",
            "Sscrofa11.1 · six tissues · chromatin/expression candidates · Table S8, only 20 tested",
            summarize(rows, sizes("susScr11")),
        )
    elif fam == "Plant STARR":
        vals = defaultdict(lambda: defaultdict(set))
        ends = defaultdict(lambda: defaultdict(int))
        z = zipfile.ZipFile(binary(PLANT))
        for r in xrows(z, [1]):
            sp = r.get("A")
            if sp not in PLANTS or not re.fullmatch(sp + r"-\d+", r["B"]):
                continue
            c = r["I"]
            l = int(r["J"]) - 1
            h = int(r["K"])
            ends[sp][c] = max(ends[sp][c], h)
            try:
                v = float(r["H"])
            except (KeyError, ValueError):
                continue
            if v >= 1:
                vals[sp][(c, l, h, ".", r["B"])].add(r["C"])
        for sp, xs in vals.items():
            rows = [x[:4] for x, d in xs.items() if {"fwd", "rev"} <= d]
            emit(
                "enhancer",
                "Plant STARR-seq · 170 bp inserts ≥2× in both orientations in maize protoplasts",
                summarize(rows, extent=ends[sp]),
                name=PLANTS[sp],
            )
    elif fam == "Fly silencer":
        z = zipfile.ZipFile(
            binary("https://ars.els-cdn.com/content/image/1-s2.0-S1097276524008815-mmc2.xlsx")
        )
        rows = [(r["A"], int(r["B"]) - 1, int(r["C"]), ".") for r in xrows(z, [1]) if r["B"].isdigit()]
        assert len(rows) == 837
        emit("silencer", "Drosophila S2 · silencer-seq · Table S1", summarize(rows))
    elif fam == "Rice STARR":
        z = zipfile.ZipFile(binary("https://pmc-oa-opendata.s3.amazonaws.com/PMC6624190.1/mmc3.xlsx"))
        rows = [
            (str(int(r["A"][3:])), int(r["B"]) - 1, int(r["C"]), ".")
            for r in xrows(z, [1])
            if r.get("B", "").isdigit()
        ]
        assert len(rows) == 9642
        emit(
            "enhancer",
            "IRGSP-1.0 · Nipponbare · reporter peaks in both replicates, Table S3",
            summarize(rows, plant_reference("Rice")[2]),
        )
    elif fam == "Smar2C2":
        species = build
        strict = species in ("Rice", "Sorghum")
        starts = defaultdict(set)
        if strict:
            url, chroms, lens = plant_reference(species)
            with stream(url + "_genomic.gff.gz") as lines:
                for row in lines:
                    if "\tmRNA\t" not in row or "partial=true" in row:
                        continue
                    c, _, _, l, h, _, strand, *_ = row.split("\t")
                    if c not in chroms:
                        continue
                    starts[chroms[c], strand].add(int(h if strand == "-" else l))
            starts = {k: sorted(v) for k, v in starts.items()}
            assert starts
        with stream(GEO + "series/GSE197nnn/GSE197144/suppl/filelist.txt") as file:
            files = [r.split("\t")[1] for r in file if "_" + species in r]
        pools = defaultdict(list)
        extent = defaultdict(int)
        for name in files:
            gsm = name.split("_")[0]
            rows = set()
            with stream(f"{GEO}samples/{gsm[:-3]}nnn/{gsm}/suppl/{name}") as lines:
                for line in lines:
                    r = line.split()
                    if len(r) != 5 or r[4] != "TRUE" or int(r[3]) < (10 if strict else 5):
                        continue
                    c, p, d = r[:3]
                    p = int(p)
                    if strict:
                        c = c.removeprefix("Chr").lstrip("0")
                        nearby = starts.get((c, d), [])
                        ix = bisect_left(nearby, p - 100)
                        if ix == len(nearby) or nearby[ix] > p + 100:
                            continue
                    extent[c] = max(extent[c], p)
                    rows.add((c, p - 1, p, d))
            pools["Root" if "Root" in name else "Shoot"].append(rows)
        rows = set().union(*(a & b for a, b in pools.values()))
        assembly = {"Rice": "IRGSP-1.0", "Maize": "AGPv4", "Sorghum": "NCBIv3", "Wheat": "IWGSC"}[
            species
        ]
        rule = "≥10 tags within 100 bp of a same-strand RefSeq mRNA start" if strict else "≥5 tags"
        emit(
            "promoter",
            "Smar2C2 · " + assembly + " · " + rule + " · replicated root or shoot TSS proxy",
            summarize(rows, lens if strict else None, extent),
        )
    assert out
    return out


def jobs(S):
    seen = set()
    for n, s in S.items():
        for entries in s.get("features", {}).values():
            for e in entries:
                k, u = e["k"], e["u"]
                build = ""
                if "phytozome_bundle" in u and u.endswith(".gff3.gz"):
                    k = "Phytozome"
                elif "ensembl" in u and u.endswith(".gff3.gz"):
                    k = "Ensembl"
                elif k == "SCREEN":
                    build = "mm10" if n == "Mus musculus" else "hg38"
                elif k == "Villar" and "E-MTAB-2633" in u:
                    build = e["m"].split(" · ")[1]
                elif k == "Plant STARR" and "xlsx" in u:
                    pass
                elif k == "Smar2C2" and "GSE197144" in u and n != "Glycine max":
                    build = {
                        "Zea mays": "Maize",
                        "Oryza sativa": "Rice",
                        "Triticum aestivum": "Wheat",
                        "Sorghum bicolor": "Sorghum",
                    }[n]
                elif k not in ("EPD", "csRNA", "FANTOM enhancer", "Rice STARR"):
                    continue
                key = (n if k != "Plant STARR" else "plants", k)
                if key in seen:
                    continue
                seen.add(key)
                yield n, k, u, build
    for n, series, asm in [("Homo sapiens", "GSE283488", "hg38"), ("Mus musculus", "GSE274317", "mm10")]:
        yield n, "Ss-STARR", "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=" + series, asm
    for n, bld, version in [("Mus musculus", "mm39", "M39"), ("Homo sapiens", "hg38", "49")]:
        yield (
            n,
            "GENCODE",
            f"https://genome-browser.s3.amazonaws.com/goldenPath/{bld}/database/wgEncodeGencodeCompV{version}.txt.gz",
            bld,
        )
    yield "Drosophila melanogaster", "Fly silencer", "https://doi.org/10.1016/j.molcel.2024.10.041", ""
    yield "Sus scrofa", "Pig repressor", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11668954/", ""


def run(args):
    base, job = args
    path = base / (job[0] + "-" + job[1] + ".json")
    if path.exists():
        return
    try:
        path.write_text(json.dumps(collect(*job)))
    except Exception as err:
        print(job[0], job[1], type(err), err, flush=True)


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    cache.mkdir(exist_ok=True)
    S = json.loads(Path(sys.argv[2]).read_text())["species"]
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(run, [(cache, j) for j in sorted(jobs(S), key=lambda j: j[1] == "Phytozome")]))
