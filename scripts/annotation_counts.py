"""Stream versioned NCBI GFF3s. Cache only summary counts; no genomes or intervals on disk."""

import argparse
import gzip
import io
import json
import subprocess
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RNA = {
    "tRNA": "trna",
    "rRNA": "rrna",
    "lncRNA": "lncrna",
    "lnc_RNA": "lncrna",
    "snRNA": "snrna",
    "snoRNA": "snorna",
}
DIRECT = {"CDS": "cds", "five_prime_UTR": "5utr", "three_prime_UTR": "3utr", "intron": "intron"}


@contextmanager
def stream(url):
    with subprocess.Popen(
        ["curl", "-LfSs", "--connect-timeout", "20", "--max-time", "600", url], stdout=subprocess.PIPE
    ) as p:
        with io.TextIOWrapper(
            gzip.GzipFile(fileobj=p.stdout) if url.endswith(".gz") else p.stdout,
            encoding="utf8",
            errors="replace",
        ) as lines:
            yield lines
        if p.wait():
            raise OSError(url)


def windows(spans, size, end):
    """Unique full tiles touched by sorted half-open intervals (overlap on either strand)."""
    stop = count = 0
    for l, h, *_ in spans:
        right = min((h + size - 1) // size, end // size)
        if right > stop:
            count += max(0, right - max(stop, l // size))
            stop = right
    return count


def measure(regions, end):
    ss = sorted(set(regions))
    return [len(ss), windows(ss, 2048, end), windows(ss, 131072, end)]


def attributes(s):
    return dict(p.split("=", 1) for p in s.rstrip().split(";") if "=" in p)


def chromosome(rows, length, result):
    features = defaultdict(set)
    parents = {}
    exons = defaultdict(list)
    coding = defaultdict(list)
    for k, l, h, d, raw in rows:
        a = attributes(raw)
        pid = a.get("Parent", "").split(",")
        id_ = a.get("ID", "")
        if k in ("gene", "pseudogene") or k not in DIRECT and k != "exon":
            kind = RNA.get(a.get("biotype")) or RNA.get(a.get("ncrna_class")) or RNA.get(k)
            if k == "gene":
                kind = RNA.get(a.get("gene_biotype")) or kind
            if (
                k == "pseudogene"
                or a.get("pseudo") == "true"
                or "pseudo" in a.get("gene_biotype", "").lower()
            ):
                kind = "pseudo"
            if id_:
                parents[id_] = (k, kind, pid[0], l, h, d)
        elif a.get("pseudo") != "true":
            for p in pid:
                if k == "CDS":
                    coding[p or id_].append((l, h, d))
                elif k == "exon" and p:
                    exons[p].append((l, h, d))
                elif k in DIRECT:
                    features[DIRECT[k]].add((l, h, d))
    # Transcript features precede children in NCBI files. Handle direct gene->CDS
    # links without inferring introns between different coding products.
    for p in parents.keys() | coding.keys() | exons.keys():
        k, kind, g, l, h, d = parents.get(p, ("", None, "", 0, 0, "."))
        ancestor = parents.get(g, ("", None))[1]
        if "pseudo" in (kind, ancestor):
            continue
        cds = coding.get(p)
        if cds:
            features["cds"].update(cds)
        xx = sorted(set(exons.get(p, ())))
        rna = kind or (
            ancestor if k in ("ncRNA", "misc_RNA", "transcript", "primary_transcript") else None
        )
        if rna and k not in ("gene", "ncRNA_gene"):
            features[rna].update(xx or [(l, h, d)])
        if not xx or k in ("gene", "pseudogene"):
            continue
        prev = xx[0][1]
        for start, end, _ in xx[1:]:
            if start > prev:
                features["intron"].add((prev, start, d))
            prev = max(prev, end)
        if not cds or d not in "+-":
            continue
        left = min(a for a, b, _ in cds)
        right = max(b for a, b, _ in cds)
        for start, end, _ in xx:
            if start < left:
                features["5utr" if d == "+" else "3utr"].add((start, min(end, left), d))
            if end > right:
                features["3utr" if d == "+" else "5utr"].add((max(start, right), end, d))
    for k, regions in features.items():
        if not regions:
            continue
        vals = measure(regions, length)
        arr = result.setdefault(k, [0, 0, 0])
        for j, n in enumerate(vals):
            arr[j] += n


def parse(lines, lengths=None, excluded=None):
    counts = {}
    seq = None
    rows = []
    end = 0
    skip = False
    known = dict(lengths or {})
    seen = set()
    bound = False
    for line in lines:
        if line.startswith("##sequence-region"):
            _, name, _, h = line.split()[:4]
            known[name] = int(h)
        if line.startswith("#"):
            continue
        items = line.rstrip().split("\t", 8)
        if len(items) != 9:
            continue
        c, _, k, a, b, _, d, _, attr = items
        if c != seq:
            if rows:
                chromosome(rows, known.get(seq, end), counts)
                if seq not in known:
                    bound = True
            if c in seen:
                raise ValueError("noncontiguous sequence " + c)
            seen.add(c)
            skip = c in (excluded or ())
            rows = []
            end = 0
            seq = c
        if skip:
            continue
        l, h = int(a) - 1, int(b)
        if k == "region" and l == 0:
            known.setdefault(c, h)
            if any(
                "genome=" + x in attr for x in ("mitochondrion", "chloroplast", "plastid", "apicoplast")
            ):
                skip = True
            continue
        if (
            k not in DIRECT
            and k not in RNA
            and k
            not in (
                "gene",
                "pseudogene",
                "exon",
                "mRNA",
                "transcript",
                "primary_transcript",
                "ncRNA_gene",
                "ncRNA",
                "misc_RNA",
                "miRNA",
                "antisense_RNA",
                "precursor_RNA",
                "V_gene_segment",
                "C_gene_segment",
            )
        ):
            continue
        if h <= l or l < 0:
            continue
        if h > known.get(c, h):
            continue  # origin-spanning or malformed records
        end = max(end, h)
        rows.append((k, l, h, d, attr))
    if rows:
        chromosome(rows, known.get(seq, end), counts)
        if seq not in known:
            bound = True
    return counts, bound


def report(url):
    lengths = {}
    excluded = set()
    with stream(url) as f:
        for row in f:
            if row.startswith("#"):
                continue
            v = row.rstrip().split("\t")
            if len(v) < 9:
                continue
            ids = [v[4], v[6]]
            if v[1] in ("alt-scaffold", "fix-patch", "novel-patch") or v[7].lower().startswith(
                ("alt", "patch", "non-nuclear")
            ):
                excluded.update(ids)
            elif v[8].isdigit():
                lengths.update({k: int(v[8]) for k in ids})
    return lengths, excluded


def job(args):
    n, url, file = args
    if file.exists():
        return
    try:
        lengths, exclude = report(url.replace("genomic.gff.gz", "assembly_report.txt"))
        with stream(url) as lines:
            counts, bound = parse(lines, lengths, exclude)
        if not counts:
            raise ValueError("empty annotation")
        file.write_text(json.dumps(dict(url=url, counts=counts, bound=bound)))
    except Exception as e:
        print(n, str(e), flush=True)


def sources(species):
    for n, s in sorted(
        species.items(), key=lambda kv: (kv[1].get("owner") != kv[1]["tax"], not kv[1].get("tasks"))
    ):
        for e in s.get("features", {}).get("CDS", []) + s.get("features", {}).get("cds", []):
            if "feature_table.txt.gz" in e["u"] or e["u"].endswith("_genomic.gff.gz"):
                yield n, e["u"].replace("feature_table.txt.gz", "genomic.gff.gz"), s["tax"]
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--atlas", type=Path, default=ROOT / "data/support/cache/annotation-atlas.json")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    jobs = [
        (n, u, args.cache / f"{tax}.json")
        for n, u, tax in sources(json.loads(args.atlas.read_text())["species"])
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(job, jobs))
