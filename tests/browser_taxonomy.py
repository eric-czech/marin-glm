"""Check parent branch navigation and the read-only NCBI mapping in the public registry."""
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def serve(route):
    path = ROOT / urlparse(route.request.url).path.strip("/")
    if path.is_dir():
        path = path / "index.html"
    if path.is_file():
        route.fulfill(path=str(path))
    else:
        route.abort()


with sync_playwright() as driver:
    browser = driver.chromium.launch()
    page = browser.new_page()
    page.route("https://example.org/**", serve)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("https://example.org/taxonomy/#branch=land-plants")
    expect(page.locator(".tx-clade")).to_have_count(14)
    page.locator(".tx-title[data-inspect=grasses]").click()
    expect(page.locator("dialog[open]")).to_contain_text("Rice")
    page.locator("dialog[open] .tx-mapping summary").click()
    expect(page.locator("dialog[open]")).to_contain_text("Poaceae")
    page.keyboard.press("Escape")

    page.locator(".tx-search input").fill("9606")
    page.locator(".tx-results button").first.click()
    expect(page.locator("dialog[open]")).to_contain_text("NCBI TaxID 9606")
    page.keyboard.press("Escape")
    expect(page.locator("[data-species='9606']")).to_be_visible()
    page.locator("[data-home]").click()
    expect(page.locator(".tx-group")).to_have_count(7)
    assert page.locator(".tx-group").evaluate_all("els=>new Set(els.map(e=>e.dataset.domain)).size") == 4
    expect(page.locator(".tx-clade")).to_have_count(87)
    expect(page.locator("[data-focal=true]")).to_have_count(170)
    expect(page.locator(".tx-leaf")).to_have_count(1711)
    assert page.evaluate("""()=>{
        const marks=[...document.querySelectorAll('.tx-leaf')];
        return new Set(marks.map(b=>b.dataset.species)).size===Object.keys(annotationRecords).length &&
          marks.every(b=>!b.textContent && b.getAttribute('aria-label') &&
            annotationRecords[b.dataset.species].clade_id===b.closest('.tx-clade').dataset.clade);
    }""")
    mouse=page.locator("[data-species='10090']")
    mouse.hover()
    expect(page.locator(".tx-tip")).to_contain_text("House mouse")
    expect(page.locator(".tx-tip")).to_contain_text("10 Myr")
    expect(page.locator(".tx-tip [data-swatch]")).to_have_count(12)
    mouse.focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator(".tx-tip")).to_contain_text("relative")
    page.keyboard.press("Escape")
    expect(page.locator(".tx-tip")).to_be_hidden()
    expect(page.locator(".tx-leaf[data-role]:not([data-role=''])")).to_have_count(399)
    assert page.evaluate("""()=>{
        const s=annotationRecords, ids=Array.from(document.querySelectorAll('.tx-leaf[data-role]:not([data-role=""])'),
                                                   el=>Number(el.dataset.species));
        return new Set(ids).size===399 && ids.every(t=>s[t].owner) &&
               ids.filter(t=>s[t].supplement).length===2 && ids.filter(t=>s[t].screenOnly).length===95;
    }""")
    overview=page.locator(".tx-overview")
    expect(overview).to_contain_text("303 of 1,500 held out")
    expect(overview).to_contain_text("1,616 reviewed")
    page.locator(".tx-pool").select_option("dated")
    expect(overview).to_contain_text("398 of 24,753 held out")
    expect(page.locator("[data-species='62337']")).to_have_attribute("data-inside","false")
    for pool in ("head","headPlus"):
        page.locator(".tx-pool").select_option(pool)
        n=page.evaluate("id=>Object.values(annotationRecords).filter(speciesScopes.find(s=>s.id===id).match).length",pool)
        expect(overview).to_contain_text(f"{n:,} retained")

    assert page.evaluate("""async ()=>{
      const reg=await taxonomySearch;
      const changed=reg.checkNcbiLineage(9606,[2759,33090,3193,58023,58024,3398,4447,4479,9606]);
      return changed.status==='review' && changed.suggested==='grasses' &&
        reg.byTaxid.get(9606).clade==='primates' && reg.counts({branch:'viruses'}).evals===11 &&
        Object.entries(annotationAtlas.decisions).every(([k,d])=>
          reg.members.get(k).filter(r=>r.dated).length===d.dated);
    }""")
    page.locator(".tx-pool").select_option("reviewed")
    page.locator(".tx-sort").select_option(index=1)
    assert page.evaluate("""()=>Array.from(document.querySelectorAll('.tx-group')).every(g=>{
        const pct=Array.from(g.querySelectorAll('.tx-impact b'),b=>parseFloat(b.textContent));
        return pct.every((v,i)=>!i||v<=pct[i-1]);
    })""")
    for width in (1440,1280,1242,1241,930,830,730,390,320):
        page.set_viewport_size({"width":width,"height":844})
        assert page.evaluate("""()=>{
          const frame=document.querySelector('.tx-frame');
          frame.scrollIntoView();
          const groups=[...document.querySelectorAll('.tx-group')];
          return document.documentElement.scrollWidth<=innerWidth && frame.scrollWidth<=frame.clientWidth+1 &&
            groups.every(el=>el.getClientRects().length===1);
        }"""),width
        if width==1440:
            assert page.locator(".tx-frame").bounding_box()["height"] < 900
    # A named list provides larger tap targets for the same species on phones.
    page.locator(".tx-title[data-inspect=primates]").click()
    page.locator(".tx-list summary").click()
    page.locator(".tx-list [data-spec='9606']").click()
    expect(page.locator("#tx-title")).to_have_text("Human")
    page.keyboard.press("Escape")

    page.locator(".tx-branch").select_option("viruses")
    expect(page.locator(".tx-clade")).to_have_count(2)
    expect(page.locator(".tx-leaf")).to_have_count(11)
    page.goto("https://example.org/taxonomy/#unit=grasses")
    expect(page.locator("#tx-title")).to_have_text("Grasses")
    page.keyboard.press("Escape")
    # Compare every clade and feature directly with the Annotations matrix.
    totals=page.evaluate("""()=>Object.fromEntries(Array.from(document.querySelectorAll('.tx-title'),b=>{
      b.click();
      const d=document.querySelector('.tx-dialog');
      const v=[...d.querySelectorAll('tr td:last-child')].map(td=>Number(td.textContent));
      d.close();
      return ['clade-'+b.dataset.inspect,v];
    }))""")
    mouse.click()
    page.locator(".tx-links [data-class='3utr']").click()
    expect(page.locator(".at-species")).to_have_value("10090")
    expect(page.locator(".at-feature")).to_have_value("3utr")
    page.locator(".at-view").select_option("clades")
    counts=page.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('[data-at-row]')].map(
      tr=>[tr.dataset.atRow,[...tr.querySelectorAll('.at-value')].map(b=>Number(b.textContent)||0)]))""")
    assert len(counts)==87 and counts==totals
    assert not errors, errors
    browser.close()
print("Verified taxonomy navigation, descendants, species links and NCBI mapping.")
