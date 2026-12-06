"""Coordinate census for the Ensembl FTP releases, including community builds.

The accession/date pair from the provider manifest identifies the gene build.
When several assemblies are available for one species and producer select the
primary, highest-level assembly, then the latest release. Original evidence
decisions, not cross-provider matches, determine the tier.
"""

import collections
import csv
import gzip
import hashlib
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, unquote

import project
from annotations import ensembl_bacteria as bacteria
from annotations.ensembl_imports import PLANTS
from annotations.ncbi_taxa import Taxonomy, named_species

ROOT = project.ROOT / "data/support/cache/ensembl"
BASE = "https://ftp.ebi.ac.uk/pub/ensemblorganisms/"
DIVISIONS = ["vertebrates", "plants", "metazoa", "protists", "fungi", "bacteria"]
LEVELS = {"complete genome": 4, "chromosome": 3, "scaffold": 2, "contig": 1}
RESTRICT = re.compile(r"alt(?:ernate|ernative|[._])|haplotig|non.?ref|partial", re.IGNORECASE)


def fetch(url, path, timeout=2400):
    if path.exists():
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".part")
    url = quote(url, safe=":/")
    for j in range(10):
        p = subprocess.run(
            [
                "curl",
                "-fsSL",
                "--connect-timeout",
                "20",
                "--speed-limit",
                "4000",
                "--speed-time",
                "60",
                "--max-time",
                str(timeout),
                "-C",
                "-",
                "-o",
                str(tmp),
                url,
            ],
            capture_output=True,
            check=False,
        )
        if not p.returncode:
            tmp.replace(path)
            return
        if b"404" in p.stderr:
            break
        time.sleep(min(2**j, 75))
    raise OSError(p.stderr.decode().strip())


def obtain():
    manifest = ROOT / "species.json.gz"
    if not manifest.exists():
        raw = ROOT / "species.json"
        fetch(BASE + "species.json", raw)
        tmp = manifest.with_suffix(".part")
        tmp.write_bytes(gzip.compress(raw.read_bytes()))
        tmp.replace(manifest)
        raw.unlink()
    fetch("https://ftp.ensembl.org/pub/rapid-release/species_metadata.json", ROOT / "rapid.json")
    for d in DIVISIONS:
        path = (
            "https://ftp.ensembl.org/pub/release-116/"
            if d == "vertebrates"
            else "https://ftp.ensemblgenomes.ebi.ac.uk/pub/release-63/" + d + "/"
        )
        fetch(path + "species_Ensembl" + d.capitalize() + ".txt", ROOT / (d + ".txt"))


def candidates():
    with gzip.open(ROOT / "species.json.gz") as h:
        meta = json.load(h)
    rows = []
    for s in meta["species"].values():
        tid = int(s["species_taxonomy_id"])
        for acc, a in s["assemblies"].items():
            for p, versions in a["genebuild_providers"].items():
                for date, rel in sorted(versions.items(), reverse=True):
                    files = rel["paths"].get("genebuild", {}).get("files", {}).get("annotations", {})
                    path = files.get("genes.gff3.gz")
                    if not path:
                        continue
                    r = {
                        "t": tid,
                        "name": s["scientific_name"],
                        "acc": acc,
                        "asm": a["name"],
                        "level": a["level"] or "",
                        "p": p,
                        "date": date,
                        "url": BASE + path,
                        "manifest": BASE + "species.json",
                    }
                    rows.append(r)
                    break
    return rows


def pick(rows):
    # Prioritize curated references over reannotated strain / haplotype assemblies.
    preferred = {"TAIR10", "GRCh38.p14", "GRCm39"}

    def rank(r):
        return (
            r["asm"] in preferred,
            not bool(RESTRICT.search(r["asm"])),
            LEVELS.get(r["level"].lower(), 0),
            r["date"],
            r["acc"],
        )

    grouped = collections.defaultdict(list)
    for r in rows:
        # Keep a conventional reference alongside a recovered, phased
        # single-parent assembly when they are independently annotated.
        grouped[r["t"], r["p"], r["acc"] in HAPLOTYPES].append(r)
    return [max(group, key=rank) for group in grouped.values()]


def references(rows, selected):
    """Include specialist primary references and regulatory build assemblies."""
    from annotations.ensembl_regulation import ASM, IDS

    wanted = {ASM.get(name, name): tax for name, tax in IDS.items()}
    aliases = {}
    for division in ("plants", "fungi", "metazoa", "protists"):
        with (ROOT / (division + ".txt")).open() as h:
            for item in csv.DictReader(h, delimiter="\t"):
                if item["assembly_accession"]:
                    aliases[item["assembly_accession"]] = item["species"]
    seen = {r["acc"] for r in selected}
    refs = [
        r
        for r in rows
        if r["acc"]
        and r["acc"] not in seen
        and (wanted.get(r["asm"]) == r["t"] or aliases.get(r["acc"]) == r["name"].lower().replace(" ", "_"))
    ]
    return pick(refs)


