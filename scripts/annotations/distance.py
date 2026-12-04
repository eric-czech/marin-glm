"""Project the fixed holdout plan onto the verified, private TimeTree screen.

Ages never enter the snapshot. Selected features, donor identities and gap
comparisons are public. Recompute whenever the candidate pools change.
"""

import hashlib
import json
from collections import Counter

import project
from annotations import clock
from annotations.selection import Panel, gap, similar

MODES = {0: "Genome", 1: "T1", 2: "T12", 3: "T123"}


def ownership(plan):
    held = {}
    for c, pair in plan.items():
        for role, a in zip(("ID", "OD"), pair):
            for t in sorted(a.held):
                if t in held:
                    raise ValueError(("Overlapping reservations", c, t))
                held[t] = (role, a)
    return held


def supplements(p, plan, held):
    """A spread-qualified gain for this side, also supported on the other side.

    Evaluate distances for the relative itself under BOTH head policies.
    No new radius, donor removals or role switches. Prefer fewer additions.
    """
    extras = {}
    for pair in plan.values():
        for j, a in enumerate(pair):
            peer = pair[1 - j].t
            candidates = {}
            for q in sorted(a.extra & p.review & p.pool):
                if p.clade(q) != p.clade(a.t) or not p.option(q, a.r).held <= a.held:
                    continue
                if not similar(*(p.first(t, "Genome", 0, held) for t in (q, peer))):
                    continue
                gains = {}
                for k in (1, 2):
                    for f in sorted(
                        p.classes(q, k, True)
                        & p.classes(peer, k, True) - p.classes(a.t, k, True)
                    ):
                        if (
                            not p.support_sources[q, f, k]
                            & p.support_sources[peer, f, k]
                        ):
                            continue
                        if not all(
                            similar(*(p.first(t, f, z, held) for t in (q, peer)))
                            for z in (1, 2)
                        ):
                            continue
                        gains.setdefault(f, k)
                if gains:
                    candidates[q] = gains
            while candidates:
                q = min(
                    candidates,
                    key=lambda t: (-sum(3 - k for k in candidates[t].values()), t),
                )
                extras[q] = candidates.pop(q)
                for t in list(candidates):
                    for f, k in extras[q].items():
                        if candidates[t].get(f, 0) >= k:
                            del candidates[t][f]
                    if not candidates[t]:
                        del candidates[t]
    return extras


def compute(p, plan):
    held = ownership(plan)
    p.extend(held)
    extras = supplements(p, plan, held)
    ages = {}
    records = {}
    refs = {q for q in p.pool - held.keys() if p.ctx[q].get("ref")}
    for t, (role, a) in held.items():
        ages[t] = {}
        near = records[t] = {}
        for f in ["Genome", *sorted(p.cover[t])]:
            near[f] = []
            ages[t][f] = {}
            for k in [0] if f == "Genome" else [1, 2, 3]:
                mode = MODES[k]
                link = {"k": mode}
                before = a.extra - {t}
                found = {}
                for q in p.nearest(t, f, k):
                    q = int(q)
                    if q not in held:
                        found.setdefault("donor", q)
                        found.setdefault("before", q)
                    elif q in before:
                        found.setdefault("before", q)
                    if q in refs:
                        found.setdefault("reference", q)
                    if len(found) == 3:
                        break
                link.update(found)
                ds = [
                    p.d(t, found[key]) if key in found else None
                    for key in ("donor", "before", "reference")
                ]
                link["widened"] = ds[0] is not None and ds[0] > ds[1] + 0.0001
                ages[t][f][mode] = ds
                if k == 2:
                    orig = ages[t][f]["T1"][0]
                    if orig is not None and ds[0] + 0.0001 < orig:
                        link["closer"] = True
                near[f].append(link)

    dev = [pair[0].t for pair in plan.values()]
    genome = lambda q: ages[q]["Genome"]["Genome"][0]
    for t, (role, a) in held.items():
        if role != "OD":
            continue
        g = genome(t)
        controls = [q for q in dev if p.lineage(t) == p.lineage(q)]
        if controls:
            i = min(
                controls,
                key=lambda q: (
                    not similar(g, genome(q)),
                    p.clade(t) != p.clade(q),
                    p.branch(t) != p.branch(q),
                    gap(g, genome(q)),
                    q,
                ),
            )
            records[t]["Genome"][0].update(id=i, matched=similar(g, genome(i)))
        for f in sorted(p.cover[t]):
            for link in records[t][f]:
                k = link["k"]
                for v in (1, 2):
                    if f not in p.classes(t, v) or "donor" not in link:
                        continue
                    x = ages[t][f][k][0]
                    opts = []
                    extra = [
                        q
                        for q, z in extras.items()
                        if held[q][0] == "ID"
                        and z.get(f, 4) <= v
                        and p.lineage(t) == p.lineage(q)
                    ]
                    for i in controls + extra:
                        if f not in p.classes(i, v):
                            continue
                        y = ages[i][f][k][0]
                        if y is None:
                            continue
                        gg = genome(i)
                        opts.append(
                            (
                                not similar(x, y),
                                not similar(g, gg),
                                p.clade(t) != p.clade(i),
                                f not in p.classes(i, v, True),
                                p.tier[t][f] != p.tier[i][f],
                                not bool(
                                    p.support_sources[i, f, v]
                                    & p.support_sources[t, f, v]
                                ),
                                p.branch(t) != p.branch(i),
                                gap(x, y) + gap(g, gg),
                                i,
                            )
                        )
                    if opts:
                        miss, gm, *_, pick = min(opts)
                        link.setdefault("peers", {})[MODES[v]] = {
                            "id": pick,
                            "matched": not miss,
                            "genomeMatched": not gm,
                        }
    return held, extras, ages, records


