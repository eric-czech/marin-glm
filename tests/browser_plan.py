"""Check the focal-species union, both annotation measures and scoped published tasks."""

import json
from collections import defaultdict
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
data = ROOT / "data"
atlas = json.loads((data / "support/cache/annotation-atlas.json").read_text())
catalog = json.loads((data / "support/cache/site-data.json").read_text())
choices = catalog["policy_selections"]
plan = json.loads((data / "support/site/planning-features.json").read_text())
mapping = plan["runFeatures"]
held = {s["ncbi_taxid"]: s for s in atlas["species"].values() if s.get("owner") == s["ncbi_taxid"] or s.get("supplement")}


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


def projected_markers(page):
    """Use rendered Evaluations cells as the independent source of task IDs."""
    page.goto((ROOT / "index.html").as_uri()+"#view=evaluations&taxonDetail=allSpecies&featureDetail=individual")
    page.wait_for_selector("[data-coverage-task]")
    source = page.locator(".coverage-matrix [data-coverage-task]").evaluate_all(
        "bs=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])")
    index = catalog["coverage"]["projectIndex"]["species"]
    taxids = {index[str(t)]["id"]:str(t) for t in held}
    rules = plan["featureMap"]
    confirmed = {task["id"]:task.get("confirmed",[]) for task in plan["tasks"]}
    expected = defaultdict(set)
    for row, feature, task in source:
        if row not in taxids:
            continue
        rule = rules[feature]
        for dest in rule["classes"]:
            # Direct labels already contribute their own marker. A broad label
            # can add another only when a task explicitly identifies that part.
            if rule["kind"] in ("direct","related") or dest in confirmed.get(task,[]):
                expected[taxids[row],dest].add(task)
    return sorted([t,f,k] for (t,f),keys in expected.items() for k in keys)


