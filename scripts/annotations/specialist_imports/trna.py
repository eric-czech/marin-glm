"""Species coverage from tRNADB-CE complete genomic chromosome sets.

The provider's final verdict and individual assessments are separate columns.
Unversioned older chromosomes with multiple revisions are ambiguous.
"""

import collections
import gzip
import hashlib
import json
import re
import subprocess
import time
import zipfile

from annotations.ncbi_taxa import Taxonomy, named_species
from annotations.specialist_imports import CACHE, digest, fetch

D = CACHE / "methods"
SITE = "https://trna.ie.niigata-u.ac.jp"
HOME = SITE + "/cgi-bin/trnadb/index.cgi"
PAPER = SITE + "/trnadb/method.html"
PROVIDER = "tRNADB-CE"
URL = (
    SITE + "/cgi-bin/trnadb/whole_download_alldata_file.cgi?FTYPE=TAB&DTYPE={}&VTYPE=0"
)
KIND = {
    "CMP_BAC": "Bacteria",
    "CMP_ARC": "Archaea",
    "Plant": "Plants",
    "Fungi": "Fungi",
}
FILES = {k: D / ("ce-arc" if k == "CMP_ARC" else f"ce-{k}.zip") for k in KIND}


def rows(file):
    with zipfile.ZipFile(file) as z, z.open(z.namelist()[0]) as f:
        header = next(f).decode("cp932").strip().split("\t")
        assert header[37] == "Final decision" and len(header) == 40
        for line in f:
            v = line.rstrip(b"\n\r").decode("cp932", "replace").split("\t")
            assert len(v) == 40
            yield v


def load_refs():
    refs = {}
    for name, opener in (("ce-refs.jsonl.gz", gzip.open), ("ce-refs.jsonl", open)):
        file = D / name
        if file.exists():
            with opener(file) as f:
                refs.update((acc, tuple(v)) for acc, *v in map(json.loads, f))
    return refs


