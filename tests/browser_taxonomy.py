"""Match every visible tree mark to the annotation matrix, also in the public build."""
import os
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
    browser = driver.chromium.launch(channel=os.environ.get('PLAYWRIGHT_CHROMIUM_CHANNEL'))
    page = browser.new_page(viewport={"width":1240,"height":820})
    page.route("https://example.org/**", serve)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("https://example.org/taxonomy/#branch=branch%3Amonocots")
    monocots=sum(c["branch"]=="monocots" for c in defs["taxa"].values())
    expect(page.locator(".tx-scope")).to_have_value("branch:monocots")
    expect(page.locator(".tx-group > .tx-taxon")).to_have_count(monocots)
    expect(page.locator(".tx > section").first).to_have_attribute("class", "tx-structure")
    structure = page.locator(".tx-structure")
    branches = Counter(defs["taxa"][s["taxon_id"]]["branch"] for s in taxa.values())
    divisions = Counter()
    domains = Counter()
    for branch, entry in defs["branches"].items():
        divisions[entry["division"]] += branches[branch]
    for division, entry in defs["divisions"].items():
        domains[entry["domain"]] += divisions[division]
    for level, counts in (("branch", branches), ("division", divisions), ("domain", domains)):
        rows = structure.locator(f"[data-overview-{level}]").evaluate_all(f"""nodes => Object.fromEntries(
          nodes.map(n=>[n.getAttribute('data-overview-{level}'),Number(
            n.querySelector('.tx-structure-count').textContent.replaceAll(',',''))]))""")
        assert rows == dict(counts), (level, rows)
    expect(structure).to_contain_text(f"{len(taxa):,} catalog species")
    grasses = page.locator(".tx-title[data-inspect=grasses]")
    tip = page.locator("#tx-tip")
    grasses.hover()
    assert tip.is_visible()
    assert grasses.get_attribute("title") is None
    expect(tip.locator(".tx-path")).to_have_text("Eukaryotes › Plants › Monocotyledons › Grasses")
    expect(grasses).to_have_text("Grasses")
    page.locator(".tx-parent").hover()
    assert tip.is_visible()
    expect(tip.locator(".tx-path")).to_have_text("Eukaryotes › Plants")
    grasses.click()
    expect(page.locator("dialog[open] .tx-path")).to_have_text("Eukaryotes › Plants › Monocotyledons › Grasses")
    expect(page.locator("dialog[open]")).to_contain_text("Rice")
    page.locator("dialog[open] .tx-mapping summary").click()
    expect(page.locator("dialog[open]")).to_contain_text("Poaceae")
    page.keyboard.press("Escape")
    page.locator(".tx-search input").fill("9606")
    assert page.locator('.tx-results [data-spec="9606"]').count()==0
    page.locator("[data-home]").click()
    assert page.locator(".tx-group").evaluate_all("gs=>new Set(gs.map(g=>g.dataset.domain)).size")==4
    expect(page.locator(".tx-group > .tx-taxon")).to_have_count(len(defs["taxa"]))
    expect(page.locator('.tx-scope option[value^="branch:"]')).to_have_count(0)
    expect(page.locator(".tx-legend")).to_contain_text("Domain › Division › Branch › Taxon › Species")
    expect(page.locator(".tx-title[data-inspect=other-angiosperms]")).to_have_text("Other angiosperms")
    reptiles = page.locator(".tx-title[data-inspect=reptiles]")
    expect(reptiles).to_have_text("Reptiles")
    reptiles.hover()
    assert tip.is_visible()
    expect(tip.locator(".tx-path")).to_have_text("Eukaryotes › Animals › Reptiles › Reptiles")
    reptiles.click()
    expect(page.locator("dialog[open]")).to_contain_text("Birds are grouped separately.")
    page.keyboard.press("Escape")
    expect(page.locator(".tx-overview")).to_contain_text("reserved")
    expect(page.locator(".tx-legend")).to_contain_text("Reserved relative")
    expect(page.locator(".tx-tree-note")).to_contain_text("held out of gLM pretraining")
    expect(page.locator(".tx-legend")).to_contain_text("No TimeTree match")
    missing = [v for v in taxa.values() if not v["placed"]]
    outside = [v for v in taxa.values() if v["placed"] and not v.get("owner")]
    assert all(not v.get("owner") for v in missing)
    if a.get("referenceRelease"):
        supported = sum(any(bands[1][0] for bands in v.get("referenceFeatures", {}).values()) for v in missing)
    else:
        supported = sum(any(a["symbols"][i]["cat"] in ("T1", "T2") for items in v["features"].values()
                        for i in items) for v in missing)
    overview = page.locator(".tx-overview")
    expect(overview).to_contain_text(f"{len(outside):,} outside all radii")
    expect(overview).to_contain_text(f"{len(missing):,} without a TimeTree match")
    expect(overview).to_contain_text(f"{supported:,} have T1 or T2")
    # Sample the rendered marks, not just the legend. Both styles must occur.
    colors = {str(t): "rest" if v["placed"] else "unmapped" for t,v in taxa.items() if not v.get("owner")}
    assert page.evaluate("""colors => {
      const seen=new Set(),style=getComputedStyle(document.querySelector('.tx'));
      for(const c of document.querySelectorAll('canvas.tx-marks')) for(const p of c.points){
        const kind=colors[p.t];
        if(!kind||p.size<6||seen.has(kind))continue;
        const g=c.getContext('2d'),m=g.getTransform();
        const rgb=g.getImageData(p.x*m.a,p.y*m.d,1,1).data.slice(0,3);
        const hex='#'+Array.from(rgb,x=>x.toString(16).padStart(2,'0')).join('');
        if(hex!==style.getPropertyValue('--'+kind).trim())return false;
        seen.add(kind);
      }
      return seen.size===2;
    }""", colors)
    page.goto("https://example.org/#view=taxonomy&subset=excluded")
    expect(page.locator("#tree-scope")).to_have_value("reserved")
    assert 'subset=reserved' in page.url
    for name,ok in checks.items():
        ids={t:v["taxon_id"] for t,v in taxa.items() if ok(v)}
        page.locator(".scope-trigger").click()
        page.locator(f'[data-scope="{name}"]').click()
        entries=page.locator("canvas.tx-marks").evaluate_all("""es=>es.flatMap(e=>
            e.points.map(p=>[p.t,e.closest('.tx-taxon').dataset.taxon]))""")
        assert len(entries)==len(ids) and dict(entries)==ids
        # Compare every pair to independently counted species from the same subset.
        stats = page.locator(".tx-overview .tx-rates, .tx-tree .tx-rates").evaluate_all("""els=>els.map(el=>{
          const parent=el.closest('.tx-taxon, .tx-group')||document.querySelector('.tx-tree');
          const taxa=parent.dataset.taxon?[parent.dataset.taxon]:
            [...parent.querySelectorAll('.tx-taxon')].map(c=>c.dataset.taxon);
          return [taxa,[...el.querySelectorAll('b')].map(b=>b.textContent)];
        })""")
        assert len(stats) == 1 + page.locator('.tx-group').count() + len(set(ids.values()))
        totals, reserved, unmapped = Counter(), Counter(), Counter()
        for t, k in ids.items():
            totals[k] += 1
            reserved[k] += bool(taxa[t].get("owner"))
            unmapped[k] += not taxa[t]["placed"]
        for taxon_ids, labels in stats:
            n = sum(totals[k] for k in taxon_ids)
            assert len(labels) == 2
            for counts, label in zip((reserved, unmapped), labels):
                pct = 100 * sum(counts[k] for k in taxon_ids) / n
                if 0 < pct < 0.1:
                    assert label == "<0.1%"
                else:
                    assert abs(float(label.rstrip("%")) - pct) <= 0.050001
        page.locator("#species-note a").click()
        expect(page.locator(".at-filter")).to_have_value(name)
        page.select_option(".at-view","taxa")
        rows=page.locator("[data-at-row]").evaluate_all("""rows=>Object.fromEntries(rows.map(
            r=>[r.dataset.atRow.slice(6),Array.from(r.querySelectorAll("[data-feature]"),e=>Number(e.innerText)||0)]))""")
        if a.get("referenceRelease"):
            counts=Counter((k,f) for t,k in ids.items() for f,bands in taxa[t].get("referenceFeatures",{}).items() if bands[2][0])
        else:
            counts=Counter((k,f) for t,k in ids.items() for f,items in taxa[t]["features"].items()
                       if any(a["symbols"][i]["cat"]!="T4" for i in items))
        assert {k:[counts[k,f] for f in a["features"]] for k in set(ids.values())}==rows
        page.goto("https://example.org/#view=taxonomy&subset="+name)
        expect(page.locator("#tree-scope")).to_have_value(name)
    page.goto("https://example.org/#view=taxonomy&subset=all&taxid=10090")
    expect(page.locator("dialog[open]")).to_contain_text("NCBI TaxID 10090")
    page.keyboard.press("Escape")
    canvas=page.locator('[data-taxon="glires"] canvas')
    point = canvas.evaluate("c => c.points.find(p => p.t === 10090)")
    canvas.hover(position={"x": point["x"], "y": point["y"]})
    assert tip.is_visible()
    expect(tip.locator(".tx-tip-name")).to_have_text("House mouse")
    expect(tip.locator(".tx-path")).to_have_text("Eukaryotes › Animals › Mammals › Glires")
    page.mouse.move(0, 0)
    expect(tip).to_be_hidden()
    canvas.focus()
    canvas.press("Home")
    expect(tip).to_be_visible()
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
