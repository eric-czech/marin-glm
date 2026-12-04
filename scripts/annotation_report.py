"""Build the private distance report from the atlas and a local TimeTree snapshot."""

from html import escape
import hashlib
import json
from pathlib import Path
import project

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "data/support/local/timetree"


def render():
    raw = (LOCAL / "annotation-ages.js").read_text()
    payload = raw.splitlines()[0].removeprefix("window.annotationAges=").rstrip(";")
    ages = json.loads(payload)
    a = project.atlas(project.connect())
    assert a["ageKey"] == hashlib.sha256(payload.encode()).hexdigest(), (
        "Private ages are stale"
    )
    labels = {
        c["id"]: c["display_name"]
        for c in json.loads(
            (ROOT / "data/support/site/genomic-classes.json").read_text()
        )["classes"]
    }
    taxonomy = json.loads(
        (ROOT / "data/support/site/project-taxonomy.json").read_text()
    )
    rec = {s["ncbi_taxid"]: s for s in a["species"].values()}
    names = {s["ncbi_taxid"]: n for n, s in a["species"].items()}
    names.update(a["genomeNames"])
    held = [q for q, s in rec.items() if s.get("role")]
    assert {int(q) for q in ages} == set(held)

    def case(q):
        s = rec[q]
        if s["owner"] != q:
            return s["role"] + " relatives"
        if s["role"] == "OD" and not s["active"]:
            return "OD*"
        return s["role"]

    def qualifies(e, k):
        return e["cat"] == "T1" or k == "T12" and e["cat"] == "T2"

    def spread(q, f, k):
        return any(
            qualifies(e, k)
            and e.get("through", [0, 0, 0])[1] >= 100
            and e.get("through", [0, 0, 0])[2] >= 10
            for e in rec[q]["features"].get(f, [])
        )

    def ref(q, f="cds"):
        return f'<a href="../../../../index.html#view=annotations&amp;species={q}&amp;element={f}">{escape(names[q])}</a>'

    parts = [
        """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Species holdouts and distance reach</title><style>
body{max-width:1210px;margin:2rem auto;padding:0 1rem;font:15px/1.48 system-ui;color:#19352b}h1{font-size:26px}h2{font-size:20px}a{color:#126859}
section{overflow:auto;max-height:76vh;border:1px solid #bdcfc3;border-radius:6px}table{border-spacing:0;width:100%;font-size:12px;font-variant-numeric:tabular-nums}
th,td{padding:5px 9px;vertical-align:top;text-align:left;border-bottom:1px solid #dce6df}thead th{position:sticky;top:0;background:#e5efe7;z-index:1}
small{color:#52695d;display:block}td.d{background:#f4faf6}tr:hover{background:#f4f7f4}strong{color:#146350}i{color:#994117}
</style><h1>Species holdouts and distance reach</h1>
<p>Local TimeTree edition · <a href="../../../../index.html#view=annotations">Interactive matrix</a> ·
<a href="../../../../data/support/site/species-reservations.tsv">Species exclusions</a> · <a href="../../../../docs/annotation-policy.md">Selection rules &amp; sources</a></p>
<p>Use ID to guide development. Seal OD and its relatives until the model is fixed. Both sets stay out of model training.
OD* denotes a naturally distant case with no extra genome removed. Distances are common-ancestor ages in millions of years (Myr).
The retained pool is a planning assumption. Recompute both gaps against actual genomes and feature sources before attributing performance changes to distance.</p>
<h2>How far do labels reach?</h2><p>Each cell counts species with a retained candidate with counted labels and at least 100 complete positive 2,048 bp windows and 10 full 131,072 bp blocks in one source.
Each row specifies the evaluation and training thresholds independently. Extremes can be single cases. Separate assay families and clades when interpreting degradation.</p>"""
    ]
    pools = ["ID", "OD", "OD*", "ID relatives", "OD relatives"]

    def table(head, rows):
        parts.extend(
            [
                "<section><table><thead><tr>",
                *(f"<th>{h}</th>" for h in head),
                "</tr></thead><tbody>",
                *rows,
                "</tbody></table></section>",
            ]
        )

    summary = []
    modes = {"T1": "T1", "T12": "T1+2"}
    for f, v, k in ((f, v, k) for f in a["features"] for v in modes for k in modes):
        row = (
            f"<tr><th>{labels[f]}<small>Eval {modes[v]} · head {modes[k]}</small></th>"
        )
        for pool in pools:
            hits = [
                (ages[str(q)][f][x["k"]][0], q, x["k"])
                for q in held
                if case(q) == pool
                for x in rec[q]["near"].get(f, [])
                if x.get("donor") and x["k"] == k and spread(q, f, v)
            ]
            if not hits:
                row += "<td>0</td>"
                continue
            hi, q, k = max(hits)
            row += (
                f"<td><b>{len({t for _, t, _ in hits})}</b> · {min(hits)[0]:.2f}–{hi:.2f}"
                f"<small>Max {ref(q, f)}</small></td>"
            )
        summary.append(row + "</tr>")
    table(["Feature", *pools], summary)
    parts.append("""<h2>Where are the matched comparisons?</h2><p>One focal ID/OD pair per clade. Both must have spatial support. Compare their genome and same-feature gaps independently.
Each must differ by ≤5 Myr or a factor of ≤1.5. Bins count distinct clades by the OD gap to the nearest training species for that feature. Lower bounds are inclusive. The genome row uses only the genome match. A high maximum with few nearby observations gives little information about the shape of a performance curve.</p>""")
    intervals = [0, 10, 25, 50, 100, 250, 500, 1000, float("inf")]
    rows = []
    for feature, v, k in [
        ("Genome", None, "Genome"),
        *((f, v, k) for f in a["features"] for v in modes for k in modes),
    ]:
        hits = []
        for d in a["decisions"].values():
            q = d["OD"]
            if not d["genomeMatched"]:
                continue
            if v and (
                feature not in d["featureMatch"][k]
                or not all(spread(t, feature, v) for t in (d["ID"], q))
            ):
                continue
            hits.append((ages[str(q)][feature][k][0], q))
        if not hits:
            continue
        hi, q = max(hits)
        counts = [
            sum(lo <= age < up for age, _ in hits)
            for lo, up in zip(intervals, intervals[1:])
        ]
        line = "".join(
            f'<td style="background:rgba(22,116,101,{min(0.32, n / 50):.2f})">{n or "–"}</td>'
            for n in counts
        )
        label = (
            f"{labels[feature]}<small>Eval {modes[v]} · head {modes[k]}</small>"
            if v
            else "Genome"
        )
        rows.append(
            f"<tr><th>{label}</th><td>{len(hits)}</td>{line}<td>{min(hits)[0]:.2f}–{hi:.2f}<small>Max {ref(q, feature if v else 'cds')}</small></td></tr>"
        )
    table(
        [
            "Feature",
            "Clades",
            "<10",
            "10–25",
            "25–50",
            "50–100",
            "100–250",
            "250–500",
            "500–1,000",
            "≥1,000",
            "OD range (Myr)",
        ],
        rows,
    )
    parts.append("""<h2>Focal pairs by clade</h2><p>Genome shows the gap with just this buffer restored → the gap after all exclusions.
Feature cells use T1+2 evaluation labels and give the gap by training threshold. Bold indicates spatial support. ✓ marks an OD case with a comparable ID control for both gaps. A blank indicates no usable evidence for this species. ∅ means no eligible training candidate.
Point to a value for the training candidate and ID control or open the species in the matrix.</p>""")
    rows = []
    for u, d in a["decisions"].items():
        group = taxonomy["clades"][u]
        path = taxonomy["branches"][group["branch"]]["path"]
        for stage in ["ID", "OD"]:
            t = d[stage]
            s = rec[t]
            row = "<tr>"
            if stage == "ID":
                row += f'<th rowspan="2"><small>{escape(path[-1])}</small>{escape(group["label"])}</th>'
            row += f"<td>{case(t)} · {ref(t)}<small>{s['radius']} Myr · {len(s['buffer'])} relatives</small></td>"
            now, pre, _ = ages[str(t)]["Genome"]["Genome"]
            row += f'<td class="d">{pre:.2f} → {now:.2f}<small>{escape(names[s["near"]["Genome"][0]["donor"]])}</small></td>'
            for f in a["features"]:
                row += "<td>"
                for x in s["near"].get(f, []):
                    k = x["k"]
                    x = {**x, **x.get("peers", {}).get("T12", {})}
                    if k not in modes or not any(
                        qualifies(e, "T12") for e in s["features"].get(f, [])
                    ):
                        continue
                    after = ages[str(t)][f][k][0]
                    label = f"{after:.2f}" if after is not None else "∅"
                    if x.get("matched") and x.get("genomeMatched"):
                        label += " ✓"
                    if spread(t, f, "T12"):
                        label = f"<strong>{label}</strong>"
                    donor = names.get(x.get("donor"), "No candidate")
                    if x.get("id"):
                        donor += " · ID " + names[x["id"]]
                    row += f'<div title="{escape(donor)}">{label} <small>{modes[k]}</small></div>'
                row += "</td>"
            rows.append(row + "</tr>")
    table(
        ["Clade", "Focal species", "Genome", *(labels[f] for f in a["features"])], rows
    )
    parts.append(
        "<h2>Selected relatives</h2><p>Only the listed feature is selected. These species are counted with relatives above. Ages use the relative’s own tip and the unchanged training exclusions.</p>"
    )
    rows = []
    for q in held:
        for f, level in rec[q].get("supplement", {}).items():
            ds = ages[str(q)]
            rows.append(
                f"<tr><th>{ref(q, f)}</th><td>{rec[q]['role']}+ · {ref(rec[q]['owner'], f)}</td><td>{labels[f]} · T{level}</td><td>{ds['Genome']['Genome'][0]:.2f}</td><td>{ds[f]['T1'][0]:.2f}</td><td>{ds[f]['T12'][0]:.2f}</td></tr>"
            )
    table(
        ["Relative", "Reserved with", "Feature", "Genome", "Head T1", "Head T1+2"], rows
    )
    parts.append(
        "<h2>Unplaced evaluation species</h2><p>Keep these cellular references visible but outside distance estimates. Missing placement does not clear a species for training.</p>"
    )
    parts.append(
        " · ".join(
            ref(q)
            for q, s in rec.items()
            if s.get("ref")
            and not s["placed"]
            and not s["clade_id"].startswith("viral-")
        )
    )
    parts.append(
        '<p><a href="https://timetree.org/faqs">TimeTree terms</a> · Local use only.</p></html>'
    )
    (LOCAL / "annotation-holdouts.html").write_text("\n".join(parts))


if __name__ == "__main__":
    render()
