"""Check the focal-species union, both annotation measures and scoped published tasks."""

import os
import json
import re
from site_payload import payload,features
from collections import defaultdict
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
data = ROOT / "data"
atlas = payload("annotation-evidence")
catalog = json.loads((data / "support/cache/site-data.json").read_text())
choices = catalog["policy_selections"]
plan = json.loads((data / "support/site/planning-features.json").read_text())
mapping = plan["runFeatures"]
held = {s["ncbi_taxid"]: s for s in atlas["species"].values() if s.get("selected")}


def sticky(page, element):
    wrap = page.locator(element)
    wrap.scroll_into_view_if_needed()
    metrics = wrap.evaluate("""w=>{
        const tiers=[...w.querySelector('thead').rows];
        const top=r=>r.lastElementChild.getBoundingClientRect().top;
        const initial=tiers.map(top);
        w.scrollTop=280;w.scrollLeft=450;
        const rail=w.querySelector('.matrix-domain span').getBoundingClientRect();
        const out=[tiers.length,w.scrollTop>0,tiers.every((r,i)=>Math.abs(top(r)-initial[i])<1),
            rail.top>=w.querySelector('thead').getBoundingClientRect().bottom-1];
        w.scrollTop=w.scrollLeft=0;
        return out;
    }""")
    assert metrics == [2, True, True, True], metrics


shapes={}

def projected_markers(page):
    """Use rendered Evaluations cells as the independent source of task IDs."""
    page.goto((ROOT / "index.html").as_uri()+"#view=evaluations&taxonDetail=allSpecies&featureDetail=individual")
    page.wait_for_selector("[data-coverage-task]")
    source = page.locator(".coverage-matrix [data-coverage-task]").evaluate_all(
        "bs=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])")
    shapes.update(page.locator(".coverage-matrix [data-coverage-task]").evaluate_all(
        "bs=>Object.fromEntries(bs.map(b=>[b.dataset.coverageTask,b.querySelector('svg').outerHTML]))"))
    index = catalog["coverage"]["projectIndex"]["species"]
    taxids = {index[str(t)]["id"]:str(t) for t in held}
    primary = set(atlas["features"])
    return sorted([taxids[row], feature, task] for row, feature, task in source
                  if row in taxids and feature in primary)