def age_key(ages):
    return hashlib.sha256(project.compact(ages).encode()).hexdigest()


def write_local(ages):
    (clock.LOCAL / "annotation-ages.js").write_text(
        f"window.annotationAges={project.compact(ages)};\nwindow.annotationAgeKey='{age_key(ages)}';\n"
    )


def install(db, p, plan, date):
    held, extras, ages, records = compute(p, plan)
    keep = p.pool - held.keys()
    conf = p.at
    screened = Counter(map(p.clade, p.screen))
    dated = Counter(map(p.clade, p.pool))
    conf.update(
        date=date,
        screen=len(p.screen),
        placed=len(p.placed),
        dated=len(p.pool),
        labelPool=len(keep & p.review),
        labelUnplaced=[],
        clock="TimeTree 6",
        ageKey=age_key(ages),
    )
    for c, (a, b) in plan.items():
        d = conf["decisions"][c]
        d.update(
            ID=a.t,
            OD=b.t,
            screen=screened[c],
            dated=dated[c],
            coding=sum(p.clade(t) == c for t in keep & p.donors["cds", 2]),
            genomeMatched=similar(
                *(ages[t]["Genome"]["Genome"][0] for t in (a.t, b.t))
            ),
            featureMatch={
                k: sorted(
                    f
                    for f in p.classes(a.t, 2) & p.classes(b.t, 2)
                    if all(ages[t][f][k][0] is not None for t in (a.t, b.t))
                    and similar(*(ages[t][f][k][0] for t in (a.t, b.t)))
                )
                for k in ("T1", "T12")
            },
            common=[
                len(p.classes(a.t, k, True) & p.classes(b.t, k, True)) for k in (1, 2)
            ],
            spared=len((p.option(b.t, 10).held - b.held) & keep),
        )
    db.execute("delete from holdouts")
    for t, (role, a) in held.items():
        wider = records[a.t]["Genome"][0]["widened"]
        db.execute(
            "insert into holdouts values(?,?,?,?,?,?,?)",
            (t, a.t, "v2", role, a.r, int(wider), project.compact(extras.get(t, {}))),
        )
    for t, s in p.ctx.items():
        for k in ("near", "buffer", "screenOnly"):
            s.pop(k, None)
        s["placed"] = t in p.placed
        s["genome"] = t in p.pool
        if t in held:
            s["near"] = records[t]
            a = held[t][1]
            if a.t == t:
                s["buffer"] = sorted(a.extra)
            if t not in p.review:
                s["screenOnly"] = True
        db.execute(
            "update species set context=? where ncbi_taxid=?", (project.compact(s), t)
        )
    db.execute(
        "update detail_settings set value=? where key='atlas'", (project.compact(conf),)
    )
    return ages


def compare(db, added, *, date):
    """Refresh labels under a fixed policy. New reservations require adjudication."""
    p = Panel(db, clock.load())
    prior = {
        t: (owner, role, r)
        for t, owner, role, r in db.execute(
            "select ncbi_taxid,focal_ncbi_taxid,role,radius_myr from holdouts"
        )
    }
    plan = {
        c: tuple(p.option(d[role], prior[d[role]][2]) for role in ("ID", "OD"))
        for c, d in p.at["decisions"].items()
    }
    planned = ownership(plan)
    if prior != {t: (a.t, role, a.r) for t, (role, a) in planned.items()}:
        raise ValueError("Review changed reservations before refreshing the snapshot")
    prev = {
        t: json.loads(f)
        for t, f in db.execute(
            "select ncbi_taxid,supplemental_features from holdouts where supplemental_features<>'{}'"
        )
    }
    if supplements(p, plan, planned) != prev:
        raise ValueError("Review changed supplemental features")
    return install(db, p, plan, date)