def rapid_routes(rows):
    """An exact earlier distribution of a dated native build, on Ensembl's other server."""
    from_rm = json.loads((ROOT / "rapid.json").read_text())
    by_acc = {r["assembly_accession"]: r for r in from_rm}
    for r in rows:
        p, date, acc = r["p"], r["date"], r["acc"]
        if p not in {"ensembl", "braker"} or not r["url"].startswith(BASE):
            continue
        prior = by_acc.get(acc)
        if not prior or date > "2024_11" or prior["assembly_name"] != r["asm"]:
            continue
        if prior["geneset"] not in (date, "ENS01" if p == "ensembl" else "BRK01"):
            continue
        slug = prior["species"].replace(" ", "_")
        r["rapid"] = (
            f"https://ftp.ensembl.org/pub/rapid-release/species/{slug}/{acc}/"
            f"{p}/geneset/{date}/{slug}-{acc}-{date}-genes.gff3.gz"
        )


def ident(r):
    return hashlib.sha256(("Ensembl|" + r["url"]).encode()).hexdigest()[:20]


def legacy():
    def older(d):
        version = "116" if d == "vertebrates" else "63"
        base = (
            "https://ftp.ensembl.org/pub/release-116/"
            if d == "vertebrates"
            else "https://ftp.ensemblgenomes.ebi.ac.uk/pub/release-63/" + d + "/"
        )
        for row in csv.DictReader((ROOT / (d + ".txt")).open(), delimiter="\t"):
            tid = int(row["taxonomy_id"])
            key = row["species"]
            directory = row["core_db"].split("_core")[0]
            collection = directory + "/" if directory.endswith("_collection") else ""
            build = row["genebuild"]
            asm = row["assembly"]
            acc = row["assembly_accession"]
            producer = (
                "prokka"
                if build.lower().endswith("prokka")
                else "braker"
                if build.startswith("BRK")
                else "ensembl"
                if "ensembl" in build.lower() or build.startswith("ENS")
                else "community"
            )
            file = key.capitalize() + "." + asm + "." + version + ".gff3.gz"
            yield {
                "t": tid,
                "name": row["#name"],
                "acc": acc,
                "asm": asm,
                "level": "",
                "p": producer,
                "date": version,
                "build": build,
                "division": d,
                "url": base + "gff3/" + collection + key + "/" + file,
                "manifest": base + "species_Ensembl" + d.capitalize() + ".txt",
            }

    return [r for d in DIVISIONS for r in older(d)]


def species_links(rows):
    db = Taxonomy(ROOT.parent / "ncbi/taxa.sqlite")
    ids = {t: n for t in {r["t"] for r in rows} if (n := db.species(t)) is not None}
    names = {t: db.name(t) for t in set(ids.values())}
    db.db.close()
    return ids, names


# Single-parent haplotypes of hybrids, identified by the exact historical
# accession. These versions no longer appear in the current assembly summary.
HAPLOTYPES = {
    "GCA_018350195.1": (9694, 10039171),
    "GCA_016509475.1": (37029, 9077581),
}


def accession_links(rows):
    """The current NCBI record of a versioned assembly wins over import names."""
    wanted = {r["acc"] for r in rows if r["acc"]}
    links = {k: v[0] for k, v in HAPLOTYPES.items()}
    for name in ["genbank", "refseq"]:
        with gzip.open(ROOT.parent / "ncbi" / (name + ".gz"), "rb") as h:
            for line in h:
                acc = line.split(b"\t", 1)[0].decode()
                if acc in wanted:
                    links[acc] = int(line.split(b"\t", 7)[6])
    # The original assembly name is obsolete. The algal consortium now
    # identifies its Ectocarpus model strain as Ectocarpus sp. Ec32.
    links["GCA_000310025.1"] = 1768030
    # PanOat Tables S1 and S3 and Ensembl identify CN25955 as A. occidentalis.
    links["GCA_947310975.1"] = 311213
    return links


