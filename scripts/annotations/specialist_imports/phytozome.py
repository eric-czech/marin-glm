"""Measure release-specific coverage from the public NERSC Phytozome bundle.

Keep cultivar and haplotype coordinates separate. Never infer a coding
interval from a gene count, orthology or a functional annotation alone.
"""

import concurrent.futures
import gzip
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

from annotations.specialist_imports import CACHE, digest, fetch

BASE = "https://portal.nersc.gov/cfs/plant/phytozome_bundle/"


def links(path):
    return [
        name
        for name in re.findall(r'href="([^"]+)"', path.read_text())
        if not name.startswith("/")
    ]


def releases(folder):
    base = BASE + folder + "/"
    files = links(fetch(base, CACHE / "index-files" / folder))
    genes = [n for n in files if n.endswith(".gene.gff3.gz")]
    if not genes:
        genes = [n for n in files if n.endswith(".gene_exons.gff3.gz")]
    out = []
    for file in genes:
        tag = re.sub(r"[.]gene(?:_exons)?[.]gff3[.]gz$", "", file)
        info = sorted(
            n
            for n in files
            if n.startswith(tag + ".") and n.endswith(".annotation_info.txt.gz")
        )
        if not info:
            project_id = re.search(r"_(\d{3,4})_", tag)
            if project_id:
                info = [
                    n
                    for n in files
                    if project_id[0] in n and n.endswith(".annotation_info.txt.gz")
                ]
        read = tag + ".readme.txt"
        if read in files:
            body = fetch(base + read, CACHE / "meta" / read).read_text(errors="replace")
            meta = dict(re.findall(r"^([\w-]+)\s*=\s*(.+)$", body, flags=re.M))
        else:
            meta = {}
        if not meta.get("Organism") and info:
            alternate = re.sub(
                r"\.P[0-9]+\.annotation_info.txt.gz$", ".readme.txt", info[-1]
            )
            if alternate in files:
                body = fetch(base + alternate, CACHE / "meta" / alternate).read_text(
                    errors="replace"
                )
                meta = dict(re.findall(r"^([\w-]+)\s*=\s*(.+)$", body, flags=re.M))
        # The Ghent v1.0 source export has exons and polypeptides but no CDS.
        # Phytozome's normalized counterpart explicitly separates the CDS.
        if tag == "Atuberculatus_1049_v1.0":
            file = tag + ".gene_exons.gff3.gz"
            assert file in files
        out.append(
            dict(
                folder=folder,
                tag=tag,
                url=base + file,
                info=base + info[-1] if info else "",
                taxid=meta.get("NCBI-Taxonomy-ID"),
                name=meta.get("Organism"),
                asm=meta.get("Assembly-version"),
                ann=meta.get("Annotation-version"),
            )
        )
    return out


def census():
    folders = [
        name.rstrip("/")
        for name in links(fetch(BASE, CACHE / "index"))
        if name.endswith("/")
    ]
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(releases, folders))
    data = [item for row in rows for item in row]
    (CACHE / "manifest.json").write_text(json.dumps(data))
    print(
        f"{len(folders)} folders, {len(data)} releases, {len(set(row['taxid'] for row in data))} readme TaxIDs"
    )
    print("Other folders", [f for f, row in zip(folders, rows) if not row])


# These bundle directories omit TaxID in their readme. Names checked against
# the GFF species header and NCBI taxonomy, including original aliases.
NAMES = {
    "Abelmoschus esculentus": 455045,
    "Abelmoschus ficulneus": 183219,
    "Abelmoschus moschatus": 1170222,
    "Avena barbata": 146530,
    "Abelmoschus tuberculatus": 1610815,
    "Asimina triloba": 12953,
    "Agave tequilana": 386106,
    "Arabidopsis thaliana": 3702,
    "Brachypodium distachyon": 15368,
    "Gossypium arboreum": 29729,
    "Rubus argutus": 59490,
    "Rubus ulmifolius": 75099,
    "Trifolium repens": 3899,
}


