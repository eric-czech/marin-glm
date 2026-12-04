"""Phytozome's normalized CDS exports and originating-project companions.

Only accept project fields on the same stable transcript and full stranded CDS
structure. A distinct revision is retained as such, even on an exact match.
"""

import re, gzip
from collections import Counter, defaultdict
import zipfile
import xml.etree.ElementTree as ET
import pyarrow as pa
from bed_evidence import rows, EXTRA
from record_store import CACHE


def expression(path):
    with zipfile.ZipFile(path) as z:
        strings = [
            "".join(si.itertext())
            for si in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        with z.open("xl/worksheets/sheet1.xml") as f:
            for _, node in ET.iterparse(f):
                if not node.tag.endswith("}row"):
                    continue
                if node.get("r") != "1":
                    tid = strings[int(node[0][0].text)]
                    values = [
                        float(v[0].text)
                        for v in node
                        if v.get("t", "n") == "n" and len(v)
                    ]
                    if len(values) != 219:
                        raise ValueError(tid)
                    yield tid, sum(n > 0 for n in values)
                node.clear()


def ipr(path):
    hits = defaultdict(list)
    for v in rows(path):
        if v[3] == "Pfam" and v[9] == "T":
            size = int(v[2])
            a, b = int(v[6]), int(v[7])
            if 1 <= a <= b <= size and float(v[8]) >= 0:
                hits[v[0]].append((v[4], size, a, b, float(v[8])))
    return hits


def union(intervals):
    merged = []
    for a, b in sorted(intervals):
        if merged and merged[-1][1] >= a:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def models(path, prefix=""):
    tx = {}
    cd = defaultdict(list)
    ex = defaultdict(list)
    for v in rows(path):
        if len(v) < 9 or v[2] not in {
            "mRNA",
            "CDS",
            "exon",
            "five_prime_UTR",
            "three_prime_UTR",
        }:
            continue
        a = dict(x.split("=", 1) for x in v[8].split(";") if "=" in x)
        start, end = int(v[3]) - 1, int(v[4])
        seq = v[0].removeprefix(prefix)
        if v[2] == "mRNA":
            key = a.get("Name", a["ID"])
            if key in tx:
                raise ValueError(key)
            tx[key] = (
                a["ID"],
                seq,
                v[6],
                a.get("conf_class", ""),
                a.get("pacid", ""),
                a.get("canonical_transcript", ""),
            )
        else:
            for key in a["Parent"].split(","):
                ex[key].append((start, end))
                if v[2] == "CDS":
                    cd[key].append((start, end, v[7]))
    return {
        name: (seq, s, sorted(cd[id]), union(ex[id]), q, pac, can)
        for name, (id, seq, s, q, pac, can) in tx.items()
    }


ORIGINS = {
    3702: ("tai21", ""),
    4113: ("potato_hc", ""),
    4530: ("rice_all", ""),
    3880: ("med", "medtr.A17_HM341.gnm4."),
    4577: ("maize", "chr"),
}


def homologs(row, tax):
    """Named non-self protein hits in JGI's own functional companion."""
    targets = [
        (10, 3702, r"AT[1-5CM]G[0-9]+"),
        (12, 3055, r"Cre[0-9]+[.]g[0-9]+"),
        (14, 4530, r"LOC_Os[0-9]+g[0-9]+"),
    ]
    return "|".join(
        row[i]
        for i, species, pattern in targets
        if i < len(row) and tax != species and re.fullmatch(pattern, row[i], re.I)
    )


def annotate(d, t, reference_rule=None):
    tax = d["taxid"]
    phy = CACHE / "raw" / d["id"]
    info = EXTRA / (d["id"] + "info")
    named = {}
    if info.exists():
        for row in rows(info):
            if len(row) >= 6:
                named[(row[2], row[0].removeprefix("PAC:"))] = (
                    row[4],
                    row[5],
                    homologs(row, tax),
                )
    if tax in ORIGINS:
        file, prefix = ORIGINS[tax]
        native = models(EXTRA / file, prefix)
        local = models(phy)
    else:
        local = {}
        with gzip.open(phy, "rt") as fp:
            for line in fp:
                if "\tmRNA\t" in line:
                    attrs = dict(
                        x.split("=", 1)
                        for x in line.strip().split("\t")[-1].split(";")
                        if "=" in x
                    )
                    local[attrs["Name"]] = (None,) * 5 + (attrs.get("pacid", ""),)
    flags = dict(rows(EXTRA / "rice_flags")) if tax == 4530 else {}
    if tax == 4113:
        tp = dict(expression(EXTRA / "expr"))
        pf = ipr(EXTRA / "pfam")
    counts = Counter()
    native_flags = []
    rules = []
    for n, features, old in zip(
        t["name"].to_pylist(),
        t["feature"].to_pylist(),
        t["decision"].to_pylist(),
        strict=True,
    ):
        v = local[n]
        matched = (n, v[5]) in named
        domains, family, hits = named.get((n, v[5]), ("", "", ""))
        counts["info_match"] += matched
        mark = ["PAC=" + v[5]]
        if domains:
            mark.append("Pfam=" + domains)
        if family:
            mark.append("Panther=" + family)
        rule = "plant.family" if domains or family else "open.plant"
        other = "plant.infer" if domains or family else "open.plant"
        if reference_rule:
            rule = reference_rule
            other = "plant.infer"
        if tax in ORIGINS:
            b = native.get(n)
            if (
                not b
                or b[:2] != v[:2]
                or [x[:2] for x in b[2]] != [x[:2] for x in v[2]]
            ):
                rule = other = "open.companion"
            else:
                counts["origin_match"] += 1
                other = "plant.infer" if b[3] == v[3] else "open.structure"
                if tax == 4113:
                    hits = pf[n]
                    libs = tp[n]
                    aa = sum(y - x for x, y, _ in v[2]) // 3
                    mark.extend(["HC", "libraries=" + str(libs)])
                    if hits:
                        e = min(h[4] for h in hits)
                        span = (
                            sum(
                                y - x
                                for x, y in union([(h[2] - 1, h[3]) for h in hits])
                            )
                            / hits[0][1]
                        )
                        mark.append(
                            "SpudDB_Pfam="
                            + ",".join(
                                f"{pfid}:{a}-{z}/{size}:{score:g}"
                                for pfid, size, a, z, score in hits
                            )
                        )
                    if b[2] != v[2] or any(aa not in (h[1], h[1] + 1) for h in hits):
                        rule = "open.phase"
                    elif libs and hits:
                        rule = "spud.dual"
                        counts["dual_e_gt_0.01"] += e > 0.01
                        counts["dual_span_lt_5pct"] += span < 0.05
                        counts["dual_span_lt_5pct_or_e_gt_0.01"] += (
                            span < 0.05 or e > 0.01
                        )
                    else:
                        rule = "spud.hc"
                if tax == 3702:
                    mark.append("conf_class=" + b[4])
                    rule = "araport.cds" if b[2] == v[2] else "open.phase"
                    if b[4] in ("8", "9", "10"):
                        rule = "araport.caution"
                if tax == 4530:
                    desc = flags.get(n, "")
                    mark.append("RGAP=" + desc)
                    if desc.endswith(", expressed") or desc == "expressed protein":
                        rule = "msu.rna"
                if tax == 4577:
                    mark.append("canonical=" + b[6])
                    rule = "nam.models"
                if tax == 3880:
                    mark.append("Mt4.0v2=" + b[4])
                    if b[4] == "HC":
                        rule = "med.hc"
                    elif not (domains or family):
                        rule = "open.med"
        if tax == 3847:
            rule = "soy.cds"
            other = "plant.infer"
        if tax == 3702 and ".uORF" in n:
            rule = "open.uorf"
        if rule == "open.plant" and hits:
            mark.append("best_hit=" + hits)
            rule = "plant.hit"
        assigned = [
            (rule if f == "cds" else other) if x == "plant.inspect" else x
            for x, f in zip(old, features)
        ]
        counts.update(set(assigned))
        native_flags.append(";".join(mark))
        rules.append(assigned)
    t = t.set_column(
        t.schema.get_field_index("decision"),
        "decision",
        pa.array(rules, type=pa.list_(pa.string())),
    )
    return t.append_column("project_support", pa.array(native_flags)), counts