def census():
    obtain()
    db = project.connect()
    existing = {int(t) for (t,) in db.execute("select ncbi_taxid from species")}
    seen = {
        (t, a)
        for t, a in db.execute("select ncbi_taxid,assembly_id from releases where provider_id='Ensembl'")
    }
    all_rows = candidates() + legacy()
    rapid = json.load((ROOT / "rapid.json").open())
    assembly = accession_links(all_rows)
    extra = [{"t": t} for t in set(assembly.values())]
    mapping, names = species_links(all_rows + extra + [{"t": s["taxonomy_id"]} for s in rapid])
    old = {}
    rows = []
    omitted = collections.Counter()
    for r in all_rows:
        # F. culmorum UK99 Mt supplies only an organellar reference.
        if r["acc"] == "GCA_903064735.1":
            omitted["organelle assembly"] += 1
            continue
        # Amagalon is a synthetic interspecies hybrid, not either parent.
        if r["acc"] == "GCA_947310255.1":
            omitted["hybrid assembly"] += 1
            continue
        source = mapping.get(r["t"])
        t = mapping.get(assembly.get(r["acc"]), source)
        if t != source:
            r["ensembl_taxid"] = r["t"]
        if t is None:
            omitted["unplaced TaxID"] += 1
            continue
        name = names[t]
        if t != 1768030 and t not in existing and not named_species(name):
            omitted["unnamed species"] += 1
            continue
        r.update(t=t, name=name)
        if "division" in r:
            old[r["acc"]] = r
        rows.append(r)
    modern = {(r["t"], r["acc"]) for r in rows if "division" not in r}
    older = [r for r in rows if "division" in r and (r["t"], r["acc"]) not in modern]
    rows = [r for r in rows if "division" not in r]
    for r in rows:
        before = old.get(r["acc"])
        if before and before["t"] == r["t"]:
            r.update(division=before["division"], build=before["build"])
    chosen = pick(rows + older)
    chosen.extend(references(rows + older, chosen))
    candidates_by_source = collections.Counter(r["p"].split("_")[0] for r in chosen)
    present = {r["t"] for r in chosen}
    # Historic labels include several strain reassignments. Reconcile by
    # exact assembly before asking whether Rapid provides a distinct species.
    unique_rapid = []
    for r in rapid:
        key = assembly.get(r["assembly_accession"], r["taxonomy_id"])
        tax = mapping.get(key)
        if tax and tax not in present and named_species(names[tax]):
            unique_rapid.append(r["assembly_accession"])
    print(
        "Sources",
        candidates_by_source,
        "discarded assembly rows",
        omitted,
        "unique rapid",
        len(unique_rapid),
    )
    if unique_rapid:
        raise ValueError(f"Rapid Release accession missing in dated manifests: {unique_rapid}")
    with gzip.open(ROOT.parent / "ncbi/manifest.gz", "rt") as src:
        ncbi = {json.loads(s)["acc"] for s in src}
    ncbi.update(
        r[0] for r in db.execute("select assembly_id from releases where provider_id in ('RefSeq','GenBank')")
    )
    prior = ROOT / "queue.json"
    indexed = {ident(r) for r in json.loads(prior.read_text())} if prior.exists() else set()

    def rank(r):
        return (
            r["t"] not in existing,
            r["p"] == "prokka",
            r["p"] in ("refseq", "genbank"),
            ident(r),
        )

    queue = []
    for r in sorted(chosen, key=rank):
        if (r["t"], r["acc"]) in seen and ident(r) not in indexed and not needs_signatures(r):
            continue
        if r["p"] in ("refseq", "genbank") and r["acc"] in ncbi and ident(r) not in indexed:
            continue
        queue.append(r)
    rapid_routes(queue)
    (ROOT / "queue.json").write_text(json.dumps(queue))
    print("Coordinate exports", len(queue))


# Blanket promotion of imported models simply because Ensembl mirrors them
# would erase the distinction between native and community annotations.
DECISIONS = {
    bacteria.RULE: bacteria.DECISION,
    "ens.archive": (
        3,
        "Versioned INSDC or community gene model imported into Ensembl. The assembly, import route and typed coordinates identify a traceable model. Individual supporting RNA, protein or manual evidence is not established.",
        "https://jun2026-protists.ensembl.org/info/genome/annotation/gff_annotation.html",
    ),
    "ens.prokka": (
        3,
        "Ensembl Bacteria identifies a Prokka build. This tier uses the typed models in its GFF3. Separate protein-signature tables are used only for eukaryotic imports.",
        "https://jun2026-bacteria.ensembl.org/info/genome/annotation/index.html",
    ),
    "ens.predict": (
        3,
        "Ensembl identifies a BRAKER or Helixer build. The method is traceable, but per-model support for boundaries is unavailable.",
        BASE + "README.md",
    ),
    "ens.interpro": (
        2,
        "The dated Ensembl cross-reference file attributes a Gene Ontology term to a specific InterPro entry for the matching gene, transcript and translated protein. This supports coding potential. It does not validate coding boundaries, introns, UTRs or expression.",
        "https://github.com/Ensembl/ensembl-production/blob/985abbef4e5856caceac8be34c7af70c53f434e9/modules/Bio/EnsEMBL/Production/Pipeline/ProteinFeatures/StoreGoXrefs.pm#L78-L105",
    ),
    "ens.protein": (
        2,
        "The Ensembl Genomes Core collection records a translated protein feature linked to an InterPro entry. The assembly, transcript ID, coordinates, strand and peptide ID match this Ensembl import. This supports coding potential, with boundaries still inferred.",
        "https://www.ensembl.org/info/docs/api/core/core_schema.html#protein_feature",
    ),
    "ens.fly": (
        1,
        "FlyBase D. melanogaster transcript. FlyBase manually annotates its coding and noncoding gene sets. Pseudogenes, incomplete ends and incompatible placements are assessed separately.",
        "https://flybase.org/reports/FBrf0229216",
    ),
    "ens.worm": (
        2,
        "WormBase C. elegans coding model. Transcript evidence, comparative alignments and targeted expert revision inform the models. Curation is incomplete across individual isoforms.",
        "https://jun2026-metazoa.ensembl.org/info/genome/annotation/manual_annotation/wormbase.html",
    ),
    "ens.plant": (
        2,
        "An Ensembl Plants import whose assembly-specific project describes transcript or protein support for its gene-build procedure. The precise boundaries remain inferred. The release identifies the project and evidence used.",
        "https://jun2026-plants.ensembl.org/info/genome/annotation/gff_annotation.html",
    ),
    "ens.vector": (
        2,
        "VectorBase import of an assembly annotated by the 16-anopheline or Glossina genome consortium. The project used native transcript alignments in MAKER. Exact gene structure remains inferred. The release links to the relevant study.",
        "https://doi.org/10.1126/science.1258522",
    ),
    "ens.rna": (
        2,
        "A typed short RNA labeled as an Ensembl Genomes prediction. The division pipeline uses tRNAscan-SE, RNAmmer or family-specific Rfam matches. Imported RNA bearing another producer's name is assessed separately.",
        "https://jun2026-plants.ensembl.org/info/genome/annotation/ncrna.html",
    ),
    "ens.havana": (
        2,
        "An Ensembl transcript marked HAVANA or Ensembl/HAVANA. The source identifies a manual or merged model, but does not provide independent support for every feature boundary.",
        "https://www.ensembl.org/info/genome/genebuild/human_annotation.html",
    ),
}