with sync_playwright() as driver:
    b = driver.chromium.launch(channel=os.environ.get('PLAYWRIGHT_CHROMIUM_CHANNEL'))
    page = b.new_page(viewport={"width": 1280, "height": 920})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    expected = projected_markers(page)
    url = (ROOT / "index.html").as_uri()
    page.goto("about:blank")  # Release the all-species public matrix.
    page.goto(url + "#view=evaluations")
    tabs = page.locator("#evaluation-sections")
    expect(tabs.locator("[aria-current=page]")).to_have_text("Public Evaluations")
    expect(page.locator("#eval-view")).to_be_visible()
    tabs.get_by_role("link", name="Derived Evaluations").click()
    expect(tabs.locator("[aria-current=page]")).to_have_text("Derived Evaluations")
    expect(page.locator("#eval-view")).to_be_hidden()
    page.wait_for_selector(".plan-matrix")
    tabs.get_by_role("link", name="Public Evaluations").click()
    expect(page.locator("#filters")).to_be_visible()
    expect(page.locator(".plan-matrix")).to_have_count(0)
    page.go_back()
    expect(page.locator(".plan-matrix")).to_be_visible()
    page.goto(url)
    expect(page.locator("#navigation [aria-current=page]")).to_have_text("Planning")
    expect(page.locator("#navigation a")).to_have_text([
        "Planning", "Taxonomy", "Annotations", "Evaluations", "Architecture", "Data", "Reports", "Sources"])
    title, headings, content = page.locator("#training-plan-page").evaluate("""template=>{
        const article=template.content.firstElementChild.cloneNode(true);
        const heading=article.querySelector(":scope > h1:first-child");
        const title=heading?.textContent??"Planning";
        heading?.remove();
        return [title,[...article.querySelectorAll(":scope > h2")].map(h=>h.textContent),article.innerHTML];
    }""")
    expect(page.locator("#page-title")).to_have_text(title)
    expect(page.locator("#page-description")).to_have_text("Work in progress")
    expect(page.locator(".planning-status")).to_have_text("Work in progress")
    expect(page.locator("header .title > span")).to_have_text(
        "Research, analysis and planning for 2026 Marin gLM training")
    article = page.locator(".training-plan")
    assert article.inner_html() == content
    expect(article.locator("h2").first).to_have_text("Abstract")
    abstract = article.frame_locator(".planning-visual iframe")
    expect(abstract.locator(".holdout-radius strong")).to_have_text("10 Myr")
    expect(abstract.locator(".holdout-radius .small")).to_have_text("Maximum radius for ID and OD")
    expect(abstract.locator(".tree .id-label")).to_have_text("Pig · ID · 5 Myr")
    expect(abstract.locator(".tree .od-label")).to_have_text("Cattle · OD · 10 Myr")
    expect(abstract.get_by_text("Sheep · outside both radii", exact=True)).to_be_visible()
    expect(abstract.locator("#holdout-use")).to_have_text(
        "Training excludes the species above while Evaluation uses them exclusively")
    expect(page.locator("#section-sidebar")).to_be_visible()
    if headings:
        if page.locator("#outline-toggle").get_attribute("aria-expanded") == "false":
            page.locator("#outline-toggle").click()
        expect(page.locator(".outline-items button")).to_have_text(headings)
        page.locator(".outline-items button").last.click()
        expect(article.locator(":scope > h2").last).to_be_focused()
    expect(page.locator("footer")).to_have_text(
        "Last updated " + page.locator("#updated").inner_text(), use_inner_text=True)
    expect(tabs).to_be_hidden()
    expect(page.locator(".plan-matrix")).to_have_count(0)
    page.goto(url + "#view=plan&step=define-evaluation-policy")
    page.wait_for_selector(".plan-matrix")
    assert "#view=evaluations&evalView=derived" in page.url
    expect(page.locator("footer")).to_contain_text("Counts refer to the cited releases.", use_inner_text=True)
    expect(page.locator("#section-sidebar")).to_be_visible()
    rows = page.locator("tr[data-taxid]")
    assert sorted(rows.evaluate_all("rr=>rr.map(r=>+r.dataset.taxid)")) == sorted(held)
    assert page.locator(".pl-on-run").count() == len(choices) > 0

    def markers():
        return sorted(page.locator(".plan-matrix [data-plan-test]").evaluate_all("""dots=>dots.map(s=>{
            const b=s.closest('button').dataset;
            return [b.ncbiTaxid,b.planFeature,s.dataset.planTest];
        })"""))

    initial = markers()
    assert initial == expected
    assert len(initial)>300
    assert {k for t,f,k in initial if t=="10090" and f=="cds"} >= {
        "rnagym-dock1-mouse-tsuboyama-2023-2m0y", "carbon-synonymous",
        "gpn-mmrdb", "evo-euk-mutation-preferences", "evo-boundary-likelihood"}
    coverage = catalog["coverage"]
    facets = {t["id"]: [t["mode"], shapes.get(t["id"])] for t in coverage["tasks"]}
    assert page.locator(".plan-matrix [data-plan-test]").evaluate_all("""(dots, facets)=>dots.every(dot=>{
        const [mode,svg]=facets[dot.dataset.planTest];
        return dot.classList.contains("mode-"+mode) && dot.querySelector('svg').outerHTML===svg;
    })""",facets)
    assert page.locator(".pl-cell:has([data-plan-test])").count()==len({(t,f) for t,f,k in initial})
    published=len({t for t,f,k in initial})
    expect(page.locator(".pl-summary")).to_contain_text(f"{len(plan['tasks']):,} published tasks across {published:,} species")
    expect(page.locator(".pl-summary")).to_contain_text(f"{len({(t,k) for t,f,k in initial}):,} species × task combinations")
    assert page.locator(".pl-map tbody tr").count()==len(plan["featureMap"])
    for t,feature,detail in [
        (10090,"intron","MOUSE"),
        (10090,"enhancer","242 test sequences"),
        (10090,"enhancer","Mouse cell types"),
        (4577,"5utr","5′ and 3′ UTRs scored together"),
        (4577,"3utr","5′ and 3′ UTRs scored together"),
        (4577,"cds","Coding nucleotide versus background"),
        (4577,"lncrna","both labels"),
    ]:
        cell=page.locator(f'.pl-cell[data-ncbi-taxid="{t}"][data-plan-feature="{feature}"]')
        cell.click()
        expect(page.locator("dialog")).to_contain_text(detail)
        expect(page.locator("dialog")).to_contain_text("Derived")
        page.keyboard.press("Escape")
    dot=page.locator('[data-plan-feature="3utr"] [data-plan-test="deepd-maize-routing-utr"]')
    dot.hover()
    expect(page.locator(".pl-tip")).to_contain_text("5′ and 3′ UTRs scored together")
    dot.click()
    expect(page.locator("dialog h4").first).to_contain_text("DeepD")
    page.keyboard.press("Escape")
    for t,s in held.items():
        if s["owner"]==t:continue
        inspectable = page.locator(f'.pl-cell[data-ncbi-taxid="{t}"]')
        if not inspectable.count():
            assert atlas.get("referenceRelease") and not any(
                bands[1][0] for bands in s.get("referenceFeatures", {}).values()
            ) and not any(t == int(mapped) for mapped, _, _ in initial)
            continue
        inspectable.first.click()
        expect(page.locator("dialog")).to_contain_text("Already reserved within the TimeTree radius")
        page.keyboard.press("Escape")
    headers = page.locator("[data-col]").evaluate_all("rr=>rr.map(r=>r.dataset.col)")
    assert headers == [
        "cds",
        "5utr",
        "3utr",
        "intron",
        "promoter",
        "enhancer",
        "silencer",
        "trna",
        "rrna",
        "lncrna",
        "snrna",
        "snorna",
    ]
    assert page.locator('[data-block="Published"],[data-group="published"]').count()==0
    assert page.locator(".pl-legend .coverage-swatch").count()==len({facets[k][0] for t,f,k in initial})
    def check_window_counts(cats):
        expected_counts = {}
        for taxid in held:
            if atlas.get("referenceRelease"):
                tier = 1 if cats == {"T1"} else 2
                for f,bands in held[taxid].get("referenceFeatures",{}).items():
                    regions,windows = bands[tier-1]
                    if regions: expected_counts[str(taxid),f] = windows
                continue
            for f, entries in features(taxid).items():
                available = [(e.get("through") or [None,e.get("t")])[1]
                             for e in entries if e["cat"] in cats and e.get("t") is not None]
                if available:
                    expected_counts[str(taxid),f] = max(available)
        actual_counts = {}
        for taxid,f,label in page.locator(".pl-cell.pl-anno").evaluate_all(
                "bs=>bs.map(x=>[x.dataset.ncbiTaxid,x.dataset.planFeature,x.getAttribute('aria-label')])"):
            count = re.search(r"([0-9,]+) positive 2-kb windows",label)
            if count:
                actual_counts[taxid,f] = int(count[1].replace(",",""))
        assert actual_counts == expected_counts
        common = {(t, f) for t, f, _ in initial if expected_counts.get((t, f), 0) > 0}
        expect(page.locator(".pl-gain")).to_contain_text(f"{len(common):,} also have published evaluations")
    check_window_counts({"T1","T2"})
    page.select_option(".pl-tier","T1")
    check_window_counts({"T1"})
    assert markers()==initial
    assert page.locator('.pl-cell:not(.pl-anno):has([data-plan-test])').count()>0
    page.select_option(".pl-tier","T12")
    no_test=next(t for t in held if not any(str(t)==q for q,f,k in initial))
    page.locator(".pl-search").fill(str(no_test))
    assert page.locator(".pl-legend").is_hidden()
    assert page.locator("[data-col]").count()==12
    page.locator(".pl-search").fill("")
    for view,title,key in [("mixed","Species + Taxon","rows"),("taxa","Taxon","taxa")]:
        n=sum(bool(set(r["ids"]) & held.keys()) for r in coverage["projectIndex"][key])
        page.select_option(".pl-view",view)
        assert page.locator("tr[data-plan-row]").count() == n
        assert page.locator(".plan-matrix thead .matrix-organism").inner_text() == title
        assert markers()==initial
        assert page.locator(".pl-on-run").count() == len(choices)
        assert page.locator(".pl-pair button").evaluate_all(
            "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1)")
    page.select_option(".pl-view","branches")
    assert "taxonDetail=branches" in page.url
    page.reload()
    expect(page.locator(".pl-view")).to_have_value("branches")
    assert not markers()
    mammal_taxa = {c["taxon_id"] for c in coverage["projectIndex"]["taxa"] if c["branch"]=="other-mammals"}
    mammals = {str(t) for t,s in held.items() if s["taxon_id"] in mammal_taxa}
    branch = page.locator('[data-plan-row="branch-other-mammals"]')
    cds = branch.locator(".pl-branch-value").first
    n = sum(any(e["cat"] in ("T1","T2") and (e.get("t") or 0)>0 for e in features(int(t)).get("cds",[])) for t in mammals)
    tasks = {k for t,f,k in initial if t in mammals and f=="cds"}
    expect(cds).to_contain_text(f"{n}/{len(mammals)}")
    expect(cds).to_contain_text(f"{len(tasks)} tasks")
    branch.locator(".project-toggle").press("Enter")
    assert markers() == [mark for mark in initial if mark[0] in mammals]
    assert not page.locator(".plan-matrix .matrix-organism.child .project-toggle").count()
    page.select_option(".pl-view","taxa")
    for s in choices:
        cell = page.locator(f'.pl-pair.{s["distribution"]} [data-ncbi-taxid="{s["species_ncbi_taxid"]}"][data-plan-feature="{mapping[s["id"]]}"]')
        cell.click()
        expect(page.locator("dialog")).to_contain_text(s["scope"])
        page.keyboard.press("Escape")
    page.select_option(".pl-branch","branch:monocots")
    before=page.locator("tr[data-plan-row]").count()
    page.locator('[data-expand-organisms="taxon-grasses"]').click()
    assert page.locator("tr[data-plan-row]").count() == before + sum(s["taxon_id"]=="grasses" for s in held.values())
    page.select_option(".pl-branch","branch:other-mammals")
    page.reload()
    expect(page.locator(".pl-branch")).to_have_value("branch:other-mammals")
    expect(page.locator(".plan-matrix [data-lineage-tag=vertebrates]")).to_have_count(1)
    page.locator(".at-reset").click()
    sticky(page, ".plan-matrix-wrap")
    for side in ["ID","OD"]:
        page.select_option(".pl-stage", side)
        assert rows.count() == sum(s["role"]==side for s in held.values())
    page.select_option(".pl-stage", "")
    page.select_option(".pl-published", "yes")
    expect(page.locator("#pl-species-note")).to_contain_text("published evaluation mapped to at least one feature")
    assert rows.count()==published
    assert markers()==initial
    page.select_option(".pl-published", "run")
    expect(page.locator('.pl-published option:checked')).to_contain_text('With published + planned evaluations')
    assert rows.count() == 5
    assert '5 species' in page.locator('.pl-stage option:checked').text_content()
    assert page.locator("[data-col]").count()==12
    for s in choices:
        cell = page.locator(
            f'[data-taxid="{s["species_ncbi_taxid"]}"] [data-plan-feature="{mapping[s["id"]]}"]'
        )
        assert cell.locator(".pl-on-run").count()>=1
        cell.click()
        expect(page.locator("dialog")).to_contain_text(s["scope"])
        page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".policy-selection-details>summary").click()
    for box in page.locator(".plan-selection-input").all():
        box.uncheck()
    assert page.locator(".pl-on-run").count() == 0 and rows.count() == len(held)
    assert markers()==initial
    assert '0 species' in page.locator('.pl-published option[value=run]').text_content()
    page.select_option(".pl-published","run")
    assert rows.count()==0
    assert page.locator('[data-block="Published"]').count()==0
    assert page.locator(".pl-legend").is_hidden()
    assert page.locator("[data-col]").count() == 12
    page.locator(".plan-reset").click()
    assert page.locator(".pl-on-run").count() == len(choices)
    page.select_option(".pl-published","")
    page.set_viewport_size({"width": 390, "height": 844})
    sticky(page, ".plan-matrix-wrap")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.locator(".pl-marks").evaluate_all(
        "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1)")
    page.locator(".pl-search").fill("10090")
    assert rows.count() == 1
    field = "cds" if atlas.get("referenceRelease") else "silencer"
    page.locator(f'[data-plan-feature="{field}"]').click()
    if atlas.get("referenceRelease"):
        n,w = held[10090].get("referenceFeatures",{}).get(field,[[0,0]]*3)[1]
    else:
        source = features(10090)[field][0]
        n,w = source["n"],source["t"]
    expect(page.locator("dialog")).to_contain_text(f"{n:,} distinct intervals")
    expect(page.locator("dialog")).to_contain_text(f"{w:,} positive 2-kb windows")
    page.locator('dialog a[href^="#view=annotations"]').click()
    expect(page.locator(".at-feature")).to_have_value(field)
    expect(page.locator(".at-species")).to_have_value("10090")
    assert page.locator("th[data-col]").count() == 12
    page.locator(".at-reset").click()
    sticky(page, ".at-scroll")
    assert not errors, errors
    b.close()
print("Verified selected species, task scope, source counts, filters, navigation and sticky headers.")
