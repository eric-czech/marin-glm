"""EnhancerAtlas 3.0 coordinate counts; aggregate tissue calls per reference."""

import collections
import concurrent.futures
import gzip
import hashlib
import json
import re
import subprocess
from urllib.parse import quote

from annotations.specialist_imports import CACHE, fetch

URL = "http://singlecelldb.com/EnhancerAtlas3/"
REF = "https://github.com/EvansGao/EnhancerAtlas3"


def listing():
    index = fetch(URL + "downloadv3.php", CACHE / "ea3.htm").read_text()
    files = collections.defaultdict(set)
    for path, sp in re.findall(
        r"href='(DataProcess/download/enhancer/([^/]+)/[^']+\.bed)'", index
    ):
        files[sp].add(path)
    return files


def local(path):
    return CACHE / "atlas" / (hashlib.sha256(path.encode()).hexdigest()[:20] + ".gz")


def get(path):
    target = local(path)
    if target.exists():
        return
    try:
        body = subprocess.check_output(
            ["curl", "--compressed", "--max-time", "600", "-fsSL", URL + quote(path)]
        )
        assert body and len(body.split(b"\n", 1)[0].split(b"\t")) >= 3
    except (subprocess.CalledProcessError, AssertionError):
        print("Failed:", path, flush=True)
        return
    tmp = target.with_suffix(".part")
    tmp.write_bytes(gzip.compress(body, 2, mtime=0))
    tmp.replace(target)


def collect():
    (CACHE / "atlas").mkdir(exist_ok=True)
    files = listing()
    paths = [
        p
        for sp in sorted(files, key=lambda k: len(files[k]))
        for p in sorted(files[sp])
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(get, paths))


# Species and labeled references from the project's release README.
# UCSC build names or exact matching GenBank records, for length checking only.
SPECIES = {
    "at": (3702, "TAIR10", "GCA_000001735.1"),
    "bt": (9913, "bosTau9", None),
    "ce": (6239, "ce11", None),
    "cg": (10029, "CHOK1GS_HDv1", "GCA_900186095.1"),
    "cs": (60711, "ChlSab1", "GCA_000409795.2"),
    "dm": (7227, "dm6", None),
    "dr": (7955, "danRer11", None),
    "ese": (1768030, "ASM31002v1", "GCA_000310025.1"),
    "gg": (9031, "galGal6", None),
    "hs": (9606, "hg38", None),
    "kl": (28985, "ASM251v1", "GCA_000002515.1"),
    "mam": (9544, "rheMac10", None),
    "mm": (10090, "mm10", None),
    "os": (4530, "IRGSP-1.0", "GCF_001433935.1"),
    "pf": (5833, "ASM276v2", "GCA_000002765.2"),
    "pt": (9598, "panTro5", None),
    "rn": (10116, "rn7", None),
    "sc": (4932, "sacCer3", None),
    "sl": (4081, "SL3.0", "GCA_000188115.3"),
    "sp": (4896, "ASM294v2", "GCA_000002945.2"),
    "spu": (7668, "Spur_5.0", "GCA_000002235.4"),
    "ss": (9823, "susScr11", None),
    "tbb": (5691, "TryBru", "GCA_000002445.1"),
    "tg": (5811, "TGA4", "GCA_000006565.2"),
    "xt": (8364, "UCB_Xtro_10.0", "GCA_000004195.4"),
    "zm": (4577, "B73 RefGen v4", "GCA_000005005.6"),
}


def norm(alias):
    return alias.lower().removeprefix("chr")