def protein_support(path, raw):
    """Match provider-attributed signatures to the exact GFF translation."""
    signatures = {}
    # Some legacy descriptions use Latin-1. Preserve bytes so a malformed
    # identifier can never collapse onto another identifier during matching.
    with gzip.open(path, "rt", errors="surrogateescape") as src:
        reader = csv.DictReader(src, delimiter="\t", quoting=csv.QUOTE_NONE)
        for row in reader:
            if row["db_name"] != "GO" or row["info_type"] != "DEPENDENT":
                continue
            hit = re.search(r"(?:^|;\s*)InterPro:(IPR\d{6}):IEA(?:;|$)", row["source"] or "")
            gene, tx, pep = (row[k + "_stable_id"] for k in ("gene", "transcript", "protein"))
            if hit and gene and tx and pep:
                signatures.setdefault((gene, tx, pep), hit[1])
    # Require one matching gene and peptide for each transcript. A GO term
    # assigned to a different isoform or protein cannot support this CDS.
    genes = collections.defaultdict(set)
    peptides = collections.defaultdict(set)
    with gzip.open(raw, "rt", errors="surrogateescape") as h:
        for line in h:
            if "\tID=transcript:" in line:
                match = re.search(r"ID=transcript:([^;]+);Parent=gene:([^;\s]+)", line)
                if match:
                    genes[match[1]].add(match[2])
            elif "\tCDS\t" in line:
                parent = re.search(r"Parent=transcript:([^;\s]+)", line)
                protein = re.search(r"protein_id=([^;\s]+)", line)
                if parent:
                    peptides[parent[1]].add(protein[1] if protein else "")
    return {
        tx: ipr
        for (gene, tx, protein), ipr in signatures.items()
        if genes[tx] == {gene} and peptides[tx] == {protein}
    }


def inspect(raw, r):
    source = collections.Counter()
    models = {}
    accession_seen = dated = False
    with gzip.open(raw, "rb") as h:
        header = h.readline()
        if not header.startswith(b"##gff-version 3"):
            # Some imported assemblies and bacterial gene sets start with
            # a feature in lieu of a GFF directive. Include it in both passes.
            cols = header.rstrip().split(b"\t")
            if len(cols) != 9 or not cols[3].isdigit() or not cols[4].isdigit():
                raise ValueError("Expected GFF3")
            h.seek(0)
        for line in h:
            if line[0:1] == b"#":
                if line.startswith(b"#!genome-build-accession"):
                    acc = re.search(rb"GC[AF]_\d+\.\d+", line)
                    if acc and not r["acc"]:
                        r["acc"] = acc[0].decode()
                    if acc and acc[0].decode() == r["acc"]:
                        accession_seen = True
                    if acc and acc[0].decode() != r["acc"]:
                        raise ValueError("GFF3 accession does not match manifest")
                if line.startswith(b"#!genebuild-last-updated"):
                    dated = r["date"].replace("_", "-") in line.decode()
                continue
            if b"\tID=transcript:" not in line:
                continue
            fields = line.rstrip().split(b"\t")
            method = fields[1].decode().lower()
            source[method] += 1
            if re.fullmatch("ensembl_?(plants|protists|fungi|metazoa)", method):
                # Specific enzyme/family searches are documented for RNAs
                # added by the division. These methods do not apply to genes
                # merely imported and tagged with the originating producer.
                bio = re.search(rb"biotype=(tRNA|rRNA|snRNA|snoRNA)(?:;|$)", fields[-1])
                if bio:
                    tid = fields[-1].split(b";")[0][3:].decode()
                    models[(tid, bio[1].decode().lower(), "open.origin")] = "ens.rna"
            tid = fields[-1].split(b";")[0][3:].decode()
            if "havana" in method or (
                r["t"] == 7227 and r["p"] == "flybase" and tid.startswith("transcript:FBtr")
            ):
                reason = "ens.havana" if "havana" in method else "ens.fly"
                models[(tid, "*", "open.origin")] = reason
    if r.get("rapid") and not (accession_seen and dated):
        raise ValueError("Rapid Release build date or accession unconfirmed")
    if not source:
        raise ValueError("No typed transcripts in gene set")
    return source, models


