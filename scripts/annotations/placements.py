"""Verify TimeTree exports against a local NCBI taxdump, without network calls.

Inputs and results stay within data/support. The saved, versioned crosswalk
can be used for analysis without retaining the full NCBI dump.
"""

import html
import json
import re
import sys
import tarfile
from collections import defaultdict

import project
from annotations.clock import BLOCKS, asset, identify, normalize


def ncbi_names(species, dump):
    """Map unambiguous scientific names and accepted alias types to species."""
    kinds = {"scientific name", "synonym", "equivalent name", "genbank synonym"}
    names = defaultdict(set)
    for t, s in species.items():
        names[normalize(s["scientific_name"])].add(t)
    with tarfile.open(dump) as archive:

        def lines(file):
            for line in archive.extractfile(file + ".dmp"):
                yield line.decode().rstrip("\t|\n").split("\t|\t")

        nodes = {int(t): (int(p), sys.intern(r)) for t, p, r, *_ in lines("nodes")}
        roots = {}
        for t in nodes:
            s = t
            while s != 1 and s not in species and nodes[s][1] != "species":
                s = nodes[s][0]
            if s in species:
                roots[t] = s
        for t, n, _, kind, *_ in lines("names"):
            if kind in kinds and int(t) in roots:
                names[normalize(n)].add(roots[int(t)])
        # Detect names that also resolve outside the project's species inventory.
        for t, n, _, kind, *_ in lines("names"):
            if kind in kinds and int(t) not in roots and nodes[int(t)][1] == "species":
                key = normalize(n)
                if key in names:
                    names[key].add(int(t))
    return {n: next(iter(ts)) for n, ts in names.items() if len(ts) == 1}


def upload_labels(raw):
    """Newick can echo the requested name even when a proxy was substituted."""
    true = {
        normalize(html.unescape(x))
        for x in re.findall(
            'rank="(?:species|subspecies)" otu="true" name="([^"]+)"', raw
        )
    }
    rejected = {
        normalize(html.unescape(x))
        for x in re.findall(r"([^<>\n]+) \(replaced with", raw)
    }
    return true - rejected, rejected


def verify(db, names):
    tax = project.taxonomy(db)
    block = {}
    for t, c in db.execute("select ncbi_taxid,clade_id from species"):
        b = tax["clades"][c]["branch"]
        path = [*tax["branches"][b]["ancestors"], b]
        keys = ("archaea", "bacteria", "fungi", "animals", "green-plants")
        block[t] = next((n for p, n in zip(keys, BLOCKS) if p in path), "backbone")
    verified, _ = upload_labels(asset("backbone.html.gz"))
    cross = {}
    for b in BLOCKS:
        leaves = re.findall(r"[(,]('[^']*'|[^:,()]+):", asset(b + ".nwk.gz"))
        lookup = {}
        for label in leaves:
            t = identify(label, names)
            if t is None:
                continue
            if b == "backbone":
                if normalize(label) not in verified:
                    continue
                if block[t] != b and cross[block[t]].get(label) != t:
                    continue
            elif block[t] != b:
                continue
            lookup[label] = t
        cross[b] = lookup
    return cross


if __name__ == "__main__":
    db = project.connect()
    species = {
        r["ncbi_taxid"]: r
        for r in db.execute(
            "select ncbi_taxid,scientific_name from species where clade_id not like 'viral-%'"
        )
    }
    dump = project.CACHE / "clock/taxdump.gz"
    cross = verify(db, ncbi_names(species, dump))
    # Verification alone cannot replace a reviewed selection or crosswalk.
    if cross != json.loads(asset("tips.json.gz")):
        raise ValueError("Changed TimeTree/NCBI identities require review")
    print("All tip assignments reproduced.")
