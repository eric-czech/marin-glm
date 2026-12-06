"""Match every visible tree mark to the annotation matrix, also in the public build."""
from pathlib import Path
from collections import Counter
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
from site_payload import payload

ROOT = Path(__file__).resolve().parents[1]
a = payload("annotation-evidence")
defs = a["taxonomy"]
taxa = {int(t):v for t,v in a["species"].items()}
checks = dict(all=lambda s:True, selected=lambda s:s.get("selected"),
              reserved=lambda s:s.get("owner"), unplaced=lambda s:not s["placed"],
              evalOnly=lambda s:not s["annotated"])


def serve(route):
    path = ROOT / urlparse(route.request.url).path.strip("/")
    if path.is_dir(): path = path / "index.html"
    if path.is_file(): route.fulfill(path=str(path))
    else: route.abort()


with sync_playwright() as driver:
    browser = driver.chromium.launch()
    page = browser.new_page(viewport={"width":1240,"height":820})
    page.route("https://example.org/**", serve)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("https://example.org/taxonomy/#branch=land-plants")
    land=sum(c["branch"]=="land-plants" or "land-plants" in defs["branches"][c["branch"]]["ancestors"]
             for c in defs["clades"].values())
    expect(page.locator(".tx-clade")).to_have_count(land)
    page.locator(".tx-title[data-inspect=grasses]").click()
    expect(page.locator("dialog[open]")).to_contain_text("Rice")
    page.locator("dialog[open] .tx-mapping summary").click()
    expect(page.locator("dialog[open]")).to_contain_text("Poaceae")
    page.keyboard.press("Escape")
    page.locator(".tx-search input").fill("9606")
    assert page.locator('.tx-results [data-spec="9606"]').count()==0
    page.locator("[data-home]").click()
    assert page.locator(".tx-group").evaluate_all("gs=>new Set(gs.map(g=>g.dataset.domain)).size")==4
    expect(page.locator(".tx-clade")).to_have_count(len(defs["clades"]))
    expect(page.locator(".tx-overview")).to_contain_text("reserved")
    expect(page.locator(".tx-legend")).to_contain_text("Reserved relative")
    expect(page.locator("#page-description")).to_contain_text("held out of gLM pretraining")
    page.goto("https://example.org/#view=taxonomy&subset=excluded")
    expect(page.locator("#tree-scope")).to_have_value("reserved")
    assert 'subset=reserved' in page.url
    for name,ok in checks.items():
        ids={t:v["clade_id"] for t,v in taxa.items() if ok(v)}
        page.locator(".scope-trigger").click()
        page.locator(f'[data-scope="{name}"]').click()
        entries=page.locator("canvas.tx-marks").evaluate_all("""es=>es.flatMap(e=>
            e.points.map(p=>[p.t,e.closest('.tx-clade').dataset.clade]))""")
        assert len(entries)==len(ids) and dict(entries)==ids
        page.locator("#species-note a").click()
        expect(page.locator(".at-filter")).to_have_value(name)
        page.select_option(".at-view","clades")
        rows=page.locator("[data-at-row]").evaluate_all("""rows=>Object.fromEntries(rows.map(
            r=>[r.dataset.atRow.slice(6),Array.from(r.querySelectorAll("[data-feature]"),e=>Number(e.innerText)||0)]))""")
        counts=Counter((k,f) for t,k in ids.items() for f,items in taxa[t]["features"].items()
                       if any(a["symbols"][i]["cat"]!="T4" for i in items))
        assert {k:[counts[k,f] for f in a["features"]] for k in set(ids.values())}==rows
        page.goto("https://example.org/#view=taxonomy&subset="+name)
        expect(page.locator("#tree-scope")).to_have_value(name)
    page.goto("https://example.org/#view=taxonomy&subset=all&taxid=10090")
    expect(page.locator("dialog[open]")).to_contain_text("NCBI TaxID 10090")
    page.keyboard.press("Escape")
    canvas=page.locator('[data-clade="glires"] canvas')
    canvas.focus()
    canvas.press("Home")
    expect(page.locator(".tx-tip")).to_be_visible()
    canvas.press("ArrowRight")
    canvas.press("Enter")
    expect(page.locator("dialog[open]")).to_contain_text("Strongest annotation evidence")
    page.keyboard.press("Escape")
    page.set_viewport_size({"width":390,"height":844})
    page.locator(".tx-search input").fill("Homo sapiens")
    page.locator(".tx-results button").first.click()
    expect(page.locator("dialog[open]")).to_contain_text("NCBI TaxID 9606")
    page.locator(".tx-links [data-class=cds]").click()
    expect(page.locator(".at-species")).to_have_value("9606")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors,errors
    browser.close()
print("Taxonomy and Annotations agree for all five subsets and all feature cells.")
