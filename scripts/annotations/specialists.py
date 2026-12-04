"""Release-specific conversions to genomic, half-open intervals. No coordinate lift."""

import csv
import gzip
import json
import re
import sys
import zipfile
from collections import defaultdict
from multiprocessing import get_context
from intervals import CACHE, digest, counts, save, load_tsv

BASE = CACHE / "special"
OUT = BASE / "results"
OUT.mkdir(exist_ok=True)
URL = {
    n: u
    for f in sorted(BASE.glob("urls*.tsv"))
    for n, u in (s.split(" ", 1) for s in f.read_text().splitlines())
}


def sizes(assembly):
    f = BASE / (assembly + ".sizes")
    return {c: int(n) for c, n in map(str.split, f.read_text().splitlines())} if f.exists() else {}


def write(
    rows,
    tax,
    provider,
    assembly,
    title,
    file,
    *,
    lengths=None,
    url=None,
    donor=None,
    version=None,
    extra=None,
):
    prefix = f"{provider}-{tax}-{assembly}-{file}"
    path = OUT / (prefix + ".json")
    if path.exists():
        return
    lengths = sizes(assembly) if lengths is None else lengths
    data = defaultdict(set)
    for c, x, y, s, f, b in rows:
        if x < 0 or y <= x or (c in lengths and lengths[c] < y):
            b = "O.range"
        if c in ("chrM", "chrMt", "MT", "ChrM", "ChrC", "Mito", "mitorna") or "_alt" in c:
            b = "O.nonprimary"
        data[c].add((f, x, y, s, b))
    if not data:
        raise ValueError(prefix)
    tmp = path.with_suffix(".tsv")
    with tmp.open("w") as out:
        for c, rr in sorted(data.items()):
            n = lengths.get(c, max(y for f, x, y, s, b in rr))
            pre = f"{c}\t{n}\t{int(c not in lengths)}\t"
            for f, x, y, s, b in sorted(rr):
                out.write(f"{pre}{f}\t{x}\t{y}\t{s}\t{b}\n")
    table = load_tsv(tmp)
    tmp.unlink()
    sha = digest(BASE / file)
    dest = provider.lower().replace(" ", "-")
    asset = save(table, f"{dest}/{tax}/{assembly}-{sha[:16]}.parquet")
    info = dict(
        tax=tax,
        provider=provider,
        producer=provider,
        assembly=assembly,
        label=title,
        url=url or URL[file],
        version=version,
        donor=donor,
        sha256=sha,
        asset=asset,
        stats=counts(table),
    )
    if extra:
        info.update(extra)
    path.write_text(json.dumps(info))


def bed_exons(r):
    starts = [int(r[1]) + int(n) for n in r[11].strip(",").split(",")]
    lengths = [int(n) for n in r[10].strip(",").split(",")]
    assert len(starts) == len(lengths) == int(r[9])
    return [(a, a + n) for a, n in zip(starts, lengths)]


def gaps(blocks):
    prev = None
    for a, b in sorted(blocks):
        if prev is not None and prev < a:
            yield prev, a
        prev = max(b, prev or 0)


def toga(file):
    _, tax, donor = file[:-3].split("-")
    asm = URL[file].split("/")[-2].split("__")[-1]

    def rows():
        for line in gzip.open(BASE / file, "rt"):
            r = line.rstrip().split("\t")
            if len(r) < 12:
                continue
            blocks = bed_exons(r)
            basis = "P.projection" if r[8] == "0,0,200" else "O.projection"
            if sum(b - a for a, b in blocks) < 3:
                basis = "O.short"
            for a, b in blocks:
                yield r[0], a, b, r[5], "cds", basis
            for a, b in gaps(blocks):
                yield r[0], a, b, r[5], "intron", basis

    write(rows(), int(tax), "TOGA", asm, "TOGA · " + asm + " · coding projections", file, donor=int(donor))