def extract(gff):
    fields, pairs = {}, {}
    with gzip.open(gff) as fp:
        for row in fp:
            if row.startswith(b"##") and b" " in row:
                key, val = row.decode().strip().split(" ", 1)
                fields[key[2:]] = val
            if b"\tmRNA\t" in row:
                info = row.rstrip(b"\r\n").rsplit(b"\t", 1)[-1].decode()
                a = dict(v.split("=", 1) for v in info.split(";") if "=" in v)
                pair = (a.get("Name"), a.get("pacid"))
                if all(pair):
                    assert pair not in pairs, pair
                    pairs[pair] = a["ID"]
    return fields, pairs


def model_rules(path, pairs, taxid):
    """An exact transcript name + PAC match in the release's own companion."""
    hits, remap = 0, {}
    pattern = {
        3702: ("arabi", r"AT[1-5CM]G[0-9]+"),
        3055: ("clamy", r"Cre[0-9]+[.]g[0-9]+"),
        4530: ("rice", r"LOC_Os[0-9]+g[0-9]+"),
    }
    with gzip.open(path, "rt") as fp:
        columns = fp.readline().strip().lstrip("#").split("\t")
        indices = [
            columns.index(k) for k in ("transcriptName", "pacId", "Pfam", "Panther")
        ]
        tests = [
            (columns.index("Best-hit-" + s + "-name"), re.compile(p, re.I))
            for t, (s, p) in pattern.items()
            if t != taxid and "Best-hit-" + s + "-name" in columns
        ]
        for line in fp:
            row = line.rstrip("\r\n").split("\t")
            name, pid, pfam, panther = [row[i] for i in indices]
            tx = pairs.get((name, pid.removeprefix("PAC:")))
            if not tx:
                continue
            hits += 1
            if re.search(r"PF\d+", pfam) or re.search(r"PTHR\d+", panther):
                remap[(tx, "cds", "plant.inspect")] = "plant.family"
                for f in ("intron", "5utr", "3utr"):
                    remap[(tx, f, "plant.inspect")] = "plant.infer"
            elif any(i < len(row) and p.fullmatch(row[i]) for i, p in tests):
                remap[(tx, "cds", "plant.inspect")] = "plant.hit"
    return remap, hits


DECISIONS = [
    (
        "plant.exon_model",
        3,
        ["cds", "5utr", "3utr", "intron"],
        "The JGI Plant Program’s exon-resolved release identifies its producer, assembly and transcript structures. These intervals are traceable predictions. No experimental or model-specific support is assumed.",
        "https://portal.nersc.gov/cfs/plant/phytozome_bundle/AtrilobavarAtwoodHAP1/",
    ),
    (
        "plant.xm",
        3,
        ["cds", "5utr", "3utr", "intron"],
        "Explicit NCBI-origin build with a versioned RefSeq model transcript. The normalized Phytozome export lacks RefSeq's individual evidence fields.",
        "https://www.ncbi.nlm.nih.gov/bioproject/907401",
    ),
]


