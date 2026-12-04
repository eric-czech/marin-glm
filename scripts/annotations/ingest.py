"""Append a reviewed annotation release to a working project database.

Requires a human choice of provider, coordinate namespace, category rules and
origin. Existing releases cannot be overwritten by the collector.
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project import compact, put
from decisions import CATEGORIES, RULES


def install_rules(db):
    for code, (reason, ref) in RULES.items():
        put(
            db,
            "annotation_decisions",
            dict(
                id=code,
                category=CATEGORIES[code[0]],
                scope="feature within release",
                reason=reason,
                citation=ref,
            ),
        )


def insert(db, d):
    tax = d["tax"]
    if not db.execute("select 1 from species where reviewed and taxid=?", (tax,)).fetchone():
        raise ValueError(f"Species {tax} needs a taxonomy and holdout review before import")
    provider = d["provider"]
    asm = d.get("assembly")
    if not d.get("stats") or not provider or not d["url"].startswith(("https://", "http://")):
        raise ValueError(d["label"])
    db.execute("insert or ignore into providers values(?,?)", (provider, provider))
    if asm:
        db.execute("insert or ignore into assemblies(taxid,id) values(?,?)", (tax, asm))
    identity = [tax, provider, asm, d["url"], d["label"], d.get("version"), d.get("sha256")]
    rid = hashlib.sha256(compact(identity).encode()).hexdigest()[:20]
    put(
        db,
        "releases",
        dict(
            id=rid,
            provider_id=provider,
            taxid=tax,
            assembly_id=asm,
            name=d["label"],
            producer=d.get("producer"),
            url=d["url"],
            version=d.get("version") or d.get("annotation"),
            sha256=d.get("sha256"),
            origin_id=d.get("origin") or rid,
        ),
    )
    if d.get("asset"):
        a = d["asset"]
        put(
            db,
            "detail_assets",
            dict(path=a["path"], release_id=rid, sha256=a["sha256"], bytes=a["size"], access="local"),
        )
    for f, cats in d["stats"].items():
        if "overlap" in cats:
            db.execute("insert into detail_window_overlap values(?,?,?,?,?)", (rid, f, *cats["overlap"]))
        if d.get("donor"):
            put(
                db,
                "detail_transfers",
                dict(
                    release_id=rid,
                    feature_id=f,
                    donor_taxid=d["donor"],
                    scope="Coding projection" if f == "cds" else "Gaps between projected coding blocks",
                    reference=d["url"],
                ),
            )
        for k in "CPO":
            if k not in cats:
                continue
            values = cats[k]
            why = values["why"]
            if not all(reason.startswith(k + ".") for reason in why):
                raise ValueError(why)
            context = dict(why=why, unit=values.get("unit", "regions"))
            if values.get("bound"):
                context["bound"] = True
            method = "recounted" if d.get("asset") else "prior count" if "t" in values else "documented"
            context["method"] = method
            if d.get("inputs"):
                context["inputs"] = d["inputs"]
            if d.get("note"):
                context["note"] = d["note"]
            put(
                db,
                "annotation_evidence",
                dict(
                    taxid=tax,
                    feature_id=f,
                    release_id=rid,
                    category=CATEGORIES[k],
                    decision_id=max(why, key=lambda k: why[k] or 0),
                    regions=values.get("n"),
                    windows=values.get("t"),
                    contexts=values.get("full"),
                    context=compact(context),
                ),
            )
    return rid