def gencode(tax, version, asm):
    file = "gencode" + version + "-c.gz"
    attrs = "gencode" + version + "-a.gz"

    def rows():
        info = {}
        for line in gzip.open(BASE / attrs, "rt"):
            r = line.split("\t")
            info[r[4]] = r[2], r[6], r[11]
        for line in gzip.open(BASE / file, "rt"):
            r = line.split("\t")
            _, name, c, s = r[:4]
            g, k, level = info[name]
            basis = "C.havana" if level in ("1", "2") else "P.model"
            if "pseudo" in k + g:
                basis = "O.pseudo"
            if "_" in c:
                basis = "O.nonprimary"
            a, b = map(int, r[6:8])
            ex = list(zip(*[[int(x) for x in side.strip(",").split(",")] for side in r[9:11]]))
            coding = "O.partial" if "incmpl" in r[13:15] else basis
            if sum(max(0, min(b, y) - max(a, x)) for x, y in ex) < 3:
                coding = "O.short"
            for x, y in gaps(ex):
                yield c, x, y, s, "intron", basis
            for x, y in ex:
                if a < b:
                    if x < b and y > a:
                        yield c, max(x, a), min(y, b), s, "cds", coding
                    if x < a:
                        yield c, x, min(y, a), s, "5utr" if s == "+" else "3utr", coding
                    if y > b:
                        yield c, max(x, b), y, s, "3utr" if s == "+" else "5utr", coding
                elif k.lower() in ("trna", "rrna", "lncrna", "snrna", "snorna"):
                    yield c, x, y, s, k.lower(), basis

    write(
        rows(),
        tax,
        "GENCODE",
        asm,
        "GENCODE " + version + " · comprehensive",
        file,
        version=version,
        extra={"inputs": {URL[attrs]: digest(BASE / attrs)}},
    )


def regulatory():
    assemblies = dict(
        hg38=9606,
        mm10=10090,
        xenTro9=8364,
        braFlo2=7739,
        anoCar2=28377,
        felCat9=9685,
        panTro6=9598,
        rheMac10=9544,
        bosTau9=9913,
    )
    assemblies["Python_molurus_bivittatus-5.0.2"] = 176946
    assemblies["MPIMG_talOcc4v2.1"] = 50954
    vista = defaultdict(list)
    for r in csv.DictReader(gzip.open(BASE / "vistaloc.gz", "rt"), delimiter="\t"):
        if r["curation_status"] != "positive":
            continue
        c, a, b = re.split("[:-]", r["coord"])
        vista[r["assembly"]].append((c, int(a) - 1, int(b), ".", "enhancer", "C.reporter"))
    for asm, rows in vista.items():
        write(
            rows,
            assemblies[asm],
            "VISTA",
            asm,
            "VISTA · positive loci on the original DNA reference",
            "vistaloc.gz",
        )
    for file, tax, asm in [("sno-h.tsv", 9606, "hg38"), ("sno-m.tsv", 10090, "mm39")]:
        rows = []
        for r in csv.DictReader(open(BASE / file), delimiter="\t"):
            basis = "C.sno" if r["is_expressed"] == "True" else "P.sno"
            if int(r["end"]) - int(r["start"]) + 1 != int(r["length"]):
                basis = "O.range"
            rows.append(("chr" + r["chr"], int(r["start"]) - 1, int(r["end"]), r["strand"], "snorna", basis))
        write(rows, tax, "snoDB", asm, "snoDB 3 · expression flag", file, version="3")
    for k, feature in [("p", "promoter"), ("e", "enhancer")]:
        file = "dog-r" + k + ".gz"
        rows = []
        for r in csv.reader(gzip.open(BASE / file, "rt")):
            if r[0].startswith("Unnamed"):
                continue
            c, a, b, s = re.match(r"(.+):(\d+)-(\d+);(.)", r[0]).groups()
            rows.append(
                (c, int(a) - 1, int(b), "." if s == "*" else s, feature, "C.init" if k == "p" else "P.cage")
            )
        write(
            rows,
            9612,
            "DoGA",
            "canFam4",
            "DoGA · domestic dog · robust CAGE " + feature,
            file,
            version="GSE313038",
        )
    file = "supp_gr.267336.120_Supplemental_File.zip"
    rows = []
    with zipfile.ZipFile(BASE / file) as z:
        for line in z.open("Supplemental_File_S5.gtf"):
            if line.startswith(b"#"):
                continue
            r = line.decode().split("\t")
            rows.append(("chr" + r[0], int(r[3]) - 1, int(r[4]), r[6], "promoter", "C.init"))
    write(rows, 9913, "FAANG", "bosTau9", "FAANG · RAMPAGE genic start clusters · S5", file)
    rows = []
    with zipfile.ZipFile(BASE / "bov.zip") as z:
        for filename in z.namelist():
            n = filename.split("/")[-1]
            if not n.endswith(".gz") or "signature" in n:
                continue
            for line in gzip.open(z.open(filename), "rt"):
                if line.startswith("#"):
                    continue
                r = line.strip().split("\t")
                if n.startswith("BC_") and ".bed." in n:
                    rows.append(("chr" + r[0], int(r[1]), int(r[2]), ".", "enhancer", "P.cage"))
                if n.startswith("TSS_") and ".gff3." in n and "txType=promoter;" in line:
                    rows.append(("chr" + r[0], int(r[3]) - 1, int(r[4]), r[6], "promoter", "C.init"))
    write(rows, 9913, "BovReg", "bosTau9", "BovReg · three populations · CAGE · S4", "bov.zip")


