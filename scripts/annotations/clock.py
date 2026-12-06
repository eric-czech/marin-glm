"""Private TimeTree 6 species exports and verified tip-to-species crosswalk.

No inferred ages. Cross-tree comparisons require unanimous backbone anchors.
"""

import gzip
import json
import re
from pathlib import Path

LOCAL = Path(__file__).resolve().parents[2] / "data/support/local/timetree"
SOURCE = LOCAL / "v6"
BLOCKS = ("Archaea", "Bacteria", "Fungi", "Metazoa", "Viridiplantae", "backbone")


def normalize(s):
    return " ".join(
        s.lower().replace("_", " ").strip("'").replace("[", "").replace("]", "").split()
    )


def identify(label, names):
    n = normalize(label)
    if " complex lineage " in n:
        return None
    if n == "ostreococcus sp. lucimarinus":
        n = "ostreococcus sp. 'lucimarinus"
    if n in names:
        return names[n]
    # A nomenclatural status note is not part of the binomial.
    if n.endswith(" (nom. inval.)"):
        return names.get(n.removesuffix(" (nom. inval.)"))
    m = re.fullmatch(r"([a-z-]+) ([a-z-]+) subsp\. \2", n)
    return names.get(f"{m[1]} {m[2]}") if m else None


def read_tree(text, lookup):
    """Prune after computing heights. Leaves are TaxIDs, forks (age, children)."""
    tokens = iter(re.findall(r"[(),:;]|'[^']*'|[^(),:;\s]+", text))
    token = next(tokens)

    def walk():
        nonlocal token
        children = []
        if token == "(":
            while token in ("(", ","):
                token = next(tokens)
                children.append(walk())
            assert token == ")"
            token = next(tokens)
        label = ""
        if token not in (":", ",", ")", ";"):
            label, token = token, next(tokens)
        length = 0
        if token == ":":
            length = float(next(tokens))
            token = next(tokens)
        if not children:
            return length, lookup.get(label)
        height = max(h for h, q in children)
        assert height - min(h for h, q in children) < 0.001, (
            label,
            children[0][0],
            height,
        )
        kids = [q for h, q in children if q is not None]
        node = (round(height, 5), kids) if len(kids) > 1 else next(iter(kids), None)
        return height + length, node

    _, tree = walk()
    assert token == ";" and next(tokens, None) is None
    return tree


def tips(tree):
    if isinstance(tree, int):
        return {tree}
    return set().union(*(tips(c) for c in tree[1]))


def distances(tree, targets):
    """Youngest MRCA across resolved tips of each distinct species."""
    import numpy as np

    ids = sorted(tips(tree))
    rows = {t: i for i, t in enumerate(targets)}
    cols = {t: i for i, t in enumerate(ids)}
    out = np.full((len(rows), len(cols)), np.inf)

    def walk(node):
        if isinstance(node, int):
            if node in rows:
                out[rows[node], cols[node]] = 0
            return {node}
        age, kids = node
        sets = [walk(k) for k in kids]
        group = set.union(*sets)
        for side in sets:
            left = side & rows.keys()
            if not left:
                continue
            other = group - side
            if other:
                ix = np.ix_([rows[t] for t in left], [cols[t] for t in other])
                out[ix] = np.minimum(out[ix], age)
        return group

    walk(tree)
    assert np.isfinite(out).all()
    return ids, out


def asset(name):
    with gzip.open(SOURCE / name, "rt") as f:
        return f.read()


def load():
    cross = json.loads(asset("tips.json.gz"))
    tree = {b: read_tree(asset(b + ".nwk.gz"), cross[b]) for b in BLOCKS}
    back = tree.pop("backbone")
    # Replace only pure, complete sets of anchors in the backbone.
    bridge = tips(back)
    anchors = {b: bridge & tips(part) for b, part in tree.items()}
    for b, aa in anchors.items():
        assert len(aa) >= 3, b
    grafts = []

    def graft(node, parent=float("inf")):
        if isinstance(node, int):
            return node
        here = tips(node)
        for b, aa in anchors.items():
            if here == aa:
                assert tree[b][0] <= parent + 0.0001, b
                grafts.append(b)
                return tree[b]
        return node[0], [graft(c, node[0]) for c in node[1]]

    joined = graft(back)
    assert sorted(grafts) == sorted(tree), grafts
    return joined
