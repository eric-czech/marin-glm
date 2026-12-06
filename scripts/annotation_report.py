"""Local coverage by divergence. The public project does not redistribute TimeTree ages."""

import bisect
import hashlib
from html import escape
import json
import sys

import project
from annotations.clock import LOCAL


def render(db):
    raw = (LOCAL / "annotation-ages.js").read_text().split("window.annotationAges=")[1].split(";")[0]
    assert project.config(db, "atlas")["ageKey"] == hashlib.sha256(raw.encode()).hexdigest()[:16]
    ages = {int(k): v for k, v in json.loads(raw).items()}
    picks = {
        t: (role, label or name, name)
        for t, role, label, name in db.execute("""
        select ncbi_taxid,role,display_name,scientific_name from species join holdouts using(ncbi_taxid)
        where selected""")
    }
    assert picks.keys() == ages.keys()
    thresholds = dict()
    for t, f, k, n in db.execute("""select e.ncbi_taxid,e.feature_id,e.tier_id,max(e.through_windows)
            from annotation_evidence e join holdouts h using(ncbi_taxid)
            where selected and e.tier_id<=2 and e.through_windows>0
            group by e.ncbi_taxid,e.feature_id,e.tier_id"""):
        for mode in range(k, 3):
            key = (t, f, mode)
            thresholds[key] = max(n, thresholds.get(key, 0))
    parts = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><title>Annotation coverage by divergence</title>
    <style>
    body{font:16px/1.5 system-ui;color:#1b352e;margin:3rem auto;padding:0 1.2rem;max-width:950px}
    h1{margin:0}h2{font-size:1.2em;margin:1.6em 0 .5em}
    a{color:#146150}summary{cursor:pointer}section{overflow:auto}
    table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
    th,td{padding:.1em .4em;text-align:right;white-space:nowrap}
    tr:nth-child(odd){border-bottom:1px solid #d4dfda}th[scope=rowgroup]{text-align:left}
    tr.ID{--rgb:8 121 129;color:#125e65}tr.OD{--rgb:181 80 36;color:#8b3616}
    [title]{background:rgb(var(--rgb) / var(--v));cursor:help}
    </style><h1>Annotation coverage by divergence</h1>
    <p>Each cell counts selected species with positive 2,048-base windows. Distance is the youngest
    TimeTree split from any dated species with T1–3 annotations outside all exclusions. It is the same
    for every feature of a species. A neighbor may have different features. Hover for species names.</p>
    <p>Intervals below are in millions of years and exclude their upper bound. A distant example extends
    the range, but sparse bins give little information about performance. These are counts of available
    labels. Unlabeled windows cannot establish a false-positive rate.</p>"""
    ]
    boundaries = [5, 10, 20, 50, 100, 250, 500, 1000]
    top = ["<5", "5–10", "10–20", "20–50", "50–100", "100–250", "250–500", "500–1k", "≥1k"]
    for n, k in [(100, 2), (100, 1), (1, 2), (1, 1)]:
        title = ("T1 + T2" if k == 2 else "T1") + (
            " · at least 100 windows in one release" if n == 100 else " · any counted window"
        )
        parts.append(
            f"<details {'open' if n == 100 and k == 2 else ''}><summary>{title}</summary><section><table><tr>"
            + "<th>Feature</th><th>Role</th><th>Species</th>"
            + "".join(f"<th>{escape(h)}</th>" for h in top)
            + "<th>Max</th></tr>"
        )
        for feature in project.classes(db)["classes"][1:]:
            for side in ("ID", "OD"):
                ids = [
                    t for t in picks if picks[t][0] == side and thresholds.get((t, feature["id"], k), 0) >= n
                ]
                parts.append(f'<tr class="{side}">')
                if side == "ID":
                    parts.append(
                        '<th scope="rowgroup" rowspan="2">' + escape(feature["display_name"]) + "</th>"
                    )
                parts.append(f"<th>{side}</th><td>{len(ids)}</td>")
                for i in range(len(top)):
                    bin_ = [t for t in ids if bisect.bisect_right(boundaries, ages[t]) == i]
                    desc = escape(", ".join(picks[t][1] for t in bin_))
                    parts.append(
                        f'<td title="{desc}" style="--v:{min(0.38, len(bin_) * 0.02 + 0.05):.2f}">{len(bin_)}</td>'
                        if bin_
                        else "<td>–</td>"
                    )
                val = f"{max(ages[t] for t in ids):,.1f}" if ids else "–"
                parts.append(f"<td>{val}</td></tr>")
        parts.append("</table></section></details>")
    parts.append('<p><a href="https://timetree.org/faqs">TimeTree terms</a> · Local use only.</p></html>')
    (LOCAL / "annotation-holdouts.html").write_text("\n".join(parts))


if __name__ == "__main__":
    render(project.connect(sys.argv[1] if len(sys.argv) > 1 else None))