# Match the study assembly and actual transcript label. Revised assemblies
# and later annotations with a different upstream source do not inherit this.
ANOPHELES = {
    "GCA_000349025.1",
    "GCA_000349045.1",
    "GCA_000349065.1",
    "GCA_000349105.1",
    "GCA_000349125.2",
    "GCA_000349145.1",
    "GCA_000349165.1",
    "GCA_000349185.1",
    "GCA_000472065.2",
    "GCA_000473185.1",
    "GCA_000473375.1",
    "GCA_000473445.2",
    "GCA_000473525.2",
    "GCA_000473845.2",
}
GLOSSINA = {"GCA_000688735.1", "GCA_000671755.1", "GCA_000688715.1", "GCA_000818775.1"}


STUDIES = {
    "GCA_000147395.1": "10.1038/ng.3044",
    "GCA_001633185.2": "10.1038/s41467-022-29584-y",
    "GCA_030347555.1": "10.1038/s41467-023-37489-7",
    "GCA_018703725.1": "10.1038/s41588-021-00922-y",
    "GCA_003073215.1": "10.1038/s41586-018-0108-0",
    "GCA_002575655.1": "10.1038/nature24486",
    "GCA_902162155.1": "10.1038/ng.3435",
}


def vector_study(r, source):
    if r["p"] != "veupathdb" or set(source) != {"vectorbase"}:
        return None
    if r["acc"] in ANOPHELES:
        return "https://doi.org/10.1126/science.1258522"
    if r["acc"] in GLOSSINA:
        return "https://doi.org/10.1186/s13059-019-1768-2"
    return None


def imported_plant(r, source):
    # Some references also have a separate native genebuild. Its transcripts
    # do not inherit support from the community's annotation on the same DNA.
    return r["acc"] in PLANTS and (
        r["p"].startswith("community") or (r["acc"] == "GCA_910574605.1" and set(source) == {"pgsb"})
    )


def classify(r, source):
    group = r["p"]
    method = r["p"].replace("_", " ")
    remap = {}
    if group == "ensembl":
        method = "Native Ensembl genebuild"
        if set(source) - {"unknown", ".", "ensembl"}:
            remap["open.origin"] = "ens.archive"
    elif group == "prokka":
        # MGnify stable IDs are opaque hashes. They can contain NM_ by
        # coincidence, without any RefSeq transcript being present.
        remap.update({reason: "ens.prokka" for reason in ("open.origin", "ensembl.align", "ref.placement")})
    elif group in ("helixer", "braker"):
        remap.update({"open.origin": "ens.predict", "ensembl.align": "ens.predict"})
    else:
        # The normalized import, provider build and source tags remain visible.
        # An otherwise unspecified source ('community' alone) cannot establish
        # a named build method. Withhold those rows if no source is identified.
        unspecified = {"unknown", ".", "ensembl"}
        if group != "community" or r.get("build") or set(source) - unspecified:
            remap["open.origin"] = "ens.archive"
            remap["ensembl.align"] = "ens.archive"
        else:
            remap["ensembl.align"] = "open.origin"
    coding = ["cds", "intron", "5utr", "3utr"]
    if vector_study(r, source):
        method = "VectorBase · MAKER with native transcript assemblies"
        for f in coding:
            remap[(f, "open.origin")] = "ens.vector"
        if r["acc"] in GLOSSINA:
            for f in ["rrna", "snrna", "snorna", "trna"]:
                remap[(f, "open.origin")] = "rna.profile"
    if r["t"] == 6239 and group == "wormbase":
        for f in coding:
            remap[(f, "open.origin")] = "ens.worm"
    if imported_plant(r, source):
        slug, evidence = PLANTS[r["acc"]]
        method = f"{r['p'].replace('_', ' ')} · {evidence}"
        coding_only = {
            "Brassica_rapa_ro18",
            "Ipomoea_triloba",
            "Saccharum_spontaneum",
            "Secale_cereale",
            "Capsicum_annuum",
            "Corylus_avellana",
            "Brassica_rapa",
        }
        targets = coding[:2] if slug in coding_only or "No native transcriptome" in evidence else coding
        for f in targets:
            remap[(f, "open.origin")] = "ens.plant"
            remap[(f, "ensembl.align")] = "ens.plant"
        if r["acc"] == "GCA_003473485.2":
            remap[("lncrna", "open.origin")] = "ens.plant"
        if evidence.startswith("OGE ") or r["acc"] == "GCA_003473485.2":
            for f in ["rrna", "snrna", "snorna", "trna"]:
                remap[(f, "open.origin")] = "rna.profile"
    if r.get("build") and not r["url"].startswith(BASE):
        method += " · " + r["build"]
    if r["acc"] == "GCA_000341915.1":
        method = "Ensembl Metazoa · MAKER"
        remap["open.origin"] = "ens.archive"
    return method, remap


def download(r, raw):
    try:
        fetch(r["url"], raw)
    except OSError as exc:
        if "404" not in str(exc) or r["url"].startswith(BASE):
            raise
        # Several legacy manifest assembly names differ from the FTP filenames.
        # Accept only the single complete export for the requested release.
        # Some assembly names contain slashes. Strip the whole name first.
        prefix = r["url"].removesuffix(f".{r['asm']}.{r['date']}.gff3.gz")
        parent = prefix.rsplit("/", 1)[0] + "/"
        files = raw.with_suffix(".html")
        fetch(parent, files)
        ending = "." + r["date"] + ".gff3.gz"
        choices = [
            unquote(link)
            for link in re.findall(r'href="([^"]+)"', files.read_text())
            if link.endswith(ending) and "/" not in link
        ]
        files.unlink()
        if len(choices) != 1:
            raise ValueError("No unique full-assembly GFF3 in " + parent) from exc
        url = parent + choices[0]
        fetch(url, raw)
        return url
    return r["url"]


