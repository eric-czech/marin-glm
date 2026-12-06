"""Pair native GFACS/Master models with the same release's EnTAP matches."""

import gzip
import json
from collections import defaultdict

from annotations.specialist_imports import digest, fetch
from annotations.specialist_imports.lineages import CACHE, DIR, REF, TREE, Taxonomy
from annotations.specialist_imports.regulatory import release

SPECIES = {
    "Paab": (3329, "1.0b"),
    "Pila": (3343, "1.5"),
    "Pita": (3352, "2.01"),
    "Psme": (3357, "1.0"),
    "Segi": (99814, "2.0"),
    "Sese": (28980, "2.1"),
}
RULE = "tree.protein"
RULES = [
    dict(
        id=RULE,
        tier_id=2,
        version=1,
        status="assessed",
        scope={TREE: ["cds", "intron"]},
        reason="The matching EnTAP release reports an informative protein hit or seed ortholog for this TreeGenes model. Its coding structure has indirect protein support without a direct test of every splice junction.",
        citation=REF[TREE],
    )
]


def hits(tag, path):
    scores = {}
    reader = gzip.open if path.suffix == ".gz" else open
    with reader(path, "rt") as f:
        if tag == "Psme":
            # Earlier EnTAP export has no header and an extra query column.
            subject, contaminant, info, seed = 2, 17, 18, 19
        else:
            fields = next(f).rstrip().split("\t")
            subject, contaminant, info, seed = [
                fields.index(k)
                for k in (
                    "Subject Sequence",
                    "Contaminant",
                    "Informative",
                    "EggNOG Seed Ortholog",
                )
            ]
        for row in f:
            v = row.rstrip("\r\n").split("\t")
            assert len(v) > seed and v[contaminant] in ("Yes", "No", ""), v[0]
            if v[contaminant] == "Yes":
                scores[v[0]] = "O.foreign"
            elif v[seed] or (v[subject] and v[info] == "Yes"):
                scores[v[0]] = RULE
    return scores


def records(tag, path, scores):
    groups = defaultdict(lambda: defaultdict(list))
    with gzip.open(path, "rt") as f:
        for line in f:
            cols = line.strip().split("\t")
            if len(cols) < 9 or cols[2] not in ("CDS", "intron"):
                continue
            seq, src, feat, a, b, _, strand, phase, g = cols[:9]
            if tag == "Paab":
                g = g.split("Parent=")[-1].split(";")[0].split(".exon")[0]
            groups[g, seq, strand][feat].append((int(a) - 1, int(b), phase))
    for (g, seq, strand), fs in groups.items():
        cds = sorted(set(fs["CDS"]))
        pairs = list(zip(cds, cds[1:]))
        key = scores.get(g, "submit.build")
        if (
            strand not in "+-"
            or any(a < 0 or a >= b for a, b, p in cds)
            or any(a[1] > b[0] for a, b in pairs)
        ):
            key = "O.range"
        n = 0
        for a, b, p in cds if strand == "+" else reversed(cds):
            if p != "." and int(p) != (-n) % 3:
                key = "open.frame"
            n += b - a
        if n % 3:
            key = "open.frame"
        if n < 3:
            key = "O.short"
        for a, b, _ in cds:
            yield seq, a, b, strand, "cds", key
        gaps = {(a[1], b[0]) for a, b in pairs}
        for a, b, _ in fs["intron"]:
            val = (
                "O.mapping"
                if (a, b) not in gaps
                else "O.microgap"
                if b - a <= 5
                else key
            )
            yield seq, a, b, strand, "intron", val


def collect():
    tax = Taxonomy(CACHE.parent / "ncbi" / "taxa.sqlite")
    with gzip.open(CACHE / "conifers.part.gz", "wt") as f:
        for tag, (t, v) in SPECIES.items():
            folder = REF[TREE] + tag + "/v" + v + "/annotation/"
            code = v.replace(".", "_")
            src = (
                folder
                + ("SESE" if tag == "Sese" else tag)
                + "."
                + code
                + (".gff.gz" if tag == "Paab" else ".gtf.gz")
            )
            path = DIR / (tag + ".gz")
            ext = ".tsv.gz" if tag in ("Psme", "Sese") else ".tsv"
            ev_url = folder + tag + "." + code + ".entap_annotations" + ext
            ev = fetch(ev_url, DIR / (tag + ext))
            fetch(src, path)
            scores = hits(tag, ev)
            text = "Master/GFACS coding models with aligned EnTAP evidence joined by exact gene ID. Introns must span a gap between adjacent coding blocks. Exclusions cover inconsistent frames, short gaps and EnTAP contaminants. Unmatched models retain prediction-only status."
            result = release(
                t,
                tag + " " + v,
                tax.name(t),
                TREE,
                TREE,
                src,
                tag + " " + v,
                path,
                records(tag, path, scores),
                {RULE: 2},
                text,
                folder,
            )
            result["release"]["provenance"].update(
                evidence_url=ev_url,
                evidence_sha256=digest(ev),
            )
            print(
                tag, {k: z["n"] for k, z in result["counts"]["cds"].items()}, flush=True
            )
            assert "2" in result["counts"]["cds"]
            print(json.dumps(result), file=f)
    (CACHE / "conifers.part.gz").replace(CACHE / "conifers.jsonl.gz")
    (CACHE / "conifer-decisions.json").write_text(json.dumps(RULES))


if __name__ == "__main__":
    collect()