def lengths(sp):
    taxid, asm, acc = SPECIES[sp]
    url = (
        f"https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/{acc}/sequence_reports?page_size=1000"
        if acc
        else f"https://api.genome.ucsc.edu/list/chromosomes?genome={asm}"
    )
    path = CACHE / "sizes" / (sp + ".json")
    if path.exists():
        return url, json.loads(path.read_text())
    aliases = {}

    def put(alias, length):
        old = aliases.setdefault(norm(alias), length)
        assert old == length, (alias, old, length)

    nexturl = url
    while nexturl:
        raw = subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "90", "--retry", "3", nexturl]
        )
        data = json.loads(raw)
        if not acc:
            assert data["genome"] == asm
            for alias, length in data["chromosomes"].items():
                put(alias, length)
            break
        for seq in data.get("reports", []):
            assert seq["assembly_accession"] == acc
            if seq.get("assembly_unit") != "Primary Assembly":
                continue
            keys = [
                "sequence_name",
                "refseq_accession",
                "genbank_accession",
                "ucsc_style_name",
            ]
            if seq.get("role") == "assembled-molecule":
                keys.append("chr_name")
            for key in keys:
                alias = seq.get(key)
                if alias:
                    put(alias, seq["length"])
                    if key == "genbank_accession":
                        put(alias.split(".")[0], seq["length"])
        token = data.get("next_page_token")
        nexturl = url + "&page_token=" + quote(token) if token else None
    assert aliases, sp
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(aliases, sort_keys=True))
    return url, aliases


def refs():
    for sp in SPECIES:
        try:
            print(sp, len(lengths(sp)[1]), flush=True)
        except (subprocess.CalledProcessError, AssertionError, KeyError) as e:
            print("Failed", sp, e, flush=True)


PROVIDER = dict(
    id="EnhancerAtlas",
    name="EnhancerAtlas",
    notes="Release 3.0 consensus enhancer calls per tissue or cell type. These are integrated experimental profiles. The atlas score is not a probability of regulatory activity.",
    reference=REF,
)
CONF = "atlas.consensus"
INVALID = "atlas.invalid"
MISMATCH = "atlas.maize"
DECISIONS = [
    dict(
        id=id,
        version=1,
        tier_id=tier,
        status="assessed",
        scope={"EnhancerAtlas": ["enhancer"]},
        citation=REF,
        reason=reason,
    )
    for id, tier, reason in [
        (
            CONF,
            2,
            "EnhancerAtlas integrated experimental profiles to call candidate enhancers. There is no requirement for a positive reporter at each interval.",
        ),
        (
            INVALID,
            4,
            "Unmatched sequence, alternate locus, organelle, or coordinates outside the stated reference.",
        ),
        (
            MISMATCH,
            4,
            "Release 3.0 lists maize B73v4, but thousands of starts in all three maize tracks are beyond v4 chromosome lengths. No trustworthy assembly assignment.",
        ),
    ]
]