def needs_signatures(r):
    """Use a native dated cross-reference when the coding build is T3.

    Match only an adjacent file from this release. The legacy divisions have
    a different layout without this dated sidecar. Bacteria are assessed
    under the separate MGnify and INSDC policies.
    """
    return (
        r["url"].startswith(BASE)
        and r.get("division") != "bacteria"
        and r["p"] not in ("ensembl", "prokka", "flybase")
        and r["acc"] not in PLANTS
        and r["acc"] not in ANOPHELES | GLOSSINA
        and not (r["p"] == "wormbase" and r["t"] == 6239)
    )


def one(r):
    from annotations.bulk import gff_counts

    k = ident(r)
    raw = ROOT / "tmp" / (("rr-" if r.get("rapid") else "") + k + ".gz")
    if r.get("rapid"):
        url = r["rapid"]
        try:
            fetch(url, raw)
        except OSError as exc:
            if "404" not in str(exc):
                raise
            # The older mirror sometimes moved individual files. Use
            # only the matching dated accession in the primary manifest.
            return one({k: v for k, v in r.items() if k != "rapid"})
    else:
        url = download(r, raw)
    try:
        try:
            source, models = inspect(raw, r)
        except ValueError as exc:
            if r.get("rapid"):
                # Never attribute an unconfirmed earlier build to a later release.
                return one({key: value for key, value in r.items() if key != "rapid"})
            if (
                str(exc) != "No typed transcripts in gene set"
                or not url.startswith(BASE)
                or r.get("division") != "bacteria"
            ):
                raise
            # Some dated bacterial GFF3s contain genes only. The division's
            # release on this assembly preserves CDS and exon records.
            choices = [x for x in legacy() if x["acc"] == r["acc"] and x["build"] == r.get("build")]
            if len(choices) != 1:
                raise
            other = one(dict(choices[0], t=r["t"], name=r["name"]))
            other["release"].update(id=k, origin_id=k)
            other["release"]["provenance"]["distribution"] = (
                "Division GFF3 supplies explicit CDS records omitted in the dated export."
            )
            return other
        method, aliases = classify(r, source)
        xref = {}
        hits = {}
        reason = "ens.interpro"
        from annotations import ensembl_signatures as core

        if r.get("division") in ("fungi", "protists") and r["acc"] in core.paths():
            reason = "ens.protein"
            hits, xref = core.links(r["acc"], raw)
        elif needs_signatures(r):
            # A few older Rapid Release files contain only a header. Prefer
            # the current distribution of the same accession and dated build.
            # inspect() has checked these attributes on any Rapid Release GFF.
            for route in dict.fromkeys((r["url"], url)):
                xurl = route.removesuffix("genes.gff3.gz") + "xref.tsv.gz"
                path = raw.with_suffix(".current-xref.gz" if route == r["url"] else ".xref.gz")
                fetch(xurl, path)
                try:
                    hits = protein_support(path, raw)
                    xref = {"url": xurl, "sha256": project.sha(path), "translations": len(hits)}
                    if hits:
                        break
                finally:
                    path.unlink()
        for tx in hits:
            models[("transcript:" + tx, "cds", "open.origin")] = reason
            if aliases.get("ensembl.align") in ("ens.archive", "ens.predict", "open.origin"):
                models[("transcript:" + tx, "cds", "ensembl.align")] = reason

        def count(sizes=None):
            return gff_counts(
                raw,
                "Ensembl",
                family="ensembl",
                sizes=sizes,
                remap=aliases,
                model_remap=models,
                extra_rules={key: v[0] for key, v in DECISIONS.items()},
            )

        counts = count()
        if not counts:
            raise ValueError("No target classes")
        provenance = {
            "basis": "native GFF3",
            "project_url": r["manifest"],
            "method": method,
            "sources": dict(source),
        }
        if url.startswith(BASE) and any(
            p.get("bound") for feature in counts.values() for p in feature.values()
        ):
            # GFFs without sequence-region directives cannot establish the
            # size of the last complete window. Use the same build's index.
            index_url = url.removesuffix("geneset/genes.gff3.gz") + "genome/unmasked.fa.bgz.fai"
            index = raw.with_suffix(".fai")
            lengths = raw.with_suffix(".sizes")
            fetch(index_url, index)
            try:
                with index.open() as src, lengths.open("w") as out:
                    for line in src:
                        region, size, *_ = line.split("\t")
                        print(region, int(size), 0, 0, sep="\t", file=out)
                counts = count(lengths)
                provenance["sequence_index"] = {"url": index_url, "sha256": project.sha(index)}
            finally:
                index.unlink()
                lengths.unlink(missing_ok=True)
        if r["p"] == "prokka":
            short_rna, _ = bacteria.refine(raw)
            if short_rna:
                counts.update(short_rna)
                provenance["rna_basis"] = bacteria.BASIS
        if xref:
            bucket = counts.get("cds", {}).get("2", {}).get("examples", {})
            if reason in bucket:
                example = bucket[reason].removeprefix("transcript:")
                xref["example"] = example + " · " + hits[example]
            provenance["interpro"] = xref
        if r.get("ensembl_taxid"):
            provenance["ensembl_taxid"] = r["ensembl_taxid"]
        if imported_plant(r, source):
            slug, _ = PLANTS[r["acc"]]
            provenance["project_url"] = f"https://jun2026-plants.ensembl.org/{slug}/Info/Annotation/"
        if r["acc"] == "GCA_000341915.1":
            provenance["project_url"] = (
                "https://jun2026-metazoa.ensembl.org/Megaselia_scalaris/Info/Annotation/"
            )
        release = {
            "id": k,
            "provider_id": "Ensembl",
            "ncbi_taxid": r["t"],
            "assembly_id": r["acc"] or ("Ensembl:" + r["asm"]),
            "url": url,
            "version": r["date"],
            "sha256": project.sha(raw),
            "name": "Ensembl · " + r["asm"] + " · " + r["date"],
            "producer": method,
            "origin_id": k,
            "provenance": provenance,
        }
        return {"release": release, "counts": counts, "scientific_name": r["name"], "assembly_name": r["asm"]}
    finally:
        raw.unlink(missing_ok=True)


