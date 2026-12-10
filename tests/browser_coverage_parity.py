"""Check every rendered public genomic cell in every taxonomy layout."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
coverage = json.loads((ROOT / "data/support/cache/site-data.json").read_text())["coverage"]
branches = {c["id"]: "branch-"+c["branch"] for c in coverage["projectIndex"]["clades"] if c["branch"]!="unplaced"}
assert all(m["branchRow"]==branches.get(m["cladeRow"],m["cladeRow"])
           for task in coverage["tasks"] for m in task["mappings"])

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    checked = 0
    url = (ROOT / "index.html").as_uri()
    for layout, field in (("mixed", "projectRow"), ("clades", "cladeRow"), ("allSpecies", "allSpeciesRow"), ("branches", "branchRow")):
        expected = {(m[field], feature, task["id"])
                    for task in coverage["tasks"]
                    for m in task["mappings"] for feature in m["genomic"]}
        page.goto(url + f"#view=evaluations&featureDetail=individual&taxonDetail={layout}")
        markers = page.locator(".coverage-dot[data-coverage-task]")
        markers.first.wait_for()
        actual = markers.evaluate_all(
            "dots=>dots.map(({dataset:d})=>[d.row,d.feature,d.coverageTask])")
        assignments = {tuple(mark) for mark in actual}
        assert len(assignments) == len(actual), f"Repeated marker in {layout}"
        assert assignments == expected, (layout, expected - assignments, assignments - expected)
        checked += len(assignments)

    toggle = page.locator('[data-expand-organisms="branch-mammals"]')
    toggle.press("Enter")
    assert toggle.get_attribute("aria-expanded") == "true"
    assert not page.locator("th.matrix-organism.child .project-toggle").count()
    expected_children = {(m["cladeRow"], feature, task["id"])
                         for task in coverage["tasks"] for m in task["mappings"]
                         if branches.get(m["cladeRow"]) == "branch-mammals"
                         for feature in m["genomic"]}
    children = markers.evaluate_all("dots=>dots.filter(b=>b.dataset.row.startsWith('clade-')).map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])")
    assert set(map(tuple,children)) == expected_children and len(children) == len(expected_children)
    page.reload()
    assert toggle.get_attribute("aria-expanded") == "true"
    page.goto(url + "#view=evaluations&featureDetail=individual&cellRow=group-amphibians&cellFeature=intron")
    cell = page.locator('[data-cell-row="group-amphibians"][data-cell-feature="intron"]')
    cell.wait_for(state="attached")
    assert set(cell.locator(".coverage-dot").evaluate_all("nodes=>nodes.map(n=>n.dataset.coverageTask)")) == {
        "evo-euk-mutation-preferences", "nt-original-splice_sites_donors", "nt-original-splice_sites_acceptors"
    }
    assert not errors, errors
    browser.close()
print(f"Verified {checked:,} public markers in all four taxonomy layouts and branch expansion.")
