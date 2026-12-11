"""Choose whole-species evaluation pairs, independently of any previous selection.

TimeTree data remain local. Each candidate and admissible radius is compared
with every opposite-side option in the taxon. Revisit taxa against the
species already reserved. This is a heuristic, not a global optimum.
"""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import math
import numpy as np

import project
from annotations import clock


def similar(a, b):
    return abs(a - b) <= 5 or max(a, b) <= 1.5 * min(a, b)


@dataclass(frozen=True)
class Choice:
    t: int
    r: int
    held: frozenset

    @property
    def extra(self):
        return self.held - {self.t}


class Neighbors:
    """Each subtree is a contiguous range in depth-first tip order.

    An ancestor's age is a candidate distance only if its range contains
    a qualifying, unblocked tip. Searching from youngest to oldest also
    handles species with multiple tips, without a species-squared matrix.
    """

    def __init__(self, tree, primary):
        self.leaves = []
        self.paths = defaultdict(set)

        def visit(node):
            if isinstance(node, int):
                if node in primary:
                    self.leaves.append(node)
                return
            age, kids = node
            left = len(self.leaves)
            for child in kids:
                visit(child)
            right = len(self.leaves)
            if right > left + 1:
                fork = (age, left, right)
                for t in self.leaves[left:right]:
                    self.paths[t].add(fork)

        visit(tree)
        self.paths = {t: sorted(v) for t, v in self.paths.items()}
        self.pos = defaultdict(list)
        for i, t in enumerate(self.leaves):
            self.pos[t].append(i)

    def distance(self, t, q):
        if t == q:
            return 0
        return next(age for age, l, r in self.paths[t] if any(l <= i < r for i in self.pos[q]))

    def nearby(self, t, radius):
        held = {t}
        for age, l, r in self.paths[t]:
            if age >= radius:
                break
            held.update(self.leaves[l:r])
        return frozenset(held)

    def eligible(self, ids):
        return [i for i, t in enumerate(self.leaves) if t in ids]

    def nearest(self, t, eligible, blocked):
        for age, l, r in self.paths[t]:
            i = bisect_left(eligible, l)
            while i < len(eligible) and eligible[i] < r:
                q = self.leaves[eligible[i]]
                if t != q and q not in blocked:
                    return q, age
                i += 1
        return None, None


