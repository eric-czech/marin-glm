"""Joint, evidence-aware ID/OD planning against the private verified TimeTree.

Search ordered pairs and radius choices *within* each clade, refreshing the
other clades' exclusions between rounds. This is a heuristic across clades.
"""

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import cache, cached_property

import numpy as np
import project
from annotations import clock


# Matched, published task slices. Also run a sensitivity search without them.
def published(db):
    roles = {}
    for t, role in db.execute(
        "select species_ncbi_taxid,distribution from evaluation_selections"
    ):
        if roles.setdefault(t, role) != role:
            raise ValueError("Conflicting published roles")
    return roles


# Preserve the only broadly usable mammal and fungal T1 small-RNA inventories,
# the only bacterial T1 rRNA reference and the largest T1 plant enhancer donor.
RETAIN = {9606, 4896, 562, 4530}


def similar(x, y):
    return abs(x - y) <= 5 or max(x, y) <= 1.5 * min(x, y)


def gap(x, y):
    return abs(math.log1p(x) - math.log1p(y))


@dataclass(frozen=True)
class Choice:
    t: int
    r: int
    held: frozenset

    @property
    def extra(self):
        return self.held - {self.t}


def panel_cache(method):
    # Distance arrays belong to one analysis, never to the global function.
    return cached_property(lambda self: cache(method.__get__(self)))