def plants():
    ids = {r.split("\t")[3].split(";")[1] for r in open(BASE / "at.bed") if ";Isoseq\t" in r}

    def rows():
        for line in open(BASE / "at.bed"):
            r = line.rstrip().split("\t")
            if r[3].split(";")[1] in ids:
                for a, b in gaps(bed_exons(r)):
                    yield r[0], a, b, r[5], "intron", "C.longread"
        features = {"CDS": "cds", "five_prime_utr": "5utr", "three_prime_utr": "3utr"}
        for line in open(BASE / "at.gtf"):
            r = line.split("\t")
            if r[2] in features and r[8].split('transcript_id "')[1].split('"')[0] in ids:
                yield r[0], int(r[3]) - 1, int(r[4]), r[6], features[r[2]], "P.orf"

    lengths = {
        "Chr" + r[0]: int(r[8])
        for line in open(CACHE / "models/0.txt")
        if not line.startswith("#")
        for r in [line.split("\t")]
    }
    write(
        rows(),
        3702,
        "AtRTD",
        "TAIR10",
        "AtRTD3 · Iso-Seq subset",
        "at.gtf",
        lengths=lengths,
        version="3",
        extra={"inputs": {URL["at.bed"]: digest(BASE / "at.bed")}},
    )


def archaea():
    import xlrd

    file = "msb200942-s2.xls"
    sheet = xlrd.open_workbook(str(BASE / file)).sheet_by_index(1)
    rows = []
    for i in range(1, sheet.nrows):
        r = sheet.row_values(i)
        if not r[5] or r[9]:
            continue
        s = "+" if r[3] == "For" else "-"
        # Fractional boundary estimates from a tiling array, rounded to the nearest base.
        for n, f in enumerate(["5utr", "3utr"]):
            if r[12 + n] != 1 or not isinstance(r[1 + n], float) or not isinstance(r[14 + n], float):
                continue
            tip, edge = round(r[1 + n]), round(r[14 + n])
            if n == 0:
                rows.append((r[0], tip - 1, tip, s, "promoter", "C.tiling"))
            left = (s == "+") == (n == 0)
            a, b = (tip - 1, edge - 1) if left else (edge, tip)
            if a < b:
                rows.append((r[0], a, b, s, f, "C.tiling"))
    write(
        rows,
        2242,
        "Halobacterium transcript map",
        "NRC-1",
        "NRC-1 · manually verified transcript boundaries · S2",
        file,
    )


def pig_reporter():
    import io, openpyxl

    with zipfile.ZipFile(BASE / "pig.zip") as z:
        sheet = openpyxl.load_workbook(
            io.BytesIO(z.read("Supplementary Table S2.xlsx")), read_only=True
        ).worksheets[0]
        # Figure 7. Significant activation above the promoter control in any of
        # PIEC, ST, PK15. No significant repression below control is marked.
        significant = {4, 5, 6, 7, 9, 10, 13, 15, 18, 19, 23, 24, 27, 29, 30}
        rows = []
        for name, pos in list(sheet.values)[2:]:
            if name and name.startswith("R") and int(name[1:]) in significant:
                c, x, y = pos.split("_")
                rows.append((c, int(x), int(y), ".", "enhancer", "C.reporter"))
        assert len(rows) == len(significant)
    write(
        rows,
        9823,
        "Pig repressor atlas",
        "Sscrofa11.1",
        "Reporter activation · Figure 7 and Table S2",
        "pig.zip",
        url="https://pmc.ncbi.nlm.nih.gov/articles/PMC11668954/#fig7",
    )


