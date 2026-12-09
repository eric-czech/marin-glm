"""Render the functional element report from SO and the shared project coverage."""
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import quote


SEED = Path(__file__).resolve().parents[1] / "data/support/research/catalog/fge-report.json"
ROLES = {"related": 0, "diagnostic": 1, "matched": 2}


def validate_inventory(data, registry, coverage, rules):
    rows = [row for group in data["groups"] for row in group["rows"]]
    ids = [term for row in rows for term in row["terms"]]
    if len(ids) != len(set(ids)) or set(ids) != set(data["terms"]):
        raise ValueError("Every SO term must appear once in the functional element inventory.")
    features = Counter(row["feature"] for row in rows if "feature" in row)
    if features != Counter(c["id"] for c in registry["classes"] if c["index"]):
        raise ValueError("The functional element report must cover every current class once.")
    priorities = sorted(row["priority"] for row in rows if "priority" in row)
    if priorities != list(range(1, len(priorities) + 1)):
        raise ValueError("The functional element report needs consecutive, unique priorities.")
    task_ids = {task["id"] for task in coverage["tasks"]}
    for row in rows:
        if (not row["terms"] or not row["meaning"] or not row["label"]
                or set(row.get("task_roles", {})) - task_ids
                or set(row.get("source_features", {})) - rules.keys()
                or (set(row.get("task_roles", {}).values())
                    | set(row.get("source_features", {}).values())) - ROLES.keys()
                or ("priority" in row and ("estimate" not in row or "scope" not in row))):
            raise ValueError(f"Invalid functional element report row: {row['label']}")


def annotation_counts(snapshot):
    return {feature: (first, total) for feature, first, total in snapshot.execute("""
        WITH positive AS (
            SELECT a.feature_id, a.ncbi_taxid, min(a.tier_id) AS best
            FROM annotation_evidence a JOIN releases r ON r.id=a.release_id
            WHERE a.tier_id<=2 AND a.regions>0 AND r.assembly_id IS NOT NULL
            GROUP BY a.feature_id, a.ncbi_taxid
        )
        SELECT feature_id, sum(best=1), count(*) FROM positive GROUP BY feature_id
    """)}


def evaluation_counts(row, coverage, rules):
    feature = row.get("feature")
    source_features = row.get("source_features", {})
    explicit = row.get("task_roles", {})
    roles = {}
    for task in coverage["tasks"]:
        links = []
        evaluated = [m for m in task["mappings"] if m["evaluated"]]
        for mapping in evaluated:
            links.extend("related" if rules[f]["kind"] == "related" else "matched"
                         for f in mapping["genomic"].get(feature, []))
            links.extend(source_features[f] for f in mapping["features"] if f in source_features)
        if task["id"] in explicit and evaluated:
            roles[task["id"]] = explicit[task["id"]]
        elif links:
            role = max(links, key=ROLES.__getitem__)
            roles[task["id"]] = "diagnostic" if task["mode"] == 3 and role == "matched" else role
    return Counter(roles.values())


def annotation_cell(row, counts):
    if row.get("feature") in counts:
        first, total = counts[row["feature"]]
        return f'<strong>{total:,}</strong> species<small>{first:,} at T1</small>'
    if row.get("estimate"):
        amount, note = row["estimate"]
        return (f'<strong>{escape(amount)}</strong><small class="fge-estimate">Rough public estimate</small>'
                f'<small>{escape(note)}</small>')
    return '<span class="fge-dash" aria-label="No standalone annotation count">—</span>'


def evaluation_cell(roles):
    total = sum(roles.values())
    if not total:
        return '<span class="fge-dash" aria-label="No linked catalogue tasks">—</span>'
    details = " · ".join(f"{roles[role]} {role}" for role in ("diagnostic", "related") if roles[role])
    return f'<strong>{total:,}</strong> {"task" if total == 1 else "tasks"}' + (
        f'<small>{details}</small>' if details else "")


def so_link(accession):
    url = f"https://sequenceontology.org/browser/current_release/term/{quote(accession, safe='')}/"
    return f'<a href="{url}"><code class="feature-label">{escape(accession)}</code></a>'


def render_group(group, terms, counts, coverage, rules, registry):
    out = [f'<tbody><tr class="fge-group"><th scope="rowgroup" colspan="4">{escape(group["title"])}</th></tr>']
    for row in group["rows"]:
        related_only = group["title"] == "Related sequence annotations"
        primary = row["terms"][0]
        key = primary.split(":", 1)[1]
        label = escape(row.get("display_name", row["label"]))
        class_id = ""
        if row.get("feature"):
            display = registry[row["feature"]]
            if row["label"] != display:
                raise ValueError(f"Report uses a different name for {display}.")
            class_id = f'<code class="feature-label">{escape(row["feature"])}</code>'
            status = '<small class="fge-current">Current</small>'
        elif row.get("priority"):
            status = f'<small class="fge-priority">Candidate {row["priority"]}</small>'
        else:
            status = ""
        scope = f'<small class="fge-scope">{escape(row["scope"])}</small>' if "scope" in row else ""
        vocabulary = f'{class_id}{so_link(primary)}' if not related_only else ""
        if not related_only:
            term = terms[primary]
            subset = "SOFA" if term["sofa"] else "Full SO only"
            vocabulary += f'<small>{subset}</small>'
        related = len(row["terms"]) if related_only else len(row["terms"]) - 1
        if related:
            vocabulary += (f'<button class="fge-disclosure" type="button" aria-expanded="false" '
                           f'aria-controls="fge-terms-{key}" aria-label="{related} related SO terms for {label}">'
                           f'{related} related</button>')
        out.append(f'<tr class="fge-element" data-fge-id="{key}"><th scope="row"><span>{label}</span>{status}'
                   f'<div class="fge-so">{vocabulary}</div>{scope}</th><td>{escape(row["meaning"])}</td>'
                   f'<td>{annotation_cell(row, counts)}</td><td>{evaluation_cell(evaluation_counts(row, coverage, rules))}</td></tr>')
        if related:
            children = []
            for term in row["terms"]:
                item = terms[term]
                children.append(f'<tr data-so-id="{term}"><th scope="row">'
                                f'<div class="fge-so">{so_link(term)}<span>{escape(item["name"])}</span></div>'
                                f'</th><td>{"Yes" if item["sofa"] else "—"}</td>'
                                f'<td>{escape(item["meaning"])}</td></tr>')
            out.append(f'<tr class="fge-related" id="fge-terms-{key}" hidden><td colspan="4"><table>'
                       f'<caption>SO terms for {label}</caption><thead><tr><th scope="col">SO term</th>'
                       '<th scope="col">SOFA</th><th scope="col">Meaning</th></tr></thead>'
                       f'<tbody>{"".join(children)}</tbody></table></td></tr>')
    return "".join(out) + "</tbody>"


def render_fge_report(template, snapshot, atlas, coverage):
    data = json.loads(SEED.read_text())
    registry = atlas["registry"]
    rules = atlas["planning"]["featureMap"]
    validate_inventory(data, registry, coverage, rules)
    counts = annotation_counts(snapshot)
    names = {c["id"]: c["display_name"] for c in registry["classes"]}
    rows = "".join(render_group(g, data["terms"], counts, coverage, rules, names) for g in data["groups"])
    return template.replace("__FGE_ROWS__", rows)
