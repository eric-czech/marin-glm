"""Y1000+ released gene models and tRNAscan-SE calls, per native assembly.

The authors' FINAL_Tip_ID establishes identity when older assembly filenames
and taxon names differ. Accepted species use named NCBI identities. The
bounded extraction reads annotation members only, with no genome or peptide
collections required.
"""

import gzip
import hashlib
import json
import re
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

from annotations.bulk import gff_counts
from annotations.ncbi_taxa import named_species
from annotations.specialist_imports import digest, fetch
from annotations.specialist_imports.native import CACHE, DIR, Taxonomy

NAME = "Y1000+"
REF = "https://doi.org/10.1126/science.adj4503"
URL = "https://ndownloader.figshare.com/files/"
PROVIDERS = [
    dict(
        id=NAME,
        name=NAME,
        notes="Comparative budding yeast genome survey. The authors uniformly annotated 1,154 assemblies. Their final species assignments resolve names in older file labels.",
        reference="https://y1000plus.wei.wisc.edu/data/",
    )
]


def assignments():
    with zipfile.ZipFile(fetch(URL + "43128553", DIR / "names.xlsx")) as z:
        table = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        strings = [
            "".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        for row in table.findall(".//{*}row")[1:]:
            assembly, early, key, other, final = [
                strings[int(c.findtext("{*}v"))] for c in row if c.get("t") == "s"
            ]
            yield assembly, (final, early, other)


def canon(tip):
    return " ".join(tip.lower().replace("[", "").replace("]", "").split("_")[:2])


def match(tax):
    aliases = dict(assignments())
    needs = {canon(k) for v in aliases.values() for k in v}
    names = defaultdict(set)
    exact = defaultdict(set)
    strains = defaultdict(set)
    code = lambda n: re.sub(r"[^a-z0-9]", "", n.lower())
    strain_ids = {code("_".join(k.split("_")[2:])) for v in aliases.values() for k in v}
    with tarfile.open(CACHE.parent / "ncbi/taxdump.gz") as z:
        for l in z.extractfile("names.dmp"):
            t, name, _, kind, *_ = l.decode().rstrip("\t|\n").split("\t|\t")
            # Taxdump synonyms frequently append the naming authority.
            n = canon(" ".join(name.split()[:2])) if kind == "synonym" else canon(name)
            if n.endswith(" sp.") and kind in ("synonym", "scientific name"):
                sp = tax.species(int(t))
                if sp and 147537 in tax.lineage(sp) and named_species(tax.name(sp)):
                    strains[code(name)].add(sp)
                continue
            if kind == "type material" and code(name) in strain_ids:
                sp = tax.species(int(t))
                if sp and 147537 in tax.lineage(sp) and named_species(tax.name(sp)):
                    strains[code(name)].add(sp)
            if n not in needs:
                continue
            if kind not in (
                "scientific name",
                "synonym",
                "equivalent name",
                "genbank synonym",
                "misspelling",
            ):
                continue
            sp = tax.species(int(t))
            if sp and 147537 in tax.lineage(sp) and named_species(tax.name(sp)):
                names[n].add(sp)
                if canon(name) == n:
                    exact[n].add(sp)
    names.update(exact)
    identities = {}
    for a, (tip, early, other) in aliases.items():
        final = canon(tip)
        hits = names.get(final, set())
        if not named_species(final[0].upper() + final[1:]):
            matched = strains.get(code(tip), set())
            if len(matched) == 1:
                identities[a] = next(iter(matched)), tip, "exact strain " + tip
            continue
        via = tip
        if not hits and named_species(final[0].upper() + final[1:]):
            # The catalogue corrects grammatical endings and adopts names absent
            # from the NCBI snapshot. An explicit old name with the same species
            # epithet is acceptable when the final identifier is a binomial.
            def root(n):
                return re.sub(r"(us|um|a)$", "", n.split()[-1])

            for prev in (early, other):
                key = canon(prev)
                if root(final) == root(key) and len(key.split()) == 2 and key in names:
                    hits = names[key]
                    via = prev
                    break
        if len(hits) != 1:
            # A named strain crosswalk is stronger than guessing from similar spelling.
            key = code("_".join(early.split("_")[2:]))
            if (
                key
                and len(strains[key]) == 1
                and named_species(final[0].upper() + final[1:])
            ):
                sp = next(iter(strains[key]))
                if (
                    sp in hits
                    or canon(early) == final
                    or tax.name(sp).split()[1] in final.split()
                ):
                    hits = {sp}
                    via = "type material " + early
        if len(hits) == 1:
            identities[a] = next(iter(hits)), tip, via
    # Exact collection strains and spelling changes documented by the
    # provider's assembly / strain / final-tip crosswalk.
    curated = {
        "Hanseniaspora_smithiae": 1888986,
        "Pichia_galeolata": 2866352,
        "Ashbya_aceri": 566037,
        "Candida_parapsilosis_CDC_317": 5480,
        "Pichia_mandshurica": 121235,
        "Saccharomycopsis_olivae": 1305769,
        "Tetrapisispora_pingtungensis": 1321244,
    }
    for a, (tip, early, other) in aliases.items():
        if tip in curated:
            identities[a] = curated[tip], tip, early
    misses = {k: v for k, v in aliases.items() if k not in identities}
    print(len(aliases), len(identities), len({v[0] for v in identities.values()}))
    (DIR / "missyeast.json").write_text(json.dumps(misses))
    (DIR / "yeasttax.json").write_text(json.dumps(identities))
    return identities


def collect(tax, ids):
    entries = {}
    for filename, source, ending, md5 in [
        ("y1.tar.gz", "40534991", ".final.gff3", "957f2659a60c9ce51e9c9b4f24ef0ff8"),
        ("ytrna.tar.gz", "40479287", ".tRNA.gff", "6706fe33ba527d23ef523d41f8ae47fe"),
    ]:
        arc = fetch(URL + source, DIR / filename)
        with arc.open("rb") as f:
            assert hashlib.file_digest(f, "md5").hexdigest() == md5
        seen = set()
        digest_arc = digest(arc)
        with (
            tempfile.TemporaryDirectory(dir=CACHE) as work,
            tarfile.open(arc, "r|gz") as z,
        ):
            path = Path(work) / "model.gff"
            for member in z:
                if not member.name.endswith(ending):
                    continue
                a = Path(member.name).name.removesuffix(ending)
                if a not in ids:
                    a = a.replace("_Candida_sp_SPAdes", "_Candida_sp._SPAdes")
                if a not in ids:
                    continue
                assert a not in seen
                seen.add(a)
                t, tip, via = ids[a]
                path.write_bytes(z.extractfile(member).read())
                isrna = filename == "ytrna.tar.gz"
                remap = {
                    (f, k): "study.align"
                    for f in ("cds", "intron")
                    for k in ("model.ab", "open.origin", "submit.build")
                }
                c = gff_counts(path, NAME, remap=remap)
                if isrna:
                    c = {f: v for f, v in c.items() if f == "trna"}
                    if not c:
                        continue
                else:
                    assert "cds" in c, f"No CDS: {member.name}"
                if a not in entries:
                    method = "Project-wide annotation used BRAKER v2.1.6 with Saccharomycetes OrthoDB v10 proteins. The authors retained the longest transcript. The release digest identifies the gene-model member."
                    asm = NAME + ":" + a
                    entries[a] = dict(
                        scientific_name=tax.name(t),
                        assembly_name=asm,
                        counts={},
                        release=dict(
                            id=hashlib.sha256(asm.encode()).hexdigest()[:20],
                            provider_id=NAME,
                            ncbi_taxid=t,
                            assembly_id=asm,
                            version="2024",
                            name=NAME + " · " + tip,
                            producer=NAME,
                            url=URL + source,
                            sha256=digest(path),
                            origin_id=None,
                            provenance=dict(
                                basis="placements",
                                method=method,
                                project_url=REF,
                                method_url=URL + "40535000",
                                names_url=URL + "43128553",
                                species_label=tip,
                                ncbi_name_match=via,
                                member=member.name,
                                archive_sha256=digest_arc,
                            ),
                        ),
                    )
                if t in {1888986, 2866352}:
                    entries[a]["named_reference"] = True
                    entries[a]["scientific_name"] = tip.replace("_", " ")
                if isrna:
                    detail = entries[a]["release"]["provenance"]
                    detail.update(
                        trna_url=URL + source,
                        trna_sha256=digest(path),
                        trna_member=member.name,
                    )
                    detail["method"] += (
                        " tRNA calls are from the separate tRNAscan-SE deposit for this assembly."
                    )
                entries[a]["counts"].update(c)
            print(filename, len(seen), len(set(ids) - seen), flush=True)
    assert set(ids) == set(entries)
    with gzip.open(CACHE / "y1000.part.gz", "wt") as f:
        for k in sorted(entries):
            print(json.dumps(entries[k]), file=f)
    (CACHE / "y1000.part.gz").replace(CACHE / "y1000.jsonl.gz")
    (CACHE / "y1000-providers.json").write_text(json.dumps(PROVIDERS))


if __name__ == "__main__":
    tax = Taxonomy(CACHE.parent / "ncbi/taxa.sqlite")
    collect(tax, match(tax))