EXPORTS = ["current", "legacy", "rapid", "all"]


def collect(jobs=7, source="all"):
    from annotations.bulk import executable, rules

    executable()
    rules()
    queue = json.loads((ROOT / "queue.json").read_text())
    output = ROOT / (source + ".gz")
    done = set()
    for name in EXPORTS:
        prev = ROOT / (name + ".gz")
        if prev.exists():
            with gzip.open(prev, "rt") as h:
                done.update(json.loads(line)["release"]["id"] for line in h)
    if source == "rapid":
        queue = [r for r in queue if r.get("rapid")]
    elif source in ("current", "legacy"):
        queue = [
            r for r in queue if (source == "current") == r["url"].startswith(BASE) and not r.get("rapid")
        ]
    else:
        for r in queue:
            r.pop("rapid", None)
    # Process complete cached files first. Long-running concurrent collection
    # may be restarted without recounting completed records.
    cached = {p.stem.removeprefix("rr-") for p in (ROOT / "tmp").glob("*")}
    queue.sort(key=lambda r: (ident(r) not in cached, r["p"] != "flybase", r["p"] == "prokka"))
    queue = [x for x in queue if ident(x) not in done]
    # A grouped Core release supplies all of its members. Index it once.
    from annotations import ensembl_signatures as core

    grouped = {core.paths()[r["acc"]] for r in queue if r["acc"] in core.paths()}
    for link in sorted(grouped):
        core.build(link, core.download(link))
    print("Jobs", len(queue), flush=True)
    failed = 0
    with ThreadPoolExecutor(jobs) as w, (ROOT / (source + ".errors")).open("a", buffering=1) as errors:
        work = {w.submit(one, r): r for r in queue}
        for i, task in enumerate(as_completed(work)):
            r = work[task]
            try:
                result = task.result()
            except (OSError, ValueError, EOFError, subprocess.CalledProcessError) as exc:
                failed += 1
                print(ident(r), r["url"], str(exc), file=errors)
            else:
                with output.open("ab") as f:
                    f.write(gzip.compress((project.compact(result) + "\n").encode()))
            if (i + 1) % 100 == 0 or i + 1 == len(work):
                print(i + 1, len(work), failed, flush=True)
    if failed:
        raise ValueError(f"{failed} failed imports. See {ROOT / (source + '.errors')}")


def worm_origins():
    """A mirror shares its origin only for matching assembly and gene build."""
    index = {}
    for filename in ("worms.gz", "parasite.gz"):
        path = ROOT / filename
        if not path.exists():
            continue
        with gzip.open(path) as f:
            for line in f:
                release = json.loads(line)["release"]
                build = release["provenance"].get("genebuild", "")
                date = re.match(r"^(\d{4})-(\d{2})", build)
                if date:
                    index[(release["assembly_id"], "_".join(date.groups()))] = release["origin_id"]
    return index


def earlier_releases(db):
    """Match versioned distribution names to prior unambiguous gene builds."""
    files = collections.defaultdict(list)
    for r in legacy():
        files[r["url"].rsplit("/", 1)[-1]].append(r)
    found = {}
    accessions = {}
    for key, taxid, asm, url, origin in db.execute(
        "SELECT id,ncbi_taxid,assembly_id,url,origin_id FROM releases WHERE provider_id = 'Ensembl'"
    ):
        rows = files[url.rsplit("/", 1)[-1].replace(".gtf.gz", ".gff3.gz")]
        if len(rows) != 1:
            continue
        old = rows[0]
        if old["t"] != taxid or not old["acc"] or asm not in (old["asm"], old["acc"]):
            continue
        if asm != old["acc"]:
            accessions[key] = old["acc"]
        dates = re.findall(r"\d{4}-\d{2}", old["build"])
        if dates:
            found[(old["acc"], dates[-1].replace("-", "_"))] = origin or key
    if accessions:
        (ROOT / "prior-assemblies.json").write_text(json.dumps(accessions, indent=2))
    return found


