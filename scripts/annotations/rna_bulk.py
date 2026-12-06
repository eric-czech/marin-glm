"""Native RNA annotations for the species inventory.

Run from the project root with PYTHONPATH=scripts. The commands are 'plan',
'fetch gt N', 'gt', 'fetch rc N', 'roles', 'rc', and 'rules', where N is the
number of concurrent downloads. All working data stays in the project cache.
RNAcentral supplier names document provenance. They never trigger an upgrade.
"""

import collections
import functools
import gzip
import hashlib
import json
import re
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import project
from annotations.carbon_bulk import WORK

GT = "https://gtrnadb.ucsc.edu/"
RC = "https://ftp.ebi.ac.uk/pub/databases/RNAcentral/releases/28.0/genome_coordinates/gff3/"
RF = "https://ftp.ebi.ac.uk/pub/databases/Rfam/15.1/"


def get(url, path):
    if path.is_file():
        return path
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_name(path.name + ".tmp")
    args = [
        "curl",
        "-fsSL",
        "--connect-timeout",
        "20",
        "--speed-time",
        "90",
        "--speed-limit",
        "1024",
        "--retry",
        "4",
        "--retry-connrefused",
        url,
        "-o",
        str(temp),
    ]
    subprocess.run(args, check=True)
    temp.replace(path)
    return path