with sync_playwright() as driver:
    b = driver.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 920})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    expected = projected_markers(page)
    page.goto("about:blank")  # Unmount the Evaluations table before checking Planning.
    page.goto((ROOT / "index.html").as_uri() + "#view=plan")
    page.wait_for_selector(".plan-matrix")
    rows = page.locator("tr[data-taxid]")
    assert sorted(rows.evaluate_all("rr=>rr.map(r=>+r.dataset.taxid)")) == sorted(held)
    assert page.locator(".pl-on-run").count() == len(choices) == 6

    def markers():
        return sorted(page.locator(".plan-matrix [data-plan-test]").evaluate_all("""dots=>dots.map(s=>{
            const b=s.closest('button').dataset;
            return [b.ncbiTaxid,b.planFeature,s.dataset.planTest];
        })"""))

    initial = markers()
    assert initial == expected
    assert len(initial) == 381
    assert {k for t,f,k in initial if t=="10090" and f=="cds"} == {
        "rnagym-dock1-mouse-tsuboyama-2023-2m0y", "carbon-synonymous",
        "gpn-mmrdb", "evo-euk-mutation-preferences", "evo-boundary-likelihood"}
    coverage = catalog["coverage"]
    facets = {t["id"]: [t["mode"], coverage["sources"][t["source"]]["shape"]]
              for t in coverage["tasks"]}
    assert page.locator(".plan-matrix [data-plan-test]").evaluate_all("""(dots, facets)=>dots.every(dot=>{
        const [mode,shape]=facets[dot.dataset.planTest];
        const expected=document.createElement('span');
        expected.innerHTML=coverageSymbolSVG(shape);
        return dot.classList.contains("mode-"+mode) && dot.firstElementChild.isEqualNode(expected.firstElementChild);
    })""",facets)
    assert page.locator(".pl-cell:has([data-plan-test])").count()==114
    expect(page.locator(".pl-summary")).to_contain_text("104 published tasks across 28 species")
    expect(page.locator(".pl-summary")).to_contain_text("248 species × task combinations")
    assert page.locator(".pl-map tbody tr").count()==36
    for t,feature,detail in [
        (10090,"intron","MOUSE"),
        (10090,"enhancer","242 test sequences"),
        (10090,"enhancer","Mouse cell types"),
        (4577,"5utr","5′ and 3′ UTRs scored together"),
        (4577,"3utr","5′ and 3′ UTRs scored together"),
        (4577,"cds","Coding nucleotide versus background"),
        (3702,"cds","Broad ncRNA"),
        (4081,"lncrna","separate task IDs"),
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
    page.select_option(".pl-published","supplement")
    assert rows.count()==2 and page.locator('.pl-anno').count()==2
    page.locator('[data-ncbi-taxid="28526"]').click()
    expect(page.locator("dialog")).to_contain_text("without excluding another species")
    page.keyboard.press("Escape")
    page.select_option(".pl-tier","T1")
    assert page.locator('.pl-anno').count()==1
    page.select_option(".pl-tier","T12")
    page.select_option(".pl-published","focal")
    assert rows.count()==170
    page.select_option(".pl-published","")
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
    assert page.locator(".pl-legend .coverage-swatch").count()==3
    assert page.locator(".pl-legend svg").count()==6
    page.select_option(".pl-tier","T1")
    assert markers()==initial
    assert page.locator('.pl-cell:not(.pl-anno):has([data-plan-test])').count()>0
    page.select_option(".pl-tier","T12")
    page.locator(".pl-search").fill("1718")
    assert page.locator(".pl-legend .coverage-swatch").count()==1
    assert page.locator(".pl-legend svg").count()==1
    assert "Generation" not in page.locator(".pl-legend").inner_text()
    assert "On run list" not in page.locator(".pl-legend").inner_text()
    assert page.locator("[data-col]").count()==12
    page.locator(".pl-search").fill("")
    assert page.locator(".pl-view option").all_text_contents() == [
        "Species + Clade · 90 rows", "Clade · 85 rows", "Species · 172 rows"
    ]
    for view,title,n in [("mixed","Species + Clade",90),("clades","Clade",85)]:
        page.select_option(".pl-view",view)
        assert page.locator("tr[data-plan-row]").count() == n
        assert page.locator("thead .matrix-organism").inner_text() == title
        assert markers()==initial
        assert page.locator(".pl-on-run").count() == 6
        assert page.locator(".pl-pair button").evaluate_all(
            "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1)")
    for s in choices:
        cell = page.locator(f'.pl-pair.{s["distribution"]} [data-ncbi-taxid="{s["species_ncbi_taxid"]}"][data-plan-feature="{mapping[s["id"]]}"]')
        cell.click()
        expect(page.locator("dialog")).to_contain_text(s["scope"])
        page.keyboard.press("Escape")
    page.select_option(".pl-branch","land-plants")
    assert page.locator("tr[data-plan-row]").count() == 14
    page.locator('[data-expand-organisms="clade-grasses"]').click()
    assert page.locator("tr[data-plan-row]").count() == 16
    page.locator(".at-reset").click()
    sticky(page, ".plan-matrix-wrap")
    page.select_option(".pl-stage", "ID")
    assert rows.count() == 86
    page.select_option(".pl-stage", "OD*")
    assert rows.count() == 17
    assert '17 species' in page.locator('.pl-stage option:checked').text_content()
    assert 'no additional genome' in page.locator('#pl-stage-note').inner_text()
    page.select_option(".pl-stage", "")
    page.select_option(".pl-published", "yes")
    assert rows.count()==28
    assert markers()==initial
    page.select_option(".pl-published", "run")
    assert rows.count() == 5
    assert '5 species' in page.locator('.pl-stage option:checked').text_content()
    assert page.locator("[data-col]").count()==12
    for s in choices:
        cell = page.locator(
            f'[data-taxid="{s["species_ncbi_taxid"]}"] [data-plan-feature="{mapping[s["id"]]}"]'
        )
        assert cell.locator(".pl-on-run").count()==1
        cell.click()
        expect(page.locator("dialog")).to_contain_text(s["scope"])
        page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".policy-selection-details>summary").click()
    for box in page.locator(".plan-selection-input").all():
        box.uncheck()
    assert page.locator(".pl-on-run").count() == 0 and rows.count() == 172
    assert markers()==initial
    assert '0 species' in page.locator('.pl-published option[value=run]').text_content()
    page.select_option(".pl-published","run")
    assert rows.count()==0
    assert page.locator('[data-block="Published"]').count()==0
    assert page.locator(".pl-legend").is_hidden()
    assert page.locator("[data-col]").count() == 12
    page.locator(".plan-reset").click()
    assert page.locator(".pl-on-run").count() == 6
    page.select_option(".pl-published","")
    page.set_viewport_size({"width": 390, "height": 844})
    sticky(page, ".plan-matrix-wrap")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.locator(".pl-marks").evaluate_all(
        "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1 && b.scrollHeight<=b.clientHeight+1)")
    page.locator(".pl-search").fill("10090")
    assert rows.count() == 1
    page.locator('[data-plan-feature="silencer"]').click()
    source = held[10090]["features"]["silencer"][0]
    expect(page.locator("dialog")).to_contain_text(f"{source['n']:,} distinct intervals")
    expect(page.locator("dialog")).to_contain_text(f"{source['t']:,} positive 2-kb windows")
    page.locator('dialog a[href^="#view=annotations"]').click()
    expect(page.locator(".at-feature")).to_have_value("silencer")
    expect(page.locator(".at-species")).to_have_value("10090")
    assert page.locator("th[data-col]").count() == 12
    page.locator(".at-reset").click()
    sticky(page, ".at-scroll")
    assert not errors, errors
    b.close()
print("Verified selected species, task scope, source counts, filters, navigation and sticky headers.")