def combine():
    """Reconcile restarted imports to accession-based identities and original release IDs."""
    expected = {ident(r): r for r in json.loads((ROOT / "queue.json").read_text())}
    rows = {}
    for name in EXPORTS:
        path = ROOT / (name + ".gz")
        if not path.exists():
            continue
        with gzip.open(path) as f:
            for line in f:
                row = json.loads(line)
                key = row["release"]["id"]
                if key in expected:
                    rows[key] = row
    db = project.connect()
    seen = {
        r["sha256"]: r
        for r in db.execute(
            "SELECT id,sha256,origin_id FROM releases WHERE provider_id='Ensembl' AND sha256 IS NOT NULL"
        )
    }
    weak, found = [], set()
    worm = worm_origins()
    earlier = earlier_releases(db)
    with gzip.open(ROOT / "ensembl.part", "wt") as out:
        for key, row in sorted(rows.items()):
            r = expected[key]
            rel = row["release"]
            row["scientific_name"] = r["name"]
            rel["ncbi_taxid"] = r["t"]
            rel["assembly_id"] = r["acc"] or rel["assembly_id"] or ("Ensembl:" + r["asm"])
            if r.get("ensembl_taxid"):
                rel["provenance"]["ensembl_taxid"] = r["ensembl_taxid"]
            if study := vector_study(r, rel["provenance"].get("sources", {})):
                rel["provenance"]["study_url"] = study
            if r["acc"] in PLANTS and PLANTS[r["acc"]][1].startswith("PanOat "):
                rel["provenance"]["study_url"] = "https://doi.org/10.1038/s41586-025-09676-7"
            if r["acc"] in STUDIES and imported_plant(r, rel["provenance"].get("sources", {})):
                rel["provenance"]["study_url"] = "https://doi.org/" + STUDIES[r["acc"]]
            if r["acc"] in HAPLOTYPES:
                rel["provenance"]["taxon_source"] = "https://www.ncbi.nlm.nih.gov/assembly/" + str(
                    HAPLOTYPES[r["acc"]][1]
                )
            if r["acc"] == "GCA_000310025.1":
                rel["provenance"]["taxon_source"] = (
                    "https://phaeoexplorer.sb-roscoff.fr/organism/ectocarpus-siliculosus-1a_male"
                )
            previous = seen.get(rel["sha256"])
            if previous:
                old = db.execute(
                    "SELECT feature_id,min(tier_id) FROM annotation_evidence "
                    "WHERE release_id=? AND tier_id<=3 GROUP BY feature_id",
                    (previous["id"],),
                )
                best = {
                    f: min((int(t) for t in data if t in "123"), default=4)
                    for f, data in row["counts"].items()
                }
                if any(best.get(f, 4) > tier for f, tier in old):
                    weak.append((key, r["name"]))
                    continue
                row["replace"] = rel["id"] = previous["id"]
                rel["origin_id"] = previous["origin_id"] or rel["id"]
            elif origin := earlier.get((r["acc"], rel["version"])):
                rel["origin_id"] = origin
                rel["provenance"]["mirror"] = "Ensembl · same assembly and dated gene build"
            if r["p"] == "wormbase" and (origin := worm.get((r["acc"], r["date"]))):
                rel["origin_id"] = origin
                rel["provenance"]["mirror"] = "WormBase · same assembly and dated gene build"
            found.add(key)
            out.write(project.compact(row) + "\n")
    db.close()
    missing = set(expected) - found
    if missing:
        (ROOT / "ensembl.part").unlink()
    else:
        (ROOT / "ensembl.part").replace(ROOT / "ensembl.gz")
    print(len(found), "releases", len(missing), "missing", weak, "weaker than prior counts")
    return missing


def decisions():
    features = collections.defaultdict(set)
    if (ROOT / "ensembl.gz").exists():
        with gzip.open(ROOT / "ensembl.gz") as h:
            for row in map(json.loads, h):
                for feature, tiers in row["counts"].items():
                    for counts in tiers.values():
                        for key in counts["why"]:
                            features[key].add(feature)
    rules = []
    for key, (tier, reason, url) in DECISIONS.items():
        rules.append(
            {
                "id": key,
                "version": 1,
                "tier_id": tier,
                "status": "assessed",
                "reason": reason,
                "scope": {"Ensembl": sorted(features[key])},
                "citation": url,
            }
        )
    (ROOT / "decisions.json").write_text(json.dumps(rules, indent=2))


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["census", "collect", "combine"])
    cli.add_argument("--jobs", type=int, default=7)
    cli.add_argument("--source", choices=["all", "current", "legacy", "rapid"], default="all")
    args = cli.parse_args()
    if args.action == "census":
        census()
    elif args.action == "combine":
        if combine():
            raise SystemExit("Incomplete release collection")
        from annotations.ensembl_signatures import discard_join_files

        discard_join_files()
        decisions()
    else:
        collect(args.jobs, args.source)