def fill_refs(accessions):
    prior = load_refs()
    needed = sorted(set(accessions) - set(prior))

    def query(chunk):
        for i in range(3):
            time.sleep(0.75 + i)
            p = subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--max-time",
                    "70",
                    "--data",
                    "db=nuccore&retmode=json&tool=marin-glm&id=" + ",".join(chunk),
                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                ],
                capture_output=True,
            )
            if not p.returncode:
                try:
                    data = json.loads(p.stdout)
                except ValueError:
                    continue
                if "result" in data:
                    hits = {}
                    for uid in data["result"]["uids"]:
                        v = data["result"][uid]
                        if "accessionversion" not in v:
                            continue
                        full = v["accessionversion"]
                        parent = full.partition(".")[0]
                        acc = full if full in chunk else parent
                        if acc not in chunk:
                            continue
                        # Include chromosome identity and assigned BioSample. Exclude non-primary molecules.
                        title = v.get("title", "").lower()
                        genome = v.get("genome")
                        ok = (
                            v.get("biomol") == "genomic"
                            and genome in (None, "chromosome", "genomic")
                            and not any(
                                k in title
                                for k in (
                                    "mitochondr",
                                    "chloroplast",
                                    "plastid",
                                    "plasmid",
                                    "organelle",
                                    "extrachromosomal",
                                )
                            )
                        )
                        hits[acc] = (
                            full,
                            v.get("taxid"),
                            v["slen"],
                            v.get("biosample"),
                            ok,
                        )
                    return hits
        if len(chunk) > 1:
            m = len(chunk) // 2
            return query(chunk[:m]) | query(chunk[m:])
        raise RuntimeError(f"Could not fetch NCBI nucleotide metadata for {chunk}")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    print("Looking up", len(needed), "references", flush=True)
    chunks = [needed[j : j + 300] for j in range(0, len(needed), 300)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for j, result in enumerate(
            as_completed([pool.submit(query, g) for g in chunks])
        ):
            hits = result.result()
            with (D / "ce-refs.jsonl").open("a") as f:
                for acc, info in hits.items():
                    f.write(json.dumps([acc, *info]) + "\n")
            if not j % 50:
                print(j, len(chunks), len(hits), flush=True)
    return load_refs()


def indexes():
    acc = set()
    for k, path in FILES.items():
        fetch(URL.format(k), path)
        acc.update(v[1] for v in rows(path))
    return acc


WGS = D / "ce-WGS.zip"
VALID = {"○", "◯", "〇", "◎"}
MASTER = re.compile(r"([A-Z]+)0+[.](\d+)")
CONTIG = re.compile(r"([A-Z]+\d\d)\d{6,}$")
HISTORY = "https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/assembly_summary_genbank_historical.txt"
CURRENT = CACHE.parent / "ncbi/genbank.gz"
HIST = D / "ce-historical.gz"


def taxonomies():
    return Taxonomy(CACHE.parent / "ncbi/taxa.sqlite")


def wgs_map(tax, roots):
    """WGS prefixes contain a two-digit assembly version."""
    p = {}
    if not HIST.exists():
        text = fetch(HISTORY, D / "ce-history.txt")
        HIST.write_bytes(gzip.compress(text.read_bytes()))
        text.unlink()
    for file in (CURRENT, HIST):
        for line in gzip.open(file, "rt"):
            r = line.split("\t")
            if r[0].startswith("#"):
                continue
            m = MASTER.fullmatch(r[3])
            if not m:
                continue
            key = m[1] + m[2].zfill(2)
            if key not in roots or key in p:
                continue
            species = tax.species(int(r[5]))
            p[key] = (r[0], species, r[10])
    unlisted = {acc: k for k, acc in roots.items() if k not in p}
    meta = fill_refs(unlisted)
    for acc, k in unlisted.items():
        if acc in meta:
            t = tax.species(meta[acc][1])
            if t:
                p[k] = (k + " (WGS)", t, "WGS")
    return p


def assembly_reports(wanted):
    """Many newer WGS sequences have no Nucleotide summary. Resolve the
    underlying GenBank identifiers directly in the primary assembly report.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    subset = {c for c in wanted if CONTIG.fullmatch(c)}
    if not subset:
        return
    which = collections.defaultdict(set)
    for acc in subset:
        which[CONTIG.fullmatch(acc)[1]].add(acc)
    lookup = {}
    for path in (CURRENT, HIST):
        for line in gzip.open(path, "rt"):
            if line[0] == "#":
                continue
            r = line.split("\t")
            if r[10] == "suppressed":
                continue
            m = MASTER.fullmatch(r[3])
            if not m:
                continue
            key = m[1] + m[2].zfill(2)
            if key in which and key not in lookup:
                lookup[key] = (r[0], r[19].rstrip("/"), r[2], int(r[5]))

    def collect(key):
        asm, ref, sample, tid = lookup[key]
        uri = ref + "/" + ref.rsplit("/", 1)[-1] + "_assembly_report.txt"
        if not ref.startswith("https://ftp.ncbi.nlm.nih.gov/"):
            return {}
        time.sleep(0.4)
        q = subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "--max-time", "55", uri],
            capture_output=True,
        )
        if q.returncode:
            print("No report", asm, flush=True)
            return {}
        text = q.stdout.decode("utf8", "replace")
        tax = re.search(r"^# Taxid:\s+([0-9]+)", text, re.M)
        if not tax or asm not in text.split("\n# Sequence-Name", 1)[0]:
            raise ValueError(uri)
        tid = int(tax[1])
        chosen = {}
        for line in text.splitlines():
            if not line or line.startswith("#"):
                continue
            f = line.split("\t")
            ident = f[4].split(".")[0]
            if ident not in which[key]:
                continue
            ok = (
                f[7] == "Primary Assembly"
                and f[3].lower() in ("na", "chromosome")
                and "plasmid" not in f[0].lower()
            )
            chosen[ident] = (f[4], tid, int(f[8]), sample, ok)
        return chosen

    print("Reading", len(lookup), "GenBank sequence reports", flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i, ready in enumerate(
            as_completed([pool.submit(collect, k) for k in sorted(lookup)])
        ):
            with (D / "ce-refs.jsonl").open("a") as out:
                for acc, info in ready.result().items():
                    out.write(json.dumps([acc, *info]) + "\n")
            if not i % 250:
                print("Assembly report", i, flush=True)


def visit(positions, unanimous, key, v):
    category = prediction(v)
    if category == NO:
        return
    # Repeated coordinates are common. Use distinct positions as the upper
    # bound before requesting contig metadata. Keep memory proportional to
    # the compressed fields of interest.
    locus = "\t".join((v[1], v[4], v[5])).encode()
    positions[key].extend(locus + b"\n")
    if category == STRONG:
        unanimous[key].add(locus)


def bounds(positions, unanimous):
    return {
        k: (len(unanimous.get(k, ())), len(set(bytes(buf).splitlines())))
        for k, buf in positions.items()
    }


def count_projects():
    """Create sparse candidate counts to avoid storing annotations locally."""
    fetch(URL.format("WGS"), WGS)
    positions = collections.defaultdict(bytearray)
    unanimous = collections.defaultdict(set)
    roots = {}
    for v in rows(WGS):
        m = CONTIG.match(v[1])
        if not m:
            raise ValueError(v[1])
        key = m[1]
        roots.setdefault(key, v[1])
        visit(positions, unanimous, key, v)
    projects = bounds(positions, unanimous)
    del positions
    tax = taxonomies()
    links = wgs_map(tax, roots)
    eligible = []
    reasons = collections.Counter()
    for key in roots:
        asm, t, status = links.get(key, (None, None, None))
        if not asm:
            reasons["unmapped project"] += 1
        elif status == "suppressed":
            reasons["suppressed"] += 1
        elif not t or not named_species(tax.name(t)):
            reasons["unnamed"] += 1
        elif not projects.get(key):
            reasons["no positives"] += 1
        else:
            eligible.append([key, t, *projects[key], asm])
    with gzip.open(D / "ce-projects.gz", "wt") as f:
        json.dump(eligible, f)
    print(
        len(roots),
        "WGS versions;",
        len(eligible),
        "eligible:",
        dict(reasons),
        flush=True,
    )


STRONG = "ce.expert"
POSITIVE = "ce.reliable"
INTRON = "ce.intron"
NO = "ce.rejected"
BAD = "ce.structure"
REF = "ce.reference"
CASES = {
    STRONG: (
        1,
        ["trna"],
        "tRNADB-CE used its own tRNA specialists to resolve disagreements among its prediction programs. Its export records their decisions in three columns for Akira Muto, Hachiro Inokuchi or Yo Kikuchi, and Yuko Yamada. Here all three columns and the database’s final decision say “reliable.” We assign T1 because the provider documents expert agreement about this particular tRNA gene.",
    ),
    POSITIVE: (
        2,
        ["trna"],
        "tRNADB-CE could accept a tRNA gene automatically when three programs agreed on its location and anticodon. The database’s own specialists reviewed disagreements. Its reviewer columns are named for Akira Muto, Hachiro Inokuchi or Yo Kikuchi, and Yuko Yamada. Here the final decision is “reliable,” so we use T2. The record lacks the unanimous review we require for T1. Blank fields are normal for automatic approvals.",
    ),
    INTRON: (
        2,
        ["intron"],
        "Internal tRNA intron explicitly placed by tRNADB-CE in a reliable locus. The final tRNA verdict is not an independent assessment of each splice boundary.",
    ),
    NO: (4, ["trna"], "tRNADB-CE publishes candidate tRNA genes alongside accepted ones. Here its final decision is negative, ambiguous or blank. We keep the reason at T4 because the database did not accept the candidate. A blank individual reviewer field is different. An accepted gene can have blank reviewer fields and still qualify for T2."),
    BAD: (
        4,
        ["trna"],
        "Invalid position, overlapping or non-interior introns, coordinates incompatible with reported intron lengths, or fewer than 30 exonic bases.",
    ),
    REF: (
        4,
        ["trna"],
        "The sequence version, primary genomic placement, species identity or reference bounds could not be established for this locus.",
    ),
}

NOTES = """How does tRNADB-CE decide? Three computer programs looked for tRNA genes. If they agreed on the location and anticodon, the database could accept the prediction automatically. The anticodon is the three-base sequence a tRNA uses to recognize a codon. When the programs disagreed, the project asked its own specialists in tRNA biology to assess the candidate independently and discuss a final decision.

Who reviewed the candidates? The original methods paper names Akira Muto, Hachiro Inokuchi and Yuko Yamada. The release 14.0 table labels the three decision columns Muto, Inokuchi/Kikuchi and Yamada. The middle column can refer to Hachiro Inokuchi or Yo Kikuchi. It does not identify which person supplied a particular verdict. These fields are part of the provider’s review process.

Why distinguish T1 from T2? We first check the provider’s “Final decision.” If the gene was accepted and all three reviewer columns also say “reliable,” the file documents agreement by specialists on that gene (T1). Other accepted genes receive T2, including automatic approvals. Blank individual fields are expected in those cases. The panel often saw harder cases, so we have no basis for claiming its approvals are more accurate. A missing or negative final decision cannot supply a positive label (T4).

We use bacterial, archaeal and fungal records. We choose the reference with the most distinct T1 tRNAs, then the most T1–2 tRNAs. We omit organelles, plasmids, suppressed projects and ambiguous sequence versions, including both plant sets."""


def registries():
    data = [dict(id=PROVIDER, name=PROVIDER, notes=NOTES, reference=HOME)]
    (CACHE / "trna-providers.json").write_text(json.dumps(data))
    decisions = [
        dict(
            id=i,
            version=1,
            tier_id=level,
            status="assessed",
            scope={PROVIDER: scope},
            citation=PAPER,
            reason=reason,
        )
        for i, (level, scope, reason) in CASES.items()
    ]
    (CACHE / "trna-decisions.json").write_text(json.dumps(decisions))


def molecules(tax, acc, meta):
    """When the sequences exhaust one unique GenBank assembly, use its accession.
    Otherwise assign the versioned sequence as the reference to avoid guessing.
    """
    by_sample = collections.defaultdict(list)
    active = {}
    reasons = collections.Counter()
    for k in sorted(acc):
        if k not in meta:
            reasons["unknown"] += 1
            continue
        full, tid, n, sample, primary = meta[k]
        if not primary:
            reasons["nonprimary"] += 1
            continue
        if full != k and not full.endswith(".1"):
            reasons["ambiguous version"] += 1
            continue
        t = tax.species(tid)
        if not t or not named_species(tax.name(t)):
            reasons["unnamed"] += 1
            continue
        active[k] = (full, t)
        if sample:
            by_sample[sample, t].append(k)
    samples = {q[0] for q in by_sample}
    match = collections.defaultdict(list)
    for line in gzip.open(CURRENT, "rt"):
        r = line.split("\t")
        if (
            len(r) < 27
            or r[2] not in samples
            or r[11] not in ("Complete Genome", "Chromosome")
        ):
            continue
        key = (r[2], tax.species(int(r[5])))
        g = by_sample.get(key, [])
        if g and int(r[25]) == sum(meta[k][2] for k in g):
            match[key].append(r[0])
    for key, refs in match.items():
        if len(refs) == 1:
            for k in by_sample[key]:
                active[k] = refs[0], key[1]
    print(
        len(acc),
        "complete-set references;",
        len(active),
        "eligible:",
        dict(reasons),
        flush=True,
    )
    return active


def prediction(v):
    if v[37].strip() not in VALID:
        return NO
    if all(x.strip() in VALID for x in v[31:34]):
        return STRONG
    return POSITIVE


def segment(v):
    a, b = map(int, v[4:6])
    strand = "-" if a > b else "+"
    x = min(a, b) - 1
    y = max(a, b)
    if x < 0 or x >= y:
        raise ValueError
    gaps = []
    for i, j, k in [(8, 9, 27), (28, 29, 30)]:
        if not v[k] and v[i] in ("", "0") and v[j] in ("", "0"):
            continue
        lo, hi = sorted(map(int, (v[i], v[j])))
        lo -= 1
        if not x < lo < hi < y or (v[k] and len(v[k]) != hi - lo):
            raise ValueError
        gaps.append((lo, hi))
    prev = x
    ends = []
    for left, right in sorted(gaps):
        if left <= prev:
            raise ValueError
        ends.append((prev, left))
        prev = right
    ends.append((prev, y))
    if sum(hi - lo for lo, hi in ends) < 30:
        raise ValueError
    return strand, ends, gaps


def compact(v):
    key = prediction(v)
    try:
        strand, exons, gaps = segment(v)
    except ValueError:
        if key != NO:
            key = BAD
        try:
            a, b = map(int, v[4:6])
            strand = "-" if b < a else "+"
            exons = [(min(a, b) - 1, max(a, b))]
        except ValueError:
            strand, exons = "+", [(0, 0)]
        gaps = []
    return v[0].lstrip(">"), v[1], strand, key, exons, gaps


def complete_candidates():
    acc = indexes()
    tax = taxonomies()
    meta = fill_refs(acc)
    complete = molecules(tax, acc, meta)
    positions = collections.defaultdict(bytearray)
    unanimous = collections.defaultdict(set)
    groups = {}
    for k, file in FILES.items():
        for v in rows(file):
            m = complete.get(v[1])
            if not m:
                continue
            asm, t = m
            groups[v[1]] = (k, asm, t)
            visit(positions, unanimous, (k, asm, t), v)
    studies = [(*key, *score) for key, score in bounds(positions, unanimous).items()]
    with gzip.open(D / "ce-complete.gz", "wt") as out:
        json.dump([studies, groups], out)


def candidates():
    by_sp = collections.defaultdict(list)
    studies, refs = json.load(gzip.open(D / "ce-complete.gz"))
    for k, asm, t, manual, all_pos in studies:
        by_sp[t].append(((manual, all_pos, True, asm), k, asm, asm))
    for key, t, manual, all_pos, asm in json.load(gzip.open(D / "ce-projects.gz")):
        by_sp[t].append(((manual, all_pos, False, key), "WGS", key, asm))
    return {t: sorted(choices) for t, choices in by_sp.items()}, refs


def wanted_rows(k, wanted, refs):
    path = WGS if k == "WGS" else FILES[k]
    select = collections.defaultdict(list)
    with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as data:
        next(data)
        for line in data:
            acc = line.split(b"\t", 2)[1].decode()
            if k == "WGS":
                key = CONTIG.fullmatch(acc)[1]
            elif acc in refs:
                key = refs[acc][1]
            else:
                continue
            if key not in wanted:
                continue
            v = line.rstrip(b"\n\r").decode("cp932", "replace").split("\t")
            select[key].append(compact(v))
    assert set(wanted) == set(select)
    return select


def measure(t, asm, grp, refs, tax):
    import pyarrow as pa
    from annotations.tier_counts import summarize

    tuples = []
    t1, both = set(), set()
    seqs = set()
    for tag, acc, strand, why, exons, gaps in grp:
        full, tid, length, _, ok = refs.get(acc, (acc, None, 0, None, False))
        ok = ok and (full == acc or full.endswith(".1")) and tax.species(tid) == t
        if not ok or exons[-1][1] > length:
            if why != NO:
                why = REF
            exons = [(-1, 0)]
        intervals = [("trna", a, b, why) for a, b in exons]
        if why in (STRONG, POSITIVE):
            seqs.add(full)
            item = (full, strand, exons[0][0], exons[-1][1])
            both.add(item)
            if why == STRONG:
                t1.add(item)
            intervals.extend(("intron", a, b, INTRON) for a, b in gaps)
        features, left, right, decisions = map(list, zip(*intervals))
        tuples.append((tag, full, length, 0, strand, features, left, right, decisions))
    if not both:
        return None
    table = pa.Table.from_arrays(
        list(zip(*tuples)),
        names=[
            "record_id",
            "sequence",
            "length",
            "lower_bound",
            "strand",
            "feature",
            "start",
            "end",
            "decision",
        ],
    )
    counts = summarize(table, {k: v[0] for k, v in CASES.items()})
    return (len(t1), len(both)), counts, sorted(seqs)


def wrapper(k, key, t, asm, value, checksum, tax):
    score, counts, seqs = value
    version = "14.0 · " + asm
    base = "Reliable tRNA calls, excluding the interior of annotated introns. Native judgments apply to the gene. "
    base += f"{score[0]} distinct genes have unanimous expert support out of {score[1]} eligible genes. "
    if k == "WGS":
        base += f"Draft WGS project {key}. Exact version within the sequence identifier and NCBI sequence lengths specify the coordinate system."
    elif asm.startswith("GCA_"):
        base += (
            "Unique assembly matched by BioSample, species and total length. Sequences "
            + ", ".join(seqs)
            + "."
        )
    else:
        base += "Coverage restricted to this versioned genomic sequence."
    release = dict(
        id=hashlib.sha256(f"{PROVIDER}/14.0/{k}/{t}/{key}".encode()).hexdigest()[:20],
        provider_id=PROVIDER,
        ncbi_taxid=t,
        assembly_id=asm,
        version=version,
        name=PROVIDER + " · " + version,
        producer=PROVIDER,
        url=URL.format(k),
        sha256=checksum,
        origin_id=None,
        provenance=dict(
            basis="placements",
            method=base,
            project_url=PAPER,
            paper="https://doi.org/10.3389/fgene.2014.00114",
            reference_sizes=(
                "https://www.ncbi.nlm.nih.gov/datasets/genome/" + asm
                if asm.startswith("GCA_")
                else "https://www.ncbi.nlm.nih.gov/nuccore/" + seqs[0]
            ),
        ),
    )
    return dict(
        release=release, counts=counts, scientific_name=tax.name(t), assembly_name=asm
    )


def finalize():
    """The raw vote counts are upper bounds. Resolve the highest-ranked choices
    and try additional assemblies if validation or duplicates change the winner.
    """
    tax = taxonomies()
    hypotheses, keys = candidates()
    checksums = {k: digest(path) for k, path in {**FILES, "WGS": WGS}.items()}
    best = {}
    scores = {}
    accs = load_refs()
    step = 0
    while True:
        requested = collections.defaultdict(dict)
        for t, candidates_ in hypotheses.items():
            for _ in range(min(2**step, 32)):
                if candidates_ and candidates_[-1][0] > scores.get(t, ()):
                    upper, k, key, asm = candidates_.pop()
                    requested[k][key] = (t, asm, upper)
        if not requested:
            break
        step += 1
        print(
            "Iteration",
            step,
            {k: len(set(y)) for k, y in requested.items()},
            flush=True,
        )
        for k, req in requested.items():
            groups = wanted_rows(k, req, keys)
            missing = {r[1] for c in groups.values() for r in c if r[1] not in accs}
            if missing:
                # Newer six-letter drafts are often absent from Entrez.
                newer = {c for c in missing if k == "WGS" and len(c) > 14}
                assembly_reports(newer)
                accs = fill_refs(missing)
                unknown = missing - newer - accs.keys()
                if unknown:
                    assembly_reports(unknown)
                    accs = load_refs()
                print("Unmapped sequence IDs:", len(missing - accs.keys()), flush=True)
            for key, (t, asm, upper) in req.items():
                value = measure(t, asm, groups[key], accs, tax)
                if not value:
                    continue
                verified = value[0] + upper[2:]
                assert verified <= upper
                if verified <= scores.get(t, ()):
                    continue
                scores[t] = verified
                best[t] = wrapper(k, key, t, asm, value, checksums[k], tax)
    registries()
    with gzip.open(CACHE / "trna.partial.gz", "wt") as out:
        for t in sorted(best):
            print(json.dumps(best[t]), file=out)
    (CACHE / "trna.partial.gz").replace(CACHE / "trna.jsonl.gz")
    print(
        len(best),
        "of",
        len(hypotheses),
        "named species with a reliable provider call have usable placements.",
    )
    print(
        sum(s[0] > 0 for s in scores.values()),
        "have T1 tRNA,",
        sum("intron" in v["counts"] for v in best.values()),
        "have T2 introns.",
    )


if __name__ == "__main__":
    for k, path in {**FILES, "WGS": WGS}.items():
        fetch(URL.format(k), path)
    if not (D / "ce-complete.gz").exists():
        complete_candidates()
    if not (D / "ce-projects.gz").exists():
        count_projects()
    finalize()
