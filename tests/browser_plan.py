"""Check the focal-species union, both annotation measures and scoped published tasks."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
data = ROOT / "data"
atlas = json.loads((data / "support/cache/annotation-atlas.json").read_text())
choices = json.loads((data / "support/cache/site-data.json").read_text())["policy_selections"]
plan = json.loads((data / "support/site/planning-features.json").read_text())
mapping = plan["tasks"]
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
    assert metrics == [3 if element=='.plan-matrix-wrap' else 2, True, True, True], metrics


with sync_playwright() as driver:
    b = driver.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 920})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=plan")
    rows = page.locator("tr[data-taxid]")
    assert sorted(rows.evaluate_all("rr=>rr.map(r=>+r.dataset.taxid)")) == sorted(held)
    assert page.locator(".pl-on-run").count() == len(choices) == 6
    def published(t, outcome):
        return page.locator(f'.pl-test[data-ncbi-taxid="{t}"][data-plan-feature="{outcome}"]')

    cells = page.locator(".pl-test")
    initial = cells.all_text_contents()
    assert len(initial) == 67
    expect(page.locator(".pl-summary")).to_contain_text("32 published tests across 28 species")
    expect(page.locator(".pl-summary")).to_contain_text("81 species × test combinations")
    page.locator(".pl-next").click()
    assert page.locator(".plan-matrix-wrap").evaluate("w=>w.scrollLeft>500")
    page.locator(".pl-back").click()
    assert page.locator(".plan-matrix-wrap").evaluate("w=>w.scrollLeft===0")
    for t,outcome,value,detail in [
        (9685,"splice-sites","2","FELCA"),
        (10090,"enhancer-calls","1","242 test sequences"),
        (10090,"enhancer-design","1","Mouse cell types"),
        (4577,"promoter-design","1 · R","Native reference only"),
        (4577,"coding-structure","1","10 catalog entries counted together"),
        (3702,"region-class","1","broad ncRNA"),
        (4081,"lncrna-classification","1","2 catalog entries counted together"),
        (4081,"enhancer-design","R","no species assignments"),
    ]:
        cell = published(t, outcome)
        expect(cell).to_have_text(value)
        cell.click()
        expect(page.locator("dialog")).to_contain_text(detail)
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
    ] + [c["id"] for c in plan["columns"]]
    assert page.locator("[data-block]").all_text_contents()==["Derived evals","Published evals"]
    assert page.locator('[data-block="Derived"]').get_attribute("colspan")=="12"
    assert page.locator('[data-block="Published"]').get_attribute("colspan")=="19"
    assert "◆" not in page.locator(".plan").inner_text()
    assert page.locator('td[data-group="published"] .pl-anno').count()==0
    assert page.locator('td:not([data-group="published"]) .pl-test').count()==0
    page.select_option(".pl-tier","T1")
    assert cells.all_text_contents()==initial
    page.select_option(".pl-tier","T12")
    page.locator(".pl-search").fill("4081")
    assert page.locator('[data-block="Published"]').get_attribute("colspan")=="4"
    assert page.locator('[data-col="lncrna"]').count()==1
    assert page.locator('th[data-group="published"][data-col]').all_text_contents()==["Region class","Label probes","Enhancer design","lncRNA vs mRNA"]
    page.locator(".pl-search").fill("")
    assert page.locator(".pl-view option").all_text_contents() == [
        "Species + Clade · 90 rows", "Clade · 85 rows", "Species · 172 rows"
    ]
    for view,title,n in [("mixed","Species + Clade",90),("clades","Clade",85)]:
        page.select_option(".pl-view",view)
        assert page.locator("tr[data-plan-row]").count() == n
        assert page.locator("thead .matrix-organism").inner_text() == title
        assert sorted(cells.all_text_contents()) == sorted(initial)
        assert page.locator(".pl-on-run").count() == 6
        assert page.locator(".pl-pair button").evaluate_all(
            "bs=>bs.every(b=>b.scrollWidth<=b.clientWidth+1)")
    for s in choices:
        cell = page.locator(f'.pl-pair.{s["distribution"]} [data-ncbi-taxid="{s["species_ncbi_taxid"]}"][data-plan-feature="{mapping[s["task_id"]]}"]')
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
    assert cells.all_text_contents()==initial
    page.select_option(".pl-published", "run")
    assert rows.count() == 5
    assert '5 species' in page.locator('.pl-stage option:checked').text_content()
    assert page.locator("[data-col]").count()>15
    for s in choices:
        cell = page.locator(
            f'[data-taxid="{s["species_ncbi_taxid"]}"] [data-plan-feature="{mapping[s["task_id"]]}"]'
        )
        assert cell.text_content() == ("2" if s["species_ncbi_taxid"]==4932 else "1")
        cell.click()
        expect(page.locator("dialog")).to_contain_text(s["scope"])
        page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".policy-selection-details>summary").click()
    for box in page.locator(".plan-selection-input").all():
        box.uncheck()
    assert page.locator(".pl-on-run").count() == 0 and rows.count() == 172
    assert cells.all_text_contents()==initial
    assert '0 species' in page.locator('.pl-published option[value=run]').text_content()
    page.select_option(".pl-published","run")
    assert rows.count()==0
    assert page.locator('[data-block="Published"]').count()==0
    assert '12 derived features.' in page.locator('.plan .matrix-notes').inner_text()
    assert page.locator("[data-col]").count() == 12
    page.locator(".plan-reset").click()
    assert page.locator(".pl-on-run").count() == 6
    page.select_option(".pl-published","")
    page.set_viewport_size({"width": 390, "height": 844})
    sticky(page, ".plan-matrix-wrap")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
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