def sha(path):
    with path.open("rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def plan():
    gt = [
        dict(path=u, name=n)
        for u, n in re.findall(
            r'href="(genomes/[^"]+)">([^<]+)</a>',
            get(GT + "browse.html", WORK / "gt.html").read_text(),
        )
    ]
    rc = [
        dict(path=u, name=u.split(".")[0].replace("_", " "))
        for u in re.findall(r'href="([^"]+gff3.gz)"', get(RC, WORK / "rna-index.html").read_text())
    ]
    words = {}
    for row in rc + gt:
        n = row["name"].lower().split()
        row["key"] = " ".join(n[:3] if n[0] == "candidatus" else n[:2]).replace("[", "").replace("]", "")
        words[row["key"]] = set()
    with tarfile.open(WORK.parent / "ncbi/taxdump.gz") as tar:
        for line in tar.extractfile("names.dmp"):
            t, n, *etc = line.decode().split("\t|\t")
            key = n.lower().replace("[", "").replace("]", "")
            if key in words:
                words[key].add(int(t))
        allowed = {t for ids in words.values() for t in ids}
        for line in tar.extractfile("nodes.dmp"):
            t, _, rank, *etc = line.decode().split("\t|\t")
            if int(t) in allowed and rank != "species":
                allowed.remove(int(t))
    db = project.connect()
    for prefix, rows, provider in [("gt", gt, "GtRNAdb"), ("rc", rc, "RNAcentral")]:
        known = {
            r[0]
            for r in db.execute(
                "select distinct ncbi_taxid from releases where provider_id=?",
                [provider],
            )
        }
        groups = collections.defaultdict(list)
        for r in rows:
            ids = words[r["key"]] & allowed
            t = next(iter(ids)) if len(ids) == 1 else None
            r["taxid"] = t
            if prefix == "gt" and t and t in known:
                continue
            groups[t or r["key"]].append(r)
        chosen = [min(items, key=lambda r: (len(r["name"]), r["path"])) for items in groups.values()]
        if prefix == "rc":
            chosen = rows
        (WORK / (prefix + "-plan.json")).write_text(json.dumps(chosen))
        print(prefix, len(chosen), "named", sum(bool(v["taxid"]) for v in chosen))


def plans(prefix):
    return json.loads((WORK / (prefix + "-plan.json")).read_text())


def fetch_rc(row):
    p = WORK / "rc" / row["path"]
    if not (WORK / "rc-final" / row["path"]).exists():
        get(RC + row["path"], p)


def gt_path(row):
    return WORK / "gt" / row["path"].strip("/").replace("/", "_")


def fetch_gt(row):
    directory = gt_path(row)
    if (directory / "complete").exists():
        return
    url = GT + row["path"]
    path = get(url, directory / "index")
    html = path.read_text(errors="replace")
    stem = re.search('href="([^"]+)-tRNAs.tar.gz"', html)
    if not stem:
        raise ValueError(row["name"] + " reference file missing")
    get(url + stem[1] + "-tRNAs.bed", directory / "bed")
    sources = {
        "": "",
        "_pseudo": "pseudo-gene-list",
        "_iso_mismatch": "isotype-mismatch-gene-list",
        "_secondary_filtered": "secondary-filtered-gene-list",
        "_unexpected_ac": "unexpected-ac-gene-list",
        "_tertiary_filtered": "tertiary-filtered-gene-list",
    }
    for suffix, marker in sources.items():
        if marker and marker not in html:
            continue
        name = stem[1] + suffix + ".json"
        get(url + name, directory / name)
    (directory / "complete").touch()


def fetch(prefix, workers):
    with ThreadPoolExecutor(workers) as pool:
        fn = {"gt": fetch_gt, "rc": fetch_rc}[prefix]
        futures = {pool.submit(fn, j): j for j in plans(prefix)}
        for i, r in enumerate(as_completed(futures)):
            try:
                r.result()
            except Exception as exc:
                print(futures[r], repr(exc), flush=True)
            if (i + 1) % 100 == 0:
                print(i + 1, len(futures), flush=True)


def release(tax, provider, assembly, url, version, checksum, more):
    id = hashlib.sha256(f"{provider}|{tax}|{assembly}|{version}".encode()).hexdigest()[:20]
    return dict(
        id=id,
        provider_id=provider,
        ncbi_taxid=int(tax),
        assembly_id=assembly,
        name=f"{provider} {version} · {assembly}",
        producer=provider,
        url=url,
        version=version,
        sha256=checksum,
        origin_id=id,
        provenance={"basis": "placements", **more},
    )


def count(rows, rules):
    import pyarrow as pa
    from annotations.tier_counts import summarize

    # Each input model is one row. Blocks on opposite strands are distinct.
    keys = [
        "record_id",
        "sequence",
        "strand",
        "length",
        "lower_bound",
        "start",
        "end",
        "feature",
        "decision",
    ]
    columns = zip(*rows, strict=True)
    table = pa.table({k: list(v) for k, v in zip(keys, columns, strict=True)})
    return summarize(table, rules)


def model(id, seq, strand, segments, length=None):
    start, end, feat, decision = map(list, zip(*segments, strict=True))
    return (
        id,
        seq,
        strand,
        length or max(end),
        not bool(length),
        start,
        end,
        feat,
        decision,
    )


def mappings(needed):
    out = {}
    for archive in ("genbank.gz", "refseq.gz"):
        with gzip.open(WORK.parent / "ncbi" / archive, "rt") as f:
            for line in f:
                acc = line.split("\t", 1)[0]
                if acc in needed:
                    r = line.rstrip().split("\t")
                    out[acc] = (int(r[6]), r[7], r[15])
    return out


def gt_meta(row):
    directory = gt_path(row)
    page = (directory / "index").read_text(errors="replace")
    stem = re.search('href="([^"]+)-tRNAs.tar.gz"', page)[1]
    key = re.search(r"\b(GC[FA]_\d+\.\d+)", page)
    return (key[1] if key else stem), stem, "high confidence" in page.lower()


def organelle(seq):
    # chrC is a nuclear chromosome in several yeasts.
    name = seq.lower()
    return name in ("chrm", "chrmt", "chrpt", "mt", "pt", "pltd") or name.startswith(
        ("mito", "chloro", "plastid", "apicoplast")
    )


def gt_rows(row, stem):
    folder = gt_path(row)
    hits = collections.defaultdict(list)
    for p in sorted(folder.glob("*.json")):
        subset = p.name.removeprefix(stem).removesuffix(".json")
        for v in json.loads(p.read_bytes())["data"]:
            m = re.fullmatch(r"(.+):(\d+)-(\d+) \(([+-])\)", v["locus"])
            if not m:
                continue
            a, b = sorted(map(int, (m[2], m[3])))
            hits[v["GtRNAdbID"], m[1], a - 1, b, m[4]].append((subset, v))
    for line in (folder / "bed").read_text().splitlines():
        r = line.split("\t")
        if len(r) < 12:
            if line.startswith(("track ", "#")):
                continue
            raise ValueError("Invalid BED row")
        seq, start, end, id, _, st = r[:6]
        a, b = int(start), int(end)
        data = hits[id, seq, a, b, st]
        q = "open.trna"
        if len(data) == 1:
            group, v = data[0]
            if (
                group == "_pseudo"
                or v.get("isotype") == "Pseudo"
                or "pseudo" in v.get("features", "").lower()
            ):
                q = "gt.pseudo"
            elif group in ("_tertiary_filtered", "_secondary_filtered"):
                q = "gt.filtered"
            elif not group and v["model_agreement"] == "consistent" and "NNN" not in id:
                q = "gt.high" if "/eukaryota/" in row["path"] else "gt.cell"
        sizes = list(map(int, r[10].rstrip(",").split(",")))
        offsets = list(map(int, r[11].rstrip(",").split(",")))
        blocks = sorted((a + x, a + x + n) for x, n in zip(offsets, sizes, strict=True))
        if (
            len(blocks) != int(r[9])
            or not blocks
            or blocks[0][0] != a
            or blocks[-1][1] != b
            or st not in "+-"
            or min(sizes) < 1
            or a < 0
            or any(x[1] > y[0] for x, y in zip(blocks, blocks[1:]))
        ):
            yield model(id, seq, st, [(a, b, "trna", "gt.bad")])
            continue
        if organelle(seq):
            q = "O.nonprimary"
        parts = [(l, h, "trna", q) for l, h in blocks]
        parts.extend(
            (h, l, "intron", "O.microgap" if l - h <= 5 else q)
            for (_, h), (l, _) in zip(blocks, blocks[1:])
            if h < l
        )
        yield model(id, seq, st, parts)


def collect_gt():
    from annotations.bulk import rules

    tiers = rules() | {"gt.bad": 4}
    rows = plans("gt")
    for row in rows:
        if not (gt_path(row) / "complete").is_file():
            raise FileNotFoundError(row["path"])
    assemblies = {r["path"]: gt_meta(r) for r in rows}
    refs = mappings({a[0] for a in assemblies.values()})
    status = collections.Counter()
    output = WORK / "gt.tmp"
    with gzip.open(output, "wt") as out:
        for r in rows:
            acc, stem, hc = assemblies[r["path"]]
            t, name, assembly = refs.get(acc, (r["taxid"], r["name"], stem))
            if not t:
                # These historical assembly names predate current NCBI
                # synonym, biotype or subspecies assignments.
                native = {
                    "canFam4": 9615,
                    "GCA_008000775.1": 2594042,
                    "GCA_000758245.1": 1765,
                    "GCA_000320385.1": 1235461,
                    "GCA_000769595.1": 224326,
                }
                if acc not in native:
                    status["no TaxID"] += 1
                    continue
                t = species_of(native[acc])
            path = gt_path(r)
            url = GT + r["path"]
            inputs = {url: sha(path / "index")}
            inputs.update({url + f.name: sha(f) for f in sorted(path.glob("*.json"))})
            p = dict(inputs=inputs, high_confidence_set=hc)
            rel = release(t, "GtRNAdb", acc, url + stem + "-tRNAs.bed", "22", sha(path / "bed"), p)
            try:
                records = list(gt_rows(r, stem))
                if not records:
                    raise ValueError("No BED records")
                counts = count(records, tiers)
            except (ValueError, KeyError) as exc:
                print("invalid", r, exc, flush=True)
                status["invalid"] += 1
                continue
            print(
                project.compact(
                    dict(
                        release=rel,
                        counts=counts,
                        assembly_name=assembly,
                        scientific_name=name,
                    )
                ),
                file=out,
            )
            status["ok"] += 1
    if status["ok"] != len(rows):
        raise ValueError(status)
    output.replace(WORK / "gt.jsonl.gz")
    print(status)


RC_TYPES = {
    "rRNA": "rrna",
    "tRNA": "trna",
    "snRNA": "snrna",
    "snoRNA": "snorna",
    "lncRNA": "lncrna",
    "lincRNA": "lncrna",
}
RC_REF = "https://doi.org/10.1093/nar/gky1034"
RC_NOTES = (
    "RNAcentral 28.0 publishes stranded exon coordinates on named assemblies. "
    "Each export distinguishes supplier locations from RNAcentral alignments. "
    "For alignments the project requires one placement and at least 99% reported identity. "
    "Supplier names are retained per release. The export omits much of their evidence, so "
    "appearing here adds no confidence to any claim made by a supplier. Known organelle "
    "accessions are excluded. Observed sequence extents give lower bounds on window counts."
)
RC_RULES = {
    "rc.native": (
        3,
        "The named expert database supplied these genomic coordinates to RNAcentral. The transcript has a specific RNA type and intact exon structure. The export lacks record-level validation evidence.",
    ),
    "rc.aligned": (
        3,
        "RNAcentral alignment with reported identity of at least 99% and only one reported placement of this sequence on this assembly. The annotation and strand are specific. Identity can be rounded.",
    ),
    "rc.multi": (
        4,
        "RNAcentral reports multiple placements of the sequence. Its alignment alone does not identify the originating locus.",
    ),
    "rc.identity": (
        4,
        "Alignment identity is absent or below 99%. The project withholds this placement.",
    ),
    "rc.invalid": (
        4,
        "Strand, exon bounds, transcript identifier or sequence class could not be reconciled with the mapped parent.",
    ),
    "rc.unsuitable": (
        4,
        "Explicitly partial, pseudogenic, poorly assigned, nonprimary or implausibly short mature RNA. A complete lncRNA must contain at least 200 annotated nucleotides.",
    ),
    "rc.gap": (
        4,
        "Gap of at most five bases between RNAcentral exon blocks. The gap need not be an intron.",
    ),
    "rc.origin": (
        4,
        "Coordinate source missing, inconsistent supplier metadata, or TaxID outside the named assembly species.",
    ),
}


@functools.cache
def taxonomy():
    from annotations.ncbi_taxa import Taxonomy

    return Taxonomy(WORK.parent / "ncbi/taxa.sqlite")


@functools.cache
def species_of(t):
    return taxonomy().species(t) if t else None


# These files carry older names than the strain or assembly in the public dump.
# Rows must still match the individual URS TaxID. The v2.0 file, for instance,
# also contains records from two unrelated species with that assembly name.
RC_SPECIES = {
    "bos_indicus_hybrid.UOA_Brahman_1": 30522,
    "blumeria_graminis.EF2": 2867405,  # DH14
    "colletotrichum_gloeosporioides.GCA_000319635.1": 690256,  # Nara gc5
    "cryptococcus_neoformans.ASM9104v1": 40410,  # JEC21
    "fusarium_solani.v2.0": 2747968,  # 77-13-4
    "gaeumannomyces_graminis.Gae_graminis_V2": 36779,  # R3-111a-1
    "terrapene_carolina_triunguis.T_m_triunguis-2.0": 2587831,
}
# The GCF accession identifies the same assembly even after a TaxID correction.
RC_RETAXONOMIZED = {
    "GCF_032854445.1": (13599, 3198878),
}


def rc_lines(path, only_transcripts=False):
    with gzip.open(path, "rt") as f:
        for line in f:
            if line.startswith("#"):
                continue
            v = line.rstrip("\n").split("\t")
            if v[2] != "transcript" and (only_transcripts or v[2] != "noncoding_exon"):
                continue
            a = dict(k.split("=", 1) for k in v[8].split(";") if "=" in k)
            if a.get("type") in RC_TYPES:
                yield v[2], a, (v[0], v[6], int(v[3]) - 1, int(v[4]))


def rc_counts(path, target, non_nuclear):
    referenced = set()
    places = collections.Counter()
    taxids = collections.Counter()
    expert = set()
    for typ, a, loc in rc_lines(path, True):
        if typ == "transcript":
            if a.get("source") == "expert-database":
                expert.add(a["ID"])
            referenced.add(loc[0])
            places[a["Name"]] += 1
            taxids[int(a["Name"].rsplit("_", 1)[1])] += 1
    if not taxids:
        return None, {}, {}, set()
    species = {species_of(t) for t in taxids}
    if len(species) == 1 and target is None:
        target = next(iter(species))
    if target is None or target not in species:
        raise ValueError("Species mismatch: " + str(taxids) + " vs " + str(target))
    sequences = collections.defaultdict(list)
    sources = collections.defaultdict(set)
    withheld = collections.defaultdict(lambda: dict(records=0, why={}, examples={}))
    chosen = {}

    def reject(f, q, id):
        row = withheld[f]
        row["records"] += 1
        row["why"][q] = row["why"].get(q, 0) + 1
        row["examples"].setdefault(q, id)

    for typ, a, loc in rc_lines(path):
        kind = RC_TYPES[a["type"]]
        key = a["Name"]
        if species_of(int(key.rsplit("_", 1)[1])) != target:
            if typ == "transcript":
                reject(kind, "rc.origin", a["ID"])
            continue
        # Avoid materializing millions of redundant placements of repeats.
        id = a["ID"] if typ == "transcript" else a["Parent"]
        if places[key] > 1 and id not in expert:
            if typ == "transcript":
                reject(kind, "rc.multi", id)
            continue
        if typ != "transcript":
            sequences[a["Parent"]].append((kind, *loc))
            continue
        id = a["ID"]
        source = a.get("source", "")
        if source == "expert-database":
            db = a.get("providing_databases", "")
            decision = "rc.native" if db else "rc.origin"
        else:
            db = a.get("databases", "")
            decision = (
                "rc.origin"
                if source != "alignment" or not db
                else "rc.multi"
                if places[key] != 1
                else "rc.identity"
                if float(a.get("identity", 0)) < 0.99
                else "rc.aligned"
            )
        if re.search(
            r"pseudo|fragment|partial|unclassified|unassigned|undetermined",
            a.get("description", ""),
            re.I,
        ):
            decision = "rc.unsuitable"
        if id in chosen:
            raise ValueError("Repeated transcript ID " + id)
        chosen[id] = (loc, kind, decision, db)
    valid = []
    for id, (loc, kind, q, db) in chosen.items():
        seq, st, lo, hi = loc
        exons = sorted(set(sequences.pop(id, [])))
        if (
            st not in "+-"
            or lo < 0
            or hi <= lo
            or not exons
            or exons[0][3] != lo
            or exons[-1][4] != hi
            or any((f, c, s) != (kind, seq, st) or y <= x for f, c, s, x, y in exons)
            or any(x[4] > y[3] for x, y in zip(exons, exons[1:]))
        ):
            q = "rc.invalid"
        elif seq in non_nuclear or organelle(seq) or re.search("_alt|_patch", seq, re.I):
            q = "rc.unsuitable"
        elif sum(b - a for *_, a, b in exons) < (200 if kind == "lncrna" else 30):
            q = "rc.unsuitable"
        if RC_RULES[q][0] == 4:
            reject(kind, q, id)
            continue
        sources[q].update(db.split(","))
        blocks = [(l, h, kind, q) for *_, l, h in exons]
        for x, y in zip(exons, exons[1:]):
            d = y[3] - x[4]
            if d > 5:
                blocks.append((x[4], y[3], "intron", q))
            elif d:
                reject("intron", "rc.gap", id)
        valid.append(model(id, seq, st, blocks))
    result = count(valid, {k: v[0] for k, v in RC_RULES.items()}) if valid else {}
    for f, rows in withheld.items():
        result.setdefault(f, {})["4"] = rows
    return (
        target,
        result,
        {k: sorted(v) for k, v in sources.items()},
        referenced.intersection(non_nuclear),
    )


def rc_plan():
    rows = plans("rc")
    for row in rows:
        row["label"] = re.sub(r"^(.*?gca_\d+\.\d+|[^.]+)\.", "", row["path"], count=1).removesuffix(
            ".gff3.gz"
        )
        m = re.search(r"(gc[af])_?(\d{9})[v.](\d+)", row["path"], re.I)
        row["assembly"] = f"{m[1].upper()}_{m[2]}.{m[3]}" if m else row["label"]
        # Vespa's native filename uses "gca ... v2rs". V2 of the named
        # Nanaimo assembly belongs to RefSeq (GenBank has v1 only).
        if row["assembly"] == "GCA_014083535.2":
            row["assembly"] = "GCF_014083535.2"
    labels = {(RC_SPECIES.get(r["path"].removesuffix(".gff3.gz"), r["taxid"]), r["label"]) for r in rows}
    accs = collections.defaultdict(set)
    with gzip.open(WORK.parent / "ncbi/genbank.gz", "rt") as f:
        for line in f:
            if line.startswith("#"):
                continue
            r = line.rstrip().split("\t")
            key = (int(r[6]), r[15])
            if key in labels:
                accs[key].add(r[0])
    for r in rows:
        t = RC_SPECIES.get(r["path"].removesuffix(".gff3.gz"), r["taxid"])
        if not r["assembly"].startswith(("GCA_", "GCF_")) and len(accs[t, r["label"]]) == 1:
            r["assembly"] = next(iter(accs[t, r["label"]]))
    return rows


def roles(recheck=()):
    import time

    from annotations.carbon_bulk_roles import read

    file = WORK / "rna-roles.jsonl"
    classified = {k for k, _ in map(json.loads, file.open())} if file.exists() else set()
    classified.difference_update(recheck)
    assemblies = sorted(
        {r["assembly"] for r in rc_plan() if re.fullmatch(r"GC[AF]_\d+\.\d+", r["assembly"])}
        - classified
    )
    with file.open("a") as out:
        for i in range(0, len(assemblies), 90):
            batch = assemblies[i : i + 90]
            reports = read(
                ",".join(batch) + "/dataset_report?page_size=200&filters.assembly_version=all_assemblies"
            )
            for report in reports.get("reports", []):
                k = report["accession"]
                non_nuclear = set()
                if report.get("organelle_info"):
                    q = (
                        k
                        + "/sequence_reports?page_size=1000&chromosomes=MT&chromosomes=Pltd&chromosomes=Pt&chromosomes=Mt&chromosomes=API&chromosomes=mtDNA"
                    )
                    result = read(q)
                    if not result.get("reports"):
                        from annotations.carbon_bulk_roles import refs

                        _, missing = refs((k, report["organelle_info"]), all_roles=True)
                        non_nuclear.update(v for v, _ in missing)
                    if result.get("next_page_token"):
                        raise ValueError("Role report incomplete: " + k)
                    for r in result.get("reports", []):
                        if r.get("assembly_unit") == "non-nuclear":
                            for field in ("refseq_accession", "genbank_accession"):
                                if field in r:
                                    non_nuclear.add(r[field])
                    time.sleep(0.35)
                print(json.dumps([k, sorted(non_nuclear)]), file=out, flush=True)


def nonnuclear_roles():
    rolefile = WORK / "rna-roles.jsonl"
    if not rolefile.exists():
        raise FileNotFoundError("Run the roles command first.")
    # Versioned sequence accessions keep their identity across references.
    # This lookup supplies assembly role only and is never tier corroboration.
    role_sources = {seq: acc for acc, names in map(json.loads, rolefile.open()) for seq in names}
    for source in ("organelle-refs.jsonl", "complete-refs.jsonl"):
        path = WORK / source
        if path.exists():
            for acc, names in map(json.loads, path.open()):
                for seq, size in names:
                    role_sources.setdefault(seq, acc)
    historical = WORK / "archive-refs.jsonl"
    if historical.exists():
        for acc, names, url in map(json.loads, historical.open()):
            for seq, size in names:
                role_sources.setdefault(seq, acc)
    return role_sources


def collect_rc():
    dest = WORK / "rc-final"
    dest.mkdir(exist_ok=True)
    rows = rc_plan()
    role_sources = nonnuclear_roles()
    refs = mappings({r["assembly"] for r in rows})
    for row in rows:
        path = WORK / "rc" / row["path"]
        out = dest / row["path"]
        if out.exists() or not path.exists():
            continue
        try:
            target = refs.get(row["assembly"], (row["taxid"],))[0]
            target = RC_SPECIES.get(path.name.removesuffix(".gff3.gz"), target)
            old, new = RC_RETAXONOMIZED.get(row["assembly"], (target, None))
            if new:
                assert target == new
            tax, counts, sources, non_nuclear = rc_counts(path, old, role_sources)
            tax = new or tax
            if not counts:
                out.write_text("{}")
                continue
            label = row["label"]
            assembly = row["assembly"]
            extra = {"suppliers": sources}
            if non_nuclear:
                extra["non_nuclear"] = {k: role_sources[k] for k in sorted(non_nuclear)}
            if new or (row["taxid"] and tax != row["taxid"]):
                extra["original_name"] = row["name"]
                if new:
                    extra["original_taxid"] = old
            rel = release(tax, "RNAcentral", assembly, RC + path.name, "28.0", sha(path), extra)
            out.write_text(
                project.compact(
                    dict(
                        release=rel,
                        counts=counts,
                        assembly_name=label,
                        scientific_name=row["name"],
                    )
                )
            )
        except Exception as exc:
            print(path.name, repr(exc), flush=True)
    missing = [r["path"] for r in rows if not (dest / r["path"]).exists()]
    if missing:
        raise ValueError("Missing RNAcentral summaries: " + ", ".join(missing))
    output = WORK / "rc.tmp"
    with gzip.open(output, "wt") as stream:
        saved = set()
        for p in sorted(dest / r["path"] for r in rows):
            data = json.loads(p.read_text())
            if not data:
                continue
            rel = data["release"]
            # Different native exports occasionally share a reference name.
            # Keep only distinct inputs, with stable IDs per release and digest.
            ident = hashlib.sha256((rel["id"] + "|" + rel["sha256"]).encode()).hexdigest()[:20]
            if ident not in saved:
                saved.add(ident)
                rel.update(id=ident, origin_id=ident)
                print(project.compact(data), file=stream)
    output.replace(WORK / "rc.jsonl.gz")


def decisions():
    from annotations.rna_bulk_families import rules as family_rules
    from annotations.rna_bulk_noncode import PROVIDER as noncode_info
    from annotations.rna_bulk_noncode import rules as noncode_rules

    rules = family_rules() + noncode_rules()

    def add(provider, id, features, reason, tier, ref):
        rules.append(
            dict(
                id=id,
                version=1,
                tier_id=tier,
                status="assessed",
                scope={provider: features},
                reason=reason,
                citation=ref,
            )
        )

    for id, (tier, text) in RC_RULES.items():
        add(
            "RNAcentral",
            id,
            ["rrna", "trna", "snrna", "snorna", "lncrna", "intron"],
            text,
            tier,
            RC_REF,
        )
    add(
        "GtRNAdb",
        "gt.bad",
        ["trna"],
        "BED exon coordinates or strand fail structural checks.",
        4,
        GT,
    )
    (WORK / "rules.json").write_text(project.compact(rules))
    (WORK / "providers.json").write_text(
        project.compact(
            [dict(id="RNAcentral", name="RNAcentral", notes=RC_NOTES, reference=RC_REF), noncode_info]
        )
    )


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    if sys.argv[1] == "plan":
        plan()
    elif sys.argv[1] == "fetch":
        fetch(sys.argv[2], int(sys.argv[3]))
    elif sys.argv[1] == "gt":
        collect_gt()
    elif sys.argv[1] == "roles":
        roles()
    elif sys.argv[1] == "rc":
        collect_rc()
    elif sys.argv[1] == "rules":
        decisions()
