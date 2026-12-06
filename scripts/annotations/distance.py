"""Apply the species policy. Public comparisons contain identities and matches.
TimeTree ages remain in the project-local directory.
"""

import hashlib
from collections import Counter

import project
from annotations import clock
from annotations.selection import Panel, similar, restore


def ownership(plan):
    held = {}
    for pair in plan.values():
        for role, a in zip(("ID", "OD"), pair):
            for t in a.held:
                if t in held:
                    raise ValueError(f"Overlapping radii: {t}")
                held[t] = (role, a)
    return held


def extras(p, plan, held):
    """Select a whole species only if it adds substantial paired support.
    Never extend the set of reserved species or acquire a second evaluation role.
    """
    out = set()
    for c, pair in plan.items():
        for j, a in enumerate(pair):
            peer = pair[1 - j].t
            need = p.broad[peer] - p.broad[a.t]
            options = {}
            for q in a.extra:
                if p.s[q]["clade_id"] != c or not p.option(q, a.r).held <= a.held:
                    continue
                if not similar(p.first(q, held)[1], p.first(peer, held)[1]):
                    continue
                adds = p.broad[q] & need
                if adds:
                    options[q] = adds
            while options and need:
                q = max(options, key=lambda q: (len(need & options[q]), q in p.evaluated, -q))
                gain = need & options.pop(q)
                if not gain:
                    break
                out.add(q)
                need -= gain
    return out


def install(db, p, plan, date):
    held = ownership(plan)
    extra = extras(p, plan, held)
    tasks = dict(
        db.execute("""select species_ncbi_taxid,count(distinct task_id)
          from task_targets where species_ncbi_taxid is not null group by species_ncbi_taxid""")
    )
    decisions = {}
    ages = {}
    ctx = {t: {} for t in held}
    for t in tasks:
        ctx.setdefault(t, {}).update(ref=True, tasks=tasks[t])
    comparison = Counter()
    for c in sorted(p.members):
        if c not in plan:
            reason = (
                "No species with a verified TimeTree match."
                if not p.members[c] & p.placed
                else "Fewer than two dated species with counted T1 or T2 windows."
                if len(p.candidates[c]) < 2
                else "No pair with nonoverlapping reservations and a shared T1 or T2 feature."
            )
            decisions[c] = {"reason": reason}
            continue
        pair = plan[c]
        decisions[c] = {"ID": pair[0].t, "OD": pair[1].t}
        for j, a in enumerate(pair):
            peer = pair[1 - j].t
            for t in sorted({a.t} | (a.extra & extra)):
                nearest, age = p.first(t, held)
                _, other = p.first(peer, held)
                _, before = p.first(t, held.keys() - (a.held - {t}))
                assert nearest and nearest not in held
                ages[t] = age
                ctx[t].update(
                    nearest=nearest, peer=peer, similar=bool(similar(age, other)), widened=age > before
                )
        i, o = pair[0].t, pair[1].t
        comparison["matched"] += ctx[o]["similar"]
        comparison["widened"] += ctx[o]["widened"]
        comparison["close_pair"] += p.index.distance(i, o) < min(ages[i], ages[o])
        for tier in (1, 2):
            both = {
                f for f in p.features if p.support[i].get(f, 3) <= tier and p.support[o].get(f, 3) <= tier
            }
            comparison[f"T{tier}"] += bool(both)
            comparison[f"broad{tier}"] += any((f, tier) in p.broad[i] & p.broad[o] for f in both)
    atlas = dict(
        date=date,
        features=p.features,
        decisions=decisions,
        comparison=comparison,
        ageKey=hashlib.sha256(project.compact(ages).encode()).hexdigest()[:16],
    )
    db.execute("delete from holdouts")
    db.execute("delete from holdout_policies")
    policy = "species-evaluation-policy"
    db.execute(
        "insert into holdout_policies values(?,?)",
        (
            policy,
            "Reserved species are held out of gLM pretraining and supervised head training to protect evaluation. They include the species selected for development (ID) or final evaluation (OD) and relatives whose verified TimeTree split is younger than the selected species’ radius. An already reserved relative can be selected without widening that radius.",
        ),
    )
    db.executemany(
        "insert into holdouts values(?,?,?,?,?,?)",
        ((t, a.t, policy, role, a.r, int(t == a.t or t in extra)) for t, (role, a) in sorted(held.items())),
    )
    db.execute("update species set context=null,timetree_match=0")
    db.executemany("update species set timetree_match=1 where ncbi_taxid=?", ((t,) for t in p.placed))
    db.executemany(
        "update species set context=? where ncbi_taxid=?",
        ((project.compact(info), t) for t, info in ctx.items()),
    )
    db.execute("update detail_settings set value=? where key='atlas'", (project.compact(atlas),))
    return atlas, ages


def write_local(atlas, ages):
    (clock.LOCAL / "annotation-ages.js").write_text(
        "window.annotationAgeKey="
        + project.compact(atlas["ageKey"])
        + ";\nwindow.annotationAges="
        + project.compact(ages)
        + ";\n"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=project.Path)
    parser.add_argument("date")
    args = parser.parse_args()
    db = project.connect(args.db)
    p = Panel(db, clock.load())
    plan = restore(p, project.load(clock.LOCAL / "selected.json"))
    atlas, ages = install(db, p, plan, args.date)
    db.commit()
    write_local(atlas, ages)
    print("pairs", len(plan), "selected", len(ages), "reserved", len(ownership(plan)))
    print("primary pair comparisons", dict(atlas["comparison"]))
