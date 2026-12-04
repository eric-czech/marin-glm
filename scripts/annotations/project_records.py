"""Feature-specific subsets published or adopted by the originating project."""

from collections import Counter, defaultdict
from urllib.parse import unquote
import csv
import tarfile
import re
from bed_evidence import EXTRA, lines, rows, parts, blocks, gaps


def gene_parts(exons, cds, st, c, j, left, right):
    regions = parts(gaps(exons), "intron", j) + parts(cds, "cds", c)
    if cds:
        first, last = cds[0][0], cds[-1][1]
        l = [(x, min(y, first)) for x, y in exons if x < first]
        r = [(max(x, last), y) for x, y in exons if y > last]
        u5, u3 = (l, r) if st == "+" else (r, l)
        regions += parts(u5, "5utr", left) + parts(u3, "3utr", right)
    return regions


def gencode(d):
    k = "GENCODE" + str(d["taxid"])
    tags = defaultdict(set)
    for id, v in rows(EXTRA / (k + "tag")):
        tags[id].add(v)
    attrs = {v[4]: (v[6], v[10], v[11], v[2]) for v in rows(EXTRA / (k + "_0"))}
    for r in rows(EXTRA / k):
        id, seq, st = r[1:4]
        bt, ccds, level, gene = attrs[id]
        s = tags[id]
        a, b = map(int, r[6:8])
        exons = list(zip(*(map(int, v.rstrip(",").split(",")) for v in r[9:11])))
        cds = [(max(x, a), min(y, b)) for x, y in exons if max(x, a) < min(y, b)]
        native = ";".join([bt, "level=" + level, ccds, r[13], r[14], *sorted(s)])
        q = (
            "gc.manual"
            if level == "1"
            else "gc.integrated"
            if level == "2"
            else "gc.pipeline"
        )
        if "TAGENE" in s and not s & {
            "overlaps_pseudogene",
            "not_best_in_genome_evidence",
        }:
            q = "gc.long"
        mane = bool(s & {"MANE_Select", "MANE_Plus_Clinical"})
        c = "gc.coding" if bt == "protein_coding" and (ccds or mane) else "gc.infer"
        if bt != "protein_coding":
            c = "open.biotype"
        if r[13:15] != ["cmpl", "cmpl"] or s & {"cds_start_NF", "cds_end_NF"}:
            c = "open.partial"
        if cds and sum(y - x for x, y in cds) % 3:
            c = "open.frame"
        u = (
            "C.mane"
            if mane and c == "gc.coding"
            else "open.ends"
            if c.startswith("open.")
            else "gc.infer"
        )
        j = "C.mane" if mane else q
        spans = gene_parts(
            exons,
            cds,
            st,
            c,
            j,
            "open.ends" if "mRNA_start_NF" in s else u,
            "open.ends" if "mRNA_end_NF" in s else u,
        )
        if bt.lower() in ("lncrna", "rrna", "snrna", "snorna", "trna"):
            spans += parts(exons, bt.lower(), q)
        issue = (
            "O.nonprimary"
            if "_" in seq
            else "O.pseudo"
            if "pseudo" in bt + gene
            else "open.placement"
            if "not_best_in_genome_evidence" in s
            else None
        )
        if issue:
            spans = [(x, y, f, issue) for x, y, f, _ in spans]
        yield seq, st, id, "GENCODE", native, spans


def atrtd(d):
    k = "AtRTD3702"
    ex = defaultdict(list)
    cd = defaultdict(list)
    for v in rows(EXTRA / k):
        if v[2] not in ("exon", "CDS", "stop_codon"):
            continue
        tid = re.search('transcript_id "([^"]+)"', v[-1])[1]
        dest = ex if v[2] == "exon" else cd
        dest[tid].append((v[0], v[6], int(v[3]) - 1, int(v[4])))
    from plant_evidence import union

    for v in rows(EXTRA / (k + "_0")):
        gene, id, src = v[3].split(";")
        seq, st = v[0], v[5]
        b = blocks(v)
        match = sorted(ex[id]) == [(seq, st, x, y) for x, y in b]
        cds = union([(x, y) for ch, sign, x, y in cd[id] if ch == seq and sign == st])
        code = "P.orf" if match else "open.companion"
        if sum(y - x for x, y in cds) % 3:
            code = "open.frame"
        j = (
            ("C.longread" if src == "Isoseq" else "at.import")
            if match
            else "open.companion"
        )
        yield (
            seq,
            st,
            id,
            src,
            "exons=" + str(match),
            gene_parts(b, cds, st, code, j, code, code),
        )