class Panel:
    def __init__(self, db, tree):
        self.s = {r["ncbi_taxid"]: dict(r) for r in db.execute("SELECT * FROM primary_species")}
        self.features = project.config(db, "atlas")["features"]
        self.index = Neighbors(tree, self.s)
        self.placed = set(self.index.paths)
        self.labeled = {t for t, v in self.s.items() if v["has_annotations"]}
        self.evaluated = {t for t, v in self.s.items() if v["has_evaluations"]}
        # A genome represented in a pooled distance benchmark is useful
        # context, but rarely yields a species-specific performance estimate.
        self.eval_bonus = {}
        notes = project.config(db, "planning_task_notes")
        for t, task, basis in db.execute("""select species_ncbi_taxid,task_id,
                json_extract(metadata_json,'$.basis') from task_targets
                where species_ncbi_taxid is not null"""):
            sample = notes.get(task, {}).get("testSlices", {}).get(str(t))
            value = 0.34
            if basis == "identified pooled task member":
                value = 0.04
            elif sample:
                value = 0.10 if sample["positive"] and sample["negative"] else 0.02
            self.eval_bonus[t] = max(self.eval_bonus.get(t, 0), value)
        self.support = defaultdict(dict)
        self.providers = defaultdict(set)
        self.quality = defaultdict(dict)
        self.robust = defaultdict(set)
        self.available = defaultdict(set)
        self.broad = defaultdict(set)
        for t, f, k, w, n, p in db.execute("""select e.ncbi_taxid, feature_id, tier_id,
           through_windows, through_contexts, provider_id from annotation_evidence e
           join releases r on e.release_id=r.id where tier_id<=2 and through_windows>0"""):
            if t not in self.placed:
                continue
            self.support[t][f] = min(k, self.support[t].get(f, 3))
            spread = (min(w / 100, 1) + min((n or 0) / 10, 1)) / 2
            strength = (1.55 if k == 1 else 1) * (0.5 + 0.5 * spread)
            self.quality[t][f] = max(strength, self.quality[t].get(f, 0))
            self.providers[t, f].add(p)
            for j in range(k, 3):
                self.available[f, j].add(t)
                if w >= 100:
                    self.robust[t].add((f, j))
                if spread == 1:
                    self.broad[t].add((f, j))
        self.members = defaultdict(set)
        self.candidates = defaultdict(list)
        # Stable under input reordering. Equal scores need not favor older TaxIDs for ID.
        for t in sorted(self.s, key=lambda t: hashlib.sha256(str(t).encode()).digest()):
            c = self.s[t]["taxon_id"]
            self.members[c].add(t)
            if t in self.support:
                self.candidates[c].append(t)
        self.available["any", 3] = self.labeled & self.placed
        self.indices = {key: self.index.eligible(v) for key, v in self.available.items()}
        self.choices = {}
        self.weight = {}
        for f in self.features:
            frac = len(self.available[f, 2]) / max(1, len(self.support))
            self.weight[f] = 1 + min(0.25, 0.10 * math.log(1 / max(frac, 0.001)))
        self.weight["silencer"] = 1
        # Avoid consuming one of the last well-supported examples of a class.
        self.scarce = defaultdict(float)
        for (f, k), ids in self.available.items():
            if f == "any" or f == "silencer":
                continue
            substantial = {t for t in ids if (f, k) in self.broad[t]}
            for q in substantial:
                self.scarce[q] += min(0.75, 1.1 / len(substantial))

    def option(self, t, r):
        if (t, r) not in self.choices:
            self.choices[t, r] = Choice(t, r, self.index.nearby(t, r))
        return self.choices[t, r]

    def first(self, t, held, field=("any", 3)):
        return self.index.nearest(t, self.indices.get(field, []), held)

    def rank(self, c, other, pins):
        options = [[], []]
        for role, radii, choices in zip(("ID", "OD"), ((0, 5, 10), (10, 5)), options):
            required = pins.get(c, {}).get(role)
            for t in self.candidates[c]:
                if required and required != t:
                    continue
                uniq = set()
                for r in radii:
                    a = self.option(t, r)
                    if a.held in uniq or a.held & other:
                        continue
                    uniq.add(a.held)
                    choices.append(a)
        ia, oa = options
        if not ia or not oa:
            return
        # Only allocate pairwise arrays for the current taxon.
        shape = len(ia), len(oa)
        who = [defaultdict(set), defaultdict(set)]
        for choices, index in zip(options, who):
            for i, a in enumerate(choices):
                for q in a.held:
                    index[q].add(i)
        valid = np.ones(shape, dtype=bool)
        for q in who[0].keys() & who[1].keys():
            valid[np.ix_(list(who[0][q]), list(who[1][q]))] = False

        def values(fn):
            return np.array([fn(a) for a in ia])[:, None], np.array([fn(a) for a in oa])[None, :]

        def gaps(key):
            # Usually the opposite radius has no effect. Recompute every
            # affected pair exactly when it removes the closest reference.
            out = []
            elig = self.indices.get(key, [])
            live = [i for i in elig if self.index.leaves[i] not in other]
            for side, choices in enumerate(options):
                peers = options[1 - side]
                arr = np.full((len(choices), len(peers)), np.nan, dtype=float)
                for i, a in enumerate(choices):
                    if key[0] != "any" and self.support[a.t].get(key[0], 3) > key[1]:
                        continue
                    q, age = self.index.nearest(a.t, live, a.held)
                    if q is None:
                        continue
                    arr[i, :] = age
                    for j in who[1 - side].get(q, ()):
                        if not (valid[j, i] if side else valid[i, j]):
                            continue
                        _, v = self.index.nearest(a.t, live, a.held | peers[j].held)
                        arr[i, j] = v if v is not None else np.nan
                out.append(arr.T if side else arr)
            x, y = out
            match = (abs(x - y) <= 5) | (np.maximum(x, y) <= 1.5 * np.minimum(x, y))
            penalty = np.minimum(abs(np.log1p(x) - np.log1p(y)), 3)
            return x, y, match, penalty

        x, y, match, penalty = gaps(("any", 3))
        valid &= np.isfinite(x + y)
        score = 1.5 * match - 0.55 * penalty - 0.12 * np.log1p(np.maximum(x, y) / 20)
        # If the ID and OD species are each other's close relatives, tuning
        # on ID can erode the independence of the final test.
        for i, a in enumerate(ia):
            if not np.any(valid[i]):
                continue
            limit = np.nanmax(x[i, valid[i]])
            for t in self.index.nearby(a.t, limit):
                for j in who[1].get(t, ()):
                    if t == oa[j].t and valid[i, j] and self.index.distance(a.t, t) < min(x[i, j], y[i, j]):
                        score[i, j] -= 3

        def cost(a):
            return (
                0.05 * len(a.extra)
                + 0.04 * len(a.extra & self.labeled)
                + 0.10 * len(a.extra & self.evaluated)
                + sum(self.scarce[q] for q in a.held)
            )

        def benefit(a):
            return self.eval_bonus.get(a.t, 0) + 0.12 * sum(self.quality[a.t].values()) - cost(a)

        i, o = values(benefit)
        score += i + o
        # Favor OD reservations that actually increase distance. A 5 Myr
        # radius is worthwhile only if it improves the overall tradeoff.
        base = np.empty(shape)
        for j, b in enumerate(oa):
            q, age = self.first(b.t, other)
            base[:, j] = age
            for i in who[0].get(q, ()):
                if valid[i, j]:
                    base[i, j] = self.first(b.t, other | ia[i].held)[1]
        _, r = values(lambda a: a.r)
        _, extra = values(lambda a: bool(a.extra & self.labeled))
        ir, _ = values(lambda a: a.r)
        score += 1.25 * ((y > base) & extra) - 0.68 * (r == 5) - 0.12 * (ir > 0)
        mass = np.zeros(shape)
        alignment = np.zeros(shape)
        robust = {k: np.zeros(shape, dtype=bool) for k in (1, 2)}
        for f in self.features:
            left, right = values(lambda a: self.quality[a.t].get(f, 0))
            if not left.any() or not right.any():
                continue
            # The weaker side limits the value of a shared class.
            w = self.weight[f] * np.minimum(left, right)
            mass += w
            same = np.zeros(shape, dtype=bool)
            ps = {p for t in self.candidates[c] for p in self.providers.get((t, f), ())}
            for provider in ps:
                l, r = values(lambda a: provider in self.providers.get((a.t, f), ()))
                same |= l & r
            score += w * (1 + 0.10 * same)
            for k, weight in ((1, 0.35), (2, 0.65)):
                if sum(self.support[t].get(f, 3) <= k for t in self.candidates[c]) < 2:
                    continue
                l, r = values(lambda a: (f, k) in self.robust[a.t])
                robust[k] |= l & r
                _, _, close, delta = gaps((f, k))
                alignment += w * weight * np.nan_to_num(close - 0.25 * delta)
        score += 1.5 * robust[1] + 2 * robust[2]
        valid &= mass > 0
        if not valid.any():
            return
        score += 1.25 * alignment / np.maximum(mass, 0.01)
        score[~valid] = -np.inf
        best = np.unravel_index(np.argmax(score.round(7)), shape)
        return (ia[best[0]], oa[best[1]]), float(score[best])

    def select(self, pins=None):
        plan = {}
        order = sorted(self.members, key=lambda c: (len(self.candidates[c]), c))
        seen = set()
        for step in range(12):
            changed = 0
            for c in order:
                if len(self.candidates[c]) < 2:
                    continue
                other = set().union(*(a.held for k, p in plan.items() if k != c for a in p))
                best = self.rank(c, other, pins or {})
                if best:
                    pair, _ = best
                    changed += plan.get(c) != pair
                    plan[c] = pair
            print("round", step + 1, "changes", changed, flush=True)
            if not changed:
                return plan
            key = tuple(plan.items())
            if key in seen:
                raise ValueError("Pair selection cycled")
            seen.add(key)
        raise ValueError("Pair selection did not converge")


def export(plan):
    return {k: [(v.t, v.r) for v in pair] for k, pair in plan.items()}


def restore(panel, raw):
    """Rejoin saved evaluation pairs by their species' current taxon."""
    plan = {}
    for key, pair in raw.items():
        if len(pair) != 2:
            raise ValueError(f"Expected an ID and OD species for {key}")
        taxa = {panel.s[t]["taxon_id"] for t, _ in pair}
        if len(taxa) != 1:
            raise ValueError(f"Saved pair for {key} spans more than one taxon")
        taxon, = taxa
        if taxon in plan:
            raise ValueError(f"Multiple saved pairs for {taxon}")
        plan[taxon] = tuple(panel.option(t, radius) for t, radius in pair)
    return plan


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db")
    parser.add_argument("--pins", type=project.Path)
    args = parser.parse_args()
    p = Panel(project.connect(args.db), clock.load())
    pins = project.load(args.pins) if args.pins else {}
    if unknown := pins.keys() - p.members.keys():
        raise ValueError(f"Unknown taxa in pinned selections: {sorted(unknown)}")
    plan = p.select(pins)
    project.write(clock.LOCAL / "selected.json", export(plan))