def assess(r, folder):
    from annotations.bulk import gff_counts

    raw = fetch(r["url"], folder / "raw.gz")
    fields, pairs = extract(raw)
    name = (
        r["name"]
        or fields.get("species")
        or {
            "Athaliana_167_TAIR10": "Arabidopsis thaliana",
            "Bdistachyon_283_v2.1": "Brachypodium distachyon",
        }[r["tag"]]
    )
    taxid = int(r["taxid"]) if r["taxid"] else NAMES[" ".join(name.split()[:2])]
    origin = fields.get("annot-site", "")
    producer = origin or "Phytozome distribution"
    pr = dict(
        basis="placements",
        species=fields.get("species", name),
        origin=origin,
        method="Phytozome genomic transcript structures. Companion support requires matching both transcript name and PAC ID. No support is borrowed across assemblies.",
    )
    remap = {}
    if r["info"]:
        companion = fetch(r["info"], folder / "info.gz")
        remap, hits = model_rules(companion, pairs, taxid)
        pr["inputs"] = {r["info"]: digest(companion)}
        pr["matches"] = {"info_match": hits, "models": len(pairs)}
    fallback = {"plant.inspect": "open.plant"}
    if origin == "JGI" and r["url"].endswith(".gene_exons.gff3.gz"):
        fallback["plant.inspect"] = "plant.exon_model"
        pr["method"] = (
            "The exon-resolved files identify JGI and release v1.1, but include no model-specific support."
        )
    if origin == "NCBI":
        for model in pairs.values():
            if re.match(r"rna-XM_[0-9]+\.[0-9]+$", model):
                for feature in ("cds", "5utr", "3utr", "intron"):
                    remap[(model, feature, "plant.inspect")] = "plant.xm"
        pr["method"] = "Explicit NCBI annotation build with versioned model IDs."
    if r["tag"] == "Athaliana_167_TAIR10":
        producer = "TAIR"
        pr["project_url"] = (
            "https://phoenixbioinformatics.atlassian.net/wiki/spaces/COM/pages/42216279"
        )
        pr["method"] = (
            "TAIR10 combined manual gene-model reconciliation, RNA-seq, peptides and cross-species comparisons. T1 applies to the accepted coding set."
        )
        fallback = {
            ("cds", "plant.inspect"): "plant.filtered",
            "plant.inspect": "plant.infer",
        }
    counts = gff_counts(
        raw,
        "Phytozome",
        family="plant",
        remap=fallback,
        model_remap=remap,
        extra_rules={k: tier for k, tier, *_ in DECISIONS},
    )
    assert counts and ("cds" in counts or "intron" in counts), r
    assembly = fields.get("assembly-version") or r["asm"] or r["tag"]
    release = dict(
        id=hashlib.sha256(r["url"].encode()).hexdigest()[:20],
        provider_id="Phytozome",
        ncbi_taxid=taxid,
        assembly_id=r["tag"],
        version=r["tag"],
        name="Phytozome · " + r["tag"],
        producer=producer,
        url=r["url"],
        sha256=digest(raw),
        origin_id=None,
        provenance=pr,
    )
    return dict(
        release=release,
        counts=counts,
        scientific_name=name,
        assembly_name=name + " " + assembly,
    )


def work(r):
    dest = CACHE / "counts" / (r["tag"] + ".json")
    if dest.is_file():
        return
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        result = assess(r, Path(tmp))
        staged = Path(tmp) / "result.json"
        staged.write_text(json.dumps(result))
        staged.replace(dest)


def collect(folders=()):
    import project
    from annotations.bulk import executable

    executable()
    db = project.connect()
    known = {
        r[0]
        for r in db.execute("select url from releases where provider_id='Phytozome'")
    }
    db.close()
    rows = json.loads((CACHE / "manifest.json").read_text())
    new = [
        r
        for r in rows
        if r["url"] not in known and (not folders or r["folder"] in folders)
    ]
    (CACHE / "counts").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(work, new))
    (CACHE / "decisions.json").write_text(
        json.dumps(
            [
                dict(
                    id=k,
                    version=1,
                    tier_id=tier,
                    status="assessed",
                    scope={"Phytozome": features},
                    reason=reason,
                    citation=url,
                )
                for k, tier, features, reason, url in DECISIONS
            ]
        )
    )
    assert all((CACHE / "counts" / (r["tag"] + ".json")).exists() for r in new)
    staged = CACHE / "phytozome.partial.gz"
    with gzip.open(staged, "wt") as fp:
        for path in sorted((CACHE / "counts").glob("*.json")):
            sample = json.loads(path.read_text())
            if sample["release"]["ncbi_taxid"] in {566566, 80863, 343990, 3385098}:
                # NCBI assigns species-rank IDs to these named hybrid
                # references; their placements belong to neither parent.
                sample["named_reference"] = True
            print(json.dumps(sample), file=fp)
    staged.replace(CACHE / "phytozome.jsonl.gz")


if __name__ == "__main__":
    if not (CACHE / "manifest.json").exists():
        census()
    collect(sys.argv[1:])