def rap(d):
    k = "RAP-DB4530"
    flags = {r[0]: r[11:14] for r in rows(EXTRA / (k + "_0"))}
    ex = defaultdict(list)
    cd = defaultdict(list)
    m = {}
    with tarfile.open(EXTRA / k) as tar:
        for file in ("transcripts_exon.gff", "transcripts.gff"):
            for l in tar.extractfile("IRGSP-1.0_representative/" + file):
                v = l.decode().strip().split("\t")
                if len(v) < 9:
                    continue
                a = dict(x.split("=", 1) for x in v[-1].split(";") if "=" in x)
                if v[2] in ("exon", "CDS"):
                    (ex if v[2] == "exon" else cd)[a["Parent"]].append(
                        (int(v[3]) - 1, int(v[4]))
                    )
                if "ID" in a and a["ID"] in flags:
                    m[a["ID"]] = v[0], v[6], a
    for id, (ch, st, a) in m.items():
        r, p, date = flags[id]
        same = all(
            x.replace(", ", ",") == unquote(a.get(n, "")).replace(", ", ",")
            for x, n in zip([r, p], ["Transcript_evidence", "ORF_evidence"])
        )
        ak = bool(re.search(r"\bAK\d{6}\b", r))
        prod = (
            "(UniProt)" in p
            or "(RefSeq)" in p
            or (date and re.search(r"\b[A-Z]\d[A-Z0-9]{4}\b", p))
        )
        c = (
            "rap.protein"
            if ak and prod
            else "rap.lit"
            if "literature" in p.lower()
            else "P.orf"
        )
        j = "C.cdna" if ak else "rap.infer"
        if not same:
            c = j = "open.companion"
        if sum(y - x for x, y in cd[id]) % 3:
            c = "open.frame"
        u = "rap.infer" if same else "open.companion"
        yield (
            ch,
            st,
            id,
            "RAP-DB",
            ";".join([r, p, date]),
            gene_parts(sorted(ex[id]), sorted(cd[id]), st, c, j, u, u),
        )
    rnas = list(rows(EXTRA / (k + "_1")))
    rnaex = defaultdict(list)
    for v in rnas:
        if v[2] == "tRNA_exon":
            parent = re.search(r"Parent=([^;]+)", v[-1])
            if parent:
                rnaex[parent[1]].append((int(v[3]) - 1, int(v[4])))
    for v in rnas:
        if v[2] in ("tRNA", "rRNA"):
            id = v[-1].split(";")[0].removeprefix("ID=")
            b = sorted(rnaex[id]) or [(int(v[3]) - 1, int(v[4]))]
            yield (
                v[0],
                v[6],
                id,
                v[1],
                v[-1],
                parts(b, v[2].lower(), "rap.rna") + parts(gaps(b), "intron", "rap.rna"),
            )


def sno(d):
    f = EXTRA / ("snoDB" + str(d["taxid"]))
    entries = list(csv.DictReader(lines(f), delimiter="\t"))
    copies = Counter(v["sequence"] for v in entries)
    for v in entries:
        q = "sno.expression" if v["is_expressed"] == "True" else "sno.catalog"
        n = copies[v["sequence"]]
        if n > 1 and q == "sno.expression":
            q = "sno.shared"
        native = ";".join(
            [
                v["is_expressed"],
                "copies=" + str(n),
                v["box_type"],
                v["ensembl_id"],
                v["refseq_id"],
                v["rfam_id"],
            ]
        )
        x, y = int(v["start"]) - 1, int(v["end"])
        if y - x != int(v["length"]):
            q = "O.range"
        yield (
            "chr" + v["chr"],
            v["strand"],
            v["snodb_id"],
            "snoDB",
            native,
            [(x, y, "snorna", q)],
        )


def regulatory(d):
    provider = d["provider_id"]
    tax = str(d["taxid"])
    if provider == "EPD":
        for l in lines(EXTRA / ("EPD" + tax)):
            v = l.split()
            p = int(v[6]) if v[5] == "+" else int(v[7]) - 1
            if not int(v[1]) <= p < int(v[2]):
                yield (
                    v[0],
                    v[5],
                    v[3],
                    provider,
                    ";".join(v[1:]),
                    [(int(v[1]), int(v[2]), "promoter", "open.anchor")],
                )
                continue
            yield (
                v[0],
                v[5],
                v[3],
                provider,
                ";".join(v[1:3]),
                [(p, p + 1, "promoter", "epd.anchor")],
            )
    if provider == "ENCODE SCREEN":
        for v in rows(EXTRA / ("ENCODE_SCREEN" + tax)):
            f = {"PLS": "promoter", "dELS": "enhancer", "pELS": "enhancer"}.get(v[5])
            if f != d["feature"]:
                continue
            yield (
                v[0],
                ".",
                v[4],
                v[5],
                v[3],
                [(int(v[1]), int(v[2]), f, "screen.signature")],
            )
    if provider == "VISTA":
        for r in csv.DictReader(lines(EXTRA / "VISTA10090"), delimiter="\t"):
            if r["curation_status"] != "positive" or r["assembly"] != d["assembly_id"]:
                continue
            ch, coord = r["coord"].split(":")
            a, b = map(int, coord.split("-"))
            yield (
                ch,
                ".",
                r["vista_id"],
                provider,
                r["stage"] + ";" + r["tissue"],
                [(a - 1, b, "enhancer", "vista.positive")],
            )
    if provider == "Ss-STARR-seq":
        files = (
            [EXTRA / "silMEF", EXTRA / "silmESC"]
            if tax == "10090"
            else sorted(EXTRA.glob("GSE283488_*bed.gz"))
        )
        assert len(files) == (2 if tax == "10090" else 3)
        for file in files:
            for i, v in enumerate(rows(file)):
                if i == 0 and v[0] == "chr":
                    continue
                if (
                    len(v) != 4
                    or not v[1].isdigit()
                    or not v[2].isdigit()
                    or not re.fullmatch(r"chr([0-9]+|X|Y)", v[0])
                    or not 0 < int(v[2]) - int(v[1]) <= 10000
                ):
                    yield (
                        "?",
                        ".",
                        file.name + "#" + str(i + 1),
                        provider,
                        ";".join(v),
                        [(-1, -1, "silencer", "O.range")],
                    )
                    continue
                yield (
                    v[0],
                    ".",
                    file.name + "#" + str(i + 1),
                    provider,
                    ";".join(v[3:]),
                    [(int(v[1]), int(v[2]), "silencer", "sil.assay")],
                )
