"""RAP-DB transcript support, PomBase, GtRNAdb gene calls and Rfam family hits."""

from collections import defaultdict
import csv, gzip, json, re, sys, tarfile
from specialists import write, BASE, URL, gaps, bed_exons
from intervals import CACHE, digest


def rap():
    transcript = {}
    file = "rap-models.gz"
    with gzip.open(BASE / "rap-notes.gz", "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            fl = bool(re.search(r"\bAK\d+", r["Transcript evidence"]))
            curated = fl and r["Curation Date"] and re.search(r"[A-Z]\d[A-Z0-9]{4}", r["ORF evidence"])
            transcript[r["Transcript_ID"]] = (fl, curated)

    def rows():
        with tarfile.open(BASE / file) as tar:
            exons = defaultdict(list)
            for name in ["transcripts_exon.gff", "transcripts.gff"]:
                for line in tar.extractfile("IRGSP-1.0_representative/" + name):
                    r = line.decode().rstrip().split("\t")
                    if not r[8].startswith("Parent="):
                        continue
                    parent = r[8].split("=")[1].split(";")[0]
                    c, s, x, y = r[0], r[6], int(r[3]) - 1, int(r[4])
                    if name == "transcripts_exon.gff":
                        if r[2] == "exon":
                            exons[c, s, parent].append((x, y))
                        continue
                    fl, curated = transcript.get(parent, (False, False))
                    f = {"three_prime_UTR": "3utr", "five_prime_UTR": "5utr", "CDS": "cds"}.get(r[2])
                    if f:
                        yield c, x, y, s, f, ("C.rap" if curated else "P.orf")
            for (c, s, parent), xs in exons.items():
                fl, _ = transcript.get(parent, (False, False))
                for a, b in gaps(xs):
                    yield c, a, b, s, "intron", ("C.cdna" if fl else "P.model")
        for line in gzip.open(BASE / "rap-rna.gz", "rt"):
            r = line.split("\t")
            if r[2] in ("tRNA", "rRNA"):
                yield r[0], int(r[3]) - 1, int(r[4]), r[6], r[2].lower(), "P.model"

    write(
        rows(),
        4530,
        "RAP-DB",
        "IRGSP-1.0",
        "RAP-DB · Nipponbare representative transcripts",
        file,
        version="2026-02-05",
        extra={"inputs": {URL[f]: digest(BASE / f) for f in ("rap-notes.gz", "rap-rna.gz")}},
    )


def gt():
    for t, r in json.load(open(BASE / "gts.json")).items():
        file = "gt-" + t + ".bed"
        if not (BASE / file).exists():
            continue
        asm = r["f"]
        rows = []
        for l in open(BASE / file):
            v = l.strip().split("\t")
            if len(v) < 12:
                continue
            b = (
                "O.pseudo"
                if "pseudo" in v[3].lower()
                else "O.trna"
                if re.search("Und|NNN", v[3])
                else "P.scan"
            )
            blocks = bed_exons(v)
            rows.extend((v[0], x, y, v[5], "trna", b) for x, y in blocks)
            rows.extend((v[0], x, y, v[5], "intron", b) for x, y in gaps(blocks))
        if rows:
            write(rows, int(t), "GtRNAdb", asm, "GtRNAdb 22 · " + r["n"], file, version="22")


def rfam():
    types = {}
    for line in gzip.open(BASE / "rfam-fam.gz", "rt", encoding="latin-1"):
        r = line.split("\t")
        path = r[18].lower().replace(" ", "").strip(";").split(";")
        kind = next((k for k in ("snorna", "snrna", "rrna", "trna") if k in path), None)
        if r[0] in ["RF00005", "RF01852"]:
            kind = "trna"
        # Do not count generic snRNA subtypes, regulatory motifs or domains of lncRNAs as whole genes.
        if kind and "gene" in path and (kind != "snrna" or "splicing" in path):
            types[r[0]] = kind
    # Store only sequence names encountered in typed Rfam hits. This avoids loading
    # millions of unused scaffolds from fragmented assembly reports into memory.
    hits = defaultdict(list)
    for line in gzip.open(BASE / "regions.gz", "rt"):
        r = line.split("\t")
        k = types.get(r[0])
        if k:
            a, b = int(r[2]), int(r[3])
            hits[r[1]].append((min(a, b) - 1, max(a, b), "+" if b >= a else "-", k, "P.rfam"))
    sha = digest(BASE / "regions.gz")
    for path in sorted((CACHE / "models").glob("*.txt")):
        f = path.with_suffix(".json")
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        if d["assembly"][:4] not in ("GCF_", "GCA_"):
            continue
        if d["label"].startswith("Carbon-A"):
            continue
        rows = []
        lens = {}
        for line in open(path):
            if line.startswith("#"):
                continue
            r = line.rstrip().split("\t")
            if r[7] != "Primary Assembly" or r[1] not in (
                "assembled-molecule",
                "unplaced-scaffold",
                "unlocalized-scaffold",
            ):
                continue
            c = r[6] if d["assembly"].startswith("GCF_") else r[4]
            ids = {r[4], r[6]} if r[5] == "=" else {c}
            for accession in (x for x in ids if x in hits):
                lens[c] = int(r[8])
                rows.extend((c, *x) for x in hits[accession])
        if rows:
            write(
                rows,
                d["tax"],
                "Rfam",
                d["assembly"],
                "Rfam 15.1 · exact sequence accessions",
                "rfam-fam.gz",
                url=URL["rfam-reg.gz"],
                lengths=lens,
                version="15.1",
                extra={"sha256": sha, "inputs": {URL["rfam-fam.gz"]: digest(BASE / "rfam-fam.gz")}},
            )


def polymerase():
    import xlrd

    # Kutter et al. Table S11 names the reference assemblies. The study's
    # inclusion rule requires reads on both unique flanks and the body.
    builds = [
        (10090, "mm9"),
        (10116, "rn4"),
        (9606, "hg19"),
        (9544, "rheMac2"),
        (9612, "canFam2"),
        (13616, "monDom5"),
    ]
    for i, (t, asm) in enumerate(builds, 2):
        file = f"NIHMS35983-supplement-{i}.xls"
        rows = set()
        ref = asm + ".source.gz"
        models = {
            (r[1], int(r[2]), int(r[3]), r[6]): r[9]
            for r in (line.split("\t") for line in gzip.open(BASE / ref, "rt"))
        }
        for sheet in xlrd.open_workbook(str(BASE / file)).sheets():
            for k in range(2, sheet.nrows):
                r = sheet.row_values(k)
                if not isinstance(r[0], float) or min(r[:3]) < 10:
                    continue
                c, s = r[3], r[8]
                a, b = sorted(map(int, r[4:6]))
                desc = models.get((c, a, b, s))
                if not desc:
                    rows.add((c, a, b, s, "trna", "O.confirm"))
                    continue
                parts = [(a, b)]
                intron = re.search(r"intron at pos (\d+)-(\d+)", desc)
                if intron:
                    x, y = map(int, intron.groups())
                    lo, hi = (a + x - 1, a + y) if s == "+" else (b - y, b - x + 1)
                    parts = [(a, lo), (hi, b)]
                for x, y in parts:
                    rows.add((c, x, y, s, "trna", "C.pol3"))
        write(
            rows,
            t,
            "Pol III atlas",
            asm,
            "Kutter et al. · occupied tRNA loci",
            file,
            extra={"inputs": {URL[ref]: digest(BASE / ref)}},
        )


if __name__ == "__main__":
    if "--rfam" in sys.argv:
        rfam()
    else:
        rap()
        gt()
        polymerase()