def fantom():
    for asm, t in [("hg19", 9606), ("mm9", 10090), ("rn6", 10116), ("rheMac8", 9544), ("canFam3", 9612)]:
        ann = next(BASE.glob(asm + "*cage*ann.txt.gz"))
        file = ann.name.replace("_ann.txt.gz", "_coord.bed.gz")
        ids = set()
        for line in gzip.open(ann, "rt"):
            if line.startswith("#"):
                continue
            r = line.rstrip().split("\t")
            if asm in ("hg19", "mm9"):
                assigned = len(r) > 3 and "_5end" in r[3]
            else:
                assigned = r[1] not in (".", "NA", "") or r[5] not in (".", "NA", "")
            if assigned:
                ids.add(r[0])

        def rows():
            for line in gzip.open(BASE / file, "rt"):
                r = line.rstrip().split("\t")
                if len(r) > 5 and r[3] in ids:
                    yield r[0], int(r[1]), int(r[2]), r[5], "promoter", "C.init"

        write(
            rows(),
            t,
            "FANTOM5",
            asm,
            "FANTOM5 · CAGE peaks assigned to transcript starts",
            file,
            extra={"inputs": {URL[ann.name]: digest(ann)}},
        )


def fly():
    # These files specify a peak summit only. Keep strong independently
    # repeated loci where even a one-base convention change preserves the tile.
    from bisect import bisect_left

    inputs = {}
    rows = set()
    for tissue in ["S2", "OSC"]:
        peaks = []
        for file in sorted(BASE.glob("*_" + tissue + "_STARRseq_rep*.gz")):
            inputs[URL[file.name]] = digest(file)
            candidates = defaultdict(list)
            for line in gzip.open(file, "rt"):
                c, x, enrichment, p = line.split()[:4]
                if float(enrichment) >= 1 and float(p) < 0.001:
                    candidates[c].append(int(x))
            peaks.append(candidates)
        assert len(peaks) == 2
        for c, points in peaks[0].items():
            replicate = sorted(peaks[1][c])
            for x in points:
                j = bisect_left(replicate, x - 250)
                if j < len(replicate) and replicate[j] <= x + 250 and x % 2048:
                    rows.add((c, x - 1, x, ".", "enhancer", "C.summit"))
    write(
        rows,
        7227,
        "Fly STARR",
        "dm3",
        "D. melanogaster · repeated reporter peaks in S2 or OSC",
        file.name,
        url="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE40739",
        extra={
            "inputs": inputs,
            "note": "Summits are window anchors. The assay does not define individual enhancer bases.",
        },
    )


def starts():
    import openpyxl

    for tax, provider, asm, file in [
        (1148, "Synechocystis sp. PCC 6803 transcript map", "PCC 6803", "supp_dsu018_dsu018supp.xlsx"),
        (33903, "Streptomyces start map", "MA-4680", "12864_2022_8314_MOESM2_ESM.xlsx"),
        (311400, "T. kodakarensis start map", "KOD1", "12864_2014_6679_MOESM2_ESM.xlsx"),
    ]:
        rows = []
        book = openpyxl.load_workbook(BASE / file, read_only=True, data_only=True)
        for r in book.worksheets[0].values:
            trailer = None
            if tax == 1148:
                if r[0] != "Chr" or not str(r[5]).startswith("g"):
                    continue
                pos, stop, strand, length = r[2], r[3], r[4], r[8]
                trailer = r[9]
            elif tax == 33903:
                if r[4] != "P":
                    continue
                pos, strand, length = r[0], r[1], r[5]
            else:
                if r[1] != "primary" or r[3] != r[7]:
                    continue
                pos, strand = r[2:4]
                # Primary gene-associated starts. The intervening stretch can
                # cross other features, so no UTR is inferred without a label.
                length = None
            pos = int(pos)
            rows.append(("Chr", pos - 1, pos, strand, "promoter", "C.init"))
            if isinstance(length, (float, int)) and length > 0:
                n = int(length)
                a, b = (pos - 1, pos - 1 + n) if strand == "+" else (pos - n, pos)
                rows.append(("Chr", a, b, strand, "5utr", "C.ends"))
            if isinstance(trailer, (float, int)) and trailer > 0:
                n = int(trailer)
                stop = int(stop)
                a, b = (stop - n, stop) if strand == "+" else (stop - 1, stop - 1 + n)
                rows.append(("Chr", a, b, strand, "3utr", "C.ends"))
        write(rows, tax, provider, asm, "Primary transcript starts and explicitly assigned ends", file)


if __name__ == "__main__":
    if "--toga" in sys.argv:
        with get_context("spawn").Pool(3, maxtasksperchild=10) as pool:
            list(pool.imap_unordered(toga, [f.name for f in BASE.glob("toga-*.gz")]))
    else:
        regulatory()
        archaea()
        plants()
        gencode(9606, "49", "hg38")
        gencode(10090, "M39", "mm39")
        pig_reporter()
        fantom()
        fly()
        starts()