def measure(sp, files, tax):
    import array

    import numpy as np

    taxid, asm, _ = SPECIES[sp]
    ref, lens = lengths(sp)
    bins = collections.defaultdict(lambda: array.array("Q"))
    manifest = {}
    for p in sorted(files):
        path = local(p)
        assert path.exists(), p
        data = gzip.decompress(path.read_bytes())
        assert data.endswith(b"\n"), p
        manifest[p] = hashlib.sha256(data).hexdigest()
        for line in data.decode().splitlines():
            fields = line.split()
            if sp == "rn" and p.endswith("/INS-1.bed") and fields == ["0686"]:
                # The native export contains one orphaned score fragment.
                continue
            if len(fields) != 4:
                raise ValueError((p, line))
            ch, a, b, score = fields
            ch = norm(ch)
            a, b = int(a), int(b)
            assert 0 <= a < b < 2**32, p
            length = lens.get(ch, 0)
            eligible = (
                length >= b
                and ch not in {"mt", "m", "pt", "mtr", "ab325691", "mito"}
                and not ch.endswith(("_alt", "_hap", "_fix"))
                and "_hap" not in ch
            )
            bins[(eligible and sp != "zm", ch)].append((a << 32) + b)
    # Coordinates are strand-free. Sort and union within each sequence; memory
    # stays bounded for the mammalian collections by packing uint32 endpoints.
    pos = neg = short = long = 0
    for (ok, ch), buf in bins.items():
        sites = np.unique(np.frombuffer(buf, dtype=np.uint64))
        if not ok:
            neg += len(sites)
            continue
        pos += len(sites)
        start = (sites >> 32).astype("int64")
        end = (sites & 0xFFFFFFFF).astype("int64")

        def tiles(w):
            left = start // w
            right = np.minimum((end - 1) // w + 1, lens[ch] // w)
            previous = np.r_[0, np.maximum.accumulate(right[:-1])]
            return int(np.maximum(0, right - np.maximum(previous, left)).sum())

        short += tiles(2048)
        long += tiles(131072)
    stats = {}
    if pos:
        stats["2"] = dict(
            n=pos,
            records=None,
            why={CONF: pos},
            examples={},
            t=short,
            full=long,
            through=[pos, short, long],
            bound=False,
        )
    if neg:
        stats["4"] = dict(
            n=neg,
            records=None,
            why={MISMATCH if sp == "zm" else INVALID: neg},
            examples={},
        )
    method = (
        f"EnhancerAtlas 3.0 tissue and cell-type consensus calls. Union of {len(files)} BED tracks. "
        "Repeated spans count once. Source builds follow the release README. Contig names and lengths were checked against the stated build. "
        "The checksum covers a sorted JSON map from relative BED paths to their SHA256 hashes."
    )
    if sp == "ese":
        method += " The provider names E. sp. Ec32. The assembly retains an obsolete E. siliculosus species label. Phaeoexplorer assigns this exact reference strain to a distinct Ectocarpus species, TaxID 1768030."
    if sp == "rn":
        method += " One orphaned score fragment without coordinates in INS-1.bed is not an interval."
    if sp == "zm":
        method += " The maize release fails the stated reference check and is excluded as a whole."
    key = f"EnhancerAtlas/3.0/{sp}"
    version = "3.0 · " + asm
    hashed = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    release = dict(
        id=hashlib.sha256(key.encode()).hexdigest()[:20],
        provider_id="EnhancerAtlas",
        ncbi_taxid=taxid,
        assembly_id=asm,
        version=version,
        name="EnhancerAtlas · " + version,
        producer="EnhancerAtlas",
        url=URL + "downloadv3.php",
        sha256=hashed,
        origin_id=None,
        provenance=dict(
            basis="placements",
            method=method,
            project_url=REF,
            reference_sizes=ref,
            source_folder=URL + "DataProcess/download/enhancer/" + sp + "/",
        ),
    )
    row = dict(
        release=release,
        counts={"enhancer": stats},
        scientific_name=tax.name(taxid),
        assembly_name=asm,
    )
    if sp == "ese":
        row["named_reference"] = True
        release["provenance"]["species_assignment"] = (
            "https://phaeoexplorer.sb-roscoff.fr/organism/ectocarpus-siliculosus-1a_male"
        )
    return row


def summarize(files):
    from annotations.ncbi_taxa import Taxonomy

    tax = Taxonomy(CACHE.parent / "ncbi" / "taxa.sqlite")
    assert set(files) == set(SPECIES)
    (CACHE / "atlas-providers.json").write_text(json.dumps([PROVIDER]))
    (CACHE / "atlas-decisions.json").write_text(json.dumps(DECISIONS))
    with gzip.open(CACHE / "atlas.partial.gz", "wt") as f:
        for sp, pp in sorted(files.items()):
            v = measure(sp, pp, tax)
            print(sp, v["counts"], flush=True)
            print(json.dumps(v), file=f)
    (CACHE / "atlas.partial.gz").replace(CACHE / "atlas.jsonl.gz")


if __name__ == "__main__":
    import sys

    if "refs" in sys.argv:
        refs()
    elif "count" in sys.argv:
        summarize(listing())
    else:
        collect()