class Panel:
    def __init__(self, db, tree):
        self.s = {s["ncbi_taxid"]: dict(s) for s in db.execute("select * from species")}
        self.ctx = {t: json.loads(s["context"] or "{}") for t, s in self.s.items()}
        self.review = {t for t, s in self.s.items() if s["reviewed"]}
        self.at = project.config(db, "atlas")
        self.features = self.at["features"]
        self.tax = project.taxonomy(db)
        self.placed = clock.tips(tree)
        # G is the original broad screen. Explicitly reviewed genome additions
        # with a recorded reference accession also count, even if now undated.
        self.screen = {
            t
            for t, s in self.s.items()
            if self.clade(t) in self.at["decisions"]
            and ("G" in s["evidence"] or self.ctx[t].get("acc"))
        }
        self.pool = self.screen & self.placed
        self.tier = defaultdict(dict)
        self.substantial = defaultdict(dict)
        self.methods = defaultdict(lambda: defaultdict(set))
        self.support_sources = defaultdict(set)
        self.cover = defaultdict(set)
        self.reference_cds = set()
        for (
            t,
            f,
            v,
            w,
            n,
            provider,
            assembly,
        ) in db.execute("""select e.ncbi_taxid,feature_id,tier_id,
                  through_windows,through_contexts,provider_id,assembly_id
                  from annotation_evidence e join releases r on e.release_id=r.id
                  where tier_id<=3 order by tier_id"""):
            self.cover[t].add(f)
            if not assembly or not w:
                continue
            self.tier[t].setdefault(f, v)
            if v <= 2 and f == "cds" and provider not in ("Carbon-A", "TOGA"):
                self.reference_cds.add(t)
            if w >= 100 and (n or 0) >= 10:
                self.substantial[t].setdefault(f, v)
                if v <= 2:
                    # Common provider is a preference, never a tier upgrade.
                    self.methods[t][f].add(provider)
                    if provider not in ("Carbon-A", "TOGA"):
                        for level in range(v, 3):
                            self.support_sources[t, f, level].add(provider)
        self.donors = {
            (f, k): {t for t in self.pool & self.review if self.tier[t].get(f, 4) <= k}
            for f in self.features
            for k in (1, 2, 3)
        }
        self.donors["Genome", 0] = self.pool
        self.targets = sorted(self.placed & self.review)
        self.cols, self.dist = clock.distances(tree, self.targets)
        self.rows = {t: i for i, t in enumerate(self.targets)}
        self.col = {t: i for i, t in enumerate(self.cols)}
        self.tree = tree
        self.candidates = defaultdict(list)
        for t in sorted(self.donors["cds", 2]):
            self.candidates[self.clade(t)].append(t)

    def clade(self, t):
        return self.s[t]["clade_id"]

    def branch(self, t):
        return self.tax["clades"][self.clade(t)]["branch"]

    def lineage(self, t):
        b = self.branch(t)
        path = [*self.tax["branches"][b]["ancestors"], b]
        return tuple(path[:2] if path[0] == "eukaryotes" else path[:1])

    def d(self, t, q):
        return float(self.dist[self.rows[t], self.col[q]])

    def extend(self, held):
        extra = sorted(set(held) - self.rows.keys())
        if extra:
            ids, d = clock.distances(self.tree, extra)
            assert self.cols == ids
            self.dist = np.concatenate((self.dist, d))
            self.targets += extra
            self.rows = {t: i for i, t in enumerate(self.targets)}

    @panel_cache
    def option(self, t, r):
        held = frozenset(
            [t] + [self.cols[j] for j in np.flatnonzero(self.dist[self.rows[t]] < r)]
        )
        return Choice(t, r, held)

    @panel_cache
    def ordering(self, f, k):
        ids = sorted(
            self.donors[f, k],
            key=lambda q: (
                self.tier[q].get(f, 4),
                self.substantial[q].get(f, 4),
                not self.ctx[q].get("ref"),
                q not in self.review,
                q,
            ),
        )
        return np.array(ids), np.array([self.col[q] for q in ids], dtype=int)

    @panel_cache
    def nearest(self, t, f, k):
        ids, j = self.ordering(f, k)
        return ids[np.argsort(self.dist[self.rows[t], j], kind="stable")]

    def first(self, t, f, k, blocked):
        q = next((int(x) for x in self.nearest(t, f, k) if x not in blocked), None)
        return None if q is None else self.d(t, q)

    @panel_cache
    def classes(self, t, k, spread=False):
        return frozenset(
            f
            for f, v in (self.substantial if spread else self.tier)[t].items()
            if v <= k
        )

    @panel_cache
    def quality(self, t, f):
        v = self.tier[t].get(f, 4)
        if v > 2:
            return 0
        # Tiny T1 counts must not dominate a well-supported T2 reference.
        spread = self.substantial[t].get(f, 4)
        return (1.0 if spread == 1 else 0.60 if spread == 2 else 0.27) + (
            0.13 if v == 1 else 0
        )

    @panel_cache
    def common(self, i, o):
        common = sorted((self.classes(i, 2) & self.classes(o, 2)) - {"silencer"})
        parts = []
        for f in common:
            reg = f in ("promoter", "enhancer")
            same = bool(self.support_sources[i, f, 2] & self.support_sources[o, f, 2])
            weight = (
                2.05
                if reg and same
                else 1.55
                if reg
                else 1
                if f in ("cds", "intron")
                else 0.72
            )
            parts.append(
                (
                    f,
                    min(self.quality(i, f), self.quality(o, f)) * weight,
                    0.12 if same else 0,
                )
            )
        return parts

    def rank(self, c, other, anchors):
        required = {role: t for t, role in anchors.items() if self.clade(t) == c}
        keys = [(f, k) for f in self.features for k in (1, 2)] + [("Genome", 0)]
        own = {q for q in self.candidates[c] if q not in other}
        # A radius can straddle a project clade. Reserve globally.
        options = defaultdict(list)
        for role in ("ID", "OD"):
            for t in sorted(own):
                if t not in self.reference_cds:
                    continue
                if required.get(role, t) != t or anchors.get(t, role) != role:
                    continue
                seen = set()
                for r in (0, 5, 10) if role == "ID" else (10, 5):
                    a = self.option(t, r)
                    if role == "OD" and r == 5:
                        # Relax only for material genome/label losses. Keep
                        # a real buffer even with the narrower radius.
                        delta = self.option(t, 10).held - a.held
                        if not a.extra & self.pool or (
                            len(delta & self.pool) < 5
                            and len(delta & self.donors["cds", 2]) < 3
                        ):
                            continue
                    if (
                        a.held in seen
                        or not a.held.isdisjoint(other | RETAIN)
                        or a.extra & anchors.keys()
                    ):
                        continue
                    seen.add(a.held)
                    options[role].append(a)

        @cache
        def base(a, f, k):
            t = a.t
            choices = self.nearest(t, f, k)
            blocked = other | a.held
            for q in choices:
                if q not in blocked:
                    return int(q), self.d(t, q)
            return None, None

        def distance(a, b, f, k):
            q, d = base(a, f, k)
            if q not in b.held:
                return d
            return self.first(a.t, f, k, other | a.held | b.held)

        @cache
        def costs(a):
            return (
                0.035 * len(a.extra)
                + 0.07 * len(a.extra & self.review)
                + 0.12 * sum(bool(self.classes(t, 1, True)) for t in a.extra)
                + 0.22 * sum(bool(self.ctx[t].get("ref")) for t in a.extra)
                + 0.48 * len(a.extra & own) / max(1, len(own) - 2)
            )

        # Penalize exhausting a local feature pool, even when both selected
        # species have good labels. Check global scarce donors independently.
        local = {(f, k): self.donors[f, k] & own for f, k in keys}
        critical = [
            v - other for v in self.donors.values() if v and len(v - other) < 30
        ]
        best = None
        for a in options["ID"]:
            for b in options["OD"]:
                i, o = a.t, b.t
                if not a.held.isdisjoint(b.held):
                    continue
                removed = a.held | b.held
                if not own - removed or any(v <= removed for v in critical):
                    continue
                g = distance(a, b, "Genome", 0)
                h = distance(b, a, "Genome", 0)
                # Avoid using a very close cousin of a final species to tune.
                closer = self.d(i, o) + 0.00001 < min(g, h)
                # Only the sparse residual eukaryote clade needs a sister
                # pair to match gaps with broad, non-model-only references.
                if closer and c != "other-eukaryotes":
                    continue
                shared = self.common(i, o)
                mass = sum(w for _, w, _ in shared)
                score = mass - 0.8 * closer
                for k, bonus in ((1, 2.2), (2, 1.8)):
                    if (self.classes(i, k, True) & self.classes(o, k, True)) - {
                        "silencer"
                    }:
                        score += bonus
                # Per-species breadth and well-studied references are secondary.
                for t in (i, o):
                    score += 0.14 * sum(
                        self.quality(t, f)
                        for f in sorted(self.classes(t, 2) - {"silencer"})
                    )
                    score += 0.22 * bool(self.ctx[t].get("ref"))
                    if self.methods[t]["cds"] <= {"Carbon-A", "TOGA"}:
                        score -= 0.64
                # Prefer paired gaps even at long distances. A weak tilt toward
                # shorter gaps keeps giant divergences from dominating ties.
                gm = similar(g, h)
                score += (
                    0.90 * gm
                    - 0.48 * min(gap(g, h), 3)
                    - 0.12 * math.log1p(max(g, h) / 20)
                )
                matched = 0
                for f, w, same in shared:
                    score += w * same
                    for k in (1, 2):
                        x, y = distance(a, b, f, k), distance(b, a, f, k)
                        if x is None or y is None:
                            continue
                        z = 0.35 if k == 1 else 0.65
                        matched += (
                            w
                            * z
                            * (
                                similar(x, y) * (1 + 0.35 * gm)
                                - 0.35 * min(3, gap(x, y))
                            )
                        )
                        if local[f, k] and local[f, k] <= removed:
                            score -= z * 0.21 * w
                score += 1.25 * matched / mass
                widened = bool(b.extra & self.pool)
                score += (
                    1.62 * widened
                    - 0.72 * (b.r == 5)
                    - 0.14 * (a.r > 0)
                    - costs(a)
                    - costs(b)
                )
                # Prefer a familiar OD species when symmetric. Stable TaxIDs
                # break ties. No previous selection is a scoring term.
                key = (
                    round(score, 7),
                    gm,
                    widened,
                    -len(removed),
                    bool(self.ctx[o].get("ref")),
                    -i,
                    -o,
                )
                if best is None or key > best[0]:
                    best = key, (a, b)
        if not best:
            raise ValueError("No feasible pair in " + c)
        return best[1]

    def select(self, anchors):
        plan = {}
        order = sorted(self.at["decisions"], key=lambda c: (len(self.candidates[c]), c))
        for step in range(12):
            changed = 0
            for c in order:
                other = set().union(
                    *(a.held for k, p in plan.items() if k != c for a in p)
                )
                pair = self.rank(c, other, anchors)
                changed += pair != plan.get(c)
                plan[c] = pair
            print("round", step + 1, changed, "changes", flush=True)
            if not changed:
                return plan
        raise ValueError("Pair selection did not converge")


def export(plan):
    return {c: [(a.t, a.r) for a in pair] for c, pair in plan.items()}


def restore(panel, raw):
    return {c: tuple(panel.option(*v) for v in pair) for c, pair in raw.items()}


if __name__ == "__main__":
    db = project.connect()
    p = Panel(db, clock.load())
    for key, pins in [("selected", published(db)), ("sensitivity", {})]:
        plan = p.select(pins)
        (clock.LOCAL / (key + ".json")).write_text(project.compact(export(plan)))
