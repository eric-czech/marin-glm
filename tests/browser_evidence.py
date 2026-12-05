"""Check unique species, provider highlights, exclusion reasons and transfer disclosure."""

import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1480, "height": 940})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=annotations")
    row = page.locator('[data-at-row="focus-10090"]')
    cell = row.locator("[data-feature=cds]")
    expect(cell).to_have_text("1")
    if os.getenv("SCREEN"):
        page.locator(".at-main").screenshot(path=ROOT / "data/support/cache/grid.png")
    page.locator(".source-open").click()
    pick = page.locator(".source-picker")
    if os.getenv("SCREEN"):
        pick.screenshot(path=ROOT / "data/support/cache/picker.png")
    pick.locator("input").fill("carbon")
    carbon = pick.locator('[data-provider="Carbon-A"]')
    assert not carbon.locator('[data-lens="T1"]').count()
    carbon.locator('[data-lens="T2"]').click()
    expect(page.locator(".source-open")).to_contain_text("Carbon-A")
    expect(cell).to_have_text("1/1")
    page.locator(".source-clear").click()
    expect(page.locator(".at-matrix .at-other, .at-matrix [data-excluded]")).to_have_count(0)
    cell.click()
    page.locator(".excluded-list > summary").click()
    expect(page.locator(".excluded-list")).to_have_attribute("open", "")
    page.locator('.group-sources tr[data-provider=""] [data-lens="T4"]').click()
    expect(page.locator(".source-problems")).to_contain_text(
        "Why these records are withheld"
    )
    expect(page.locator(".excluded-list")).to_have_attribute("open", "")
    page.locator(".source-clear").click()
    page.locator(".at-search").fill("10090")
    page.locator(".source-open").click()
    expect(pick.locator('tr[data-provider=""] button[data-lens="T123"]')).to_have_text(
        "1"
    )
    page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".at-search").fill("Macaca mulatta")
    page.locator("[data-feature=cds]").first.click()
    expect(page.locator(".species-sources")).to_contain_text("Transferred from")
    page.locator(".at-reach > summary").click()
    for ev,head,total in [('T1','T1',67),('T1','T12',70),('T12','T1',363),('T12','T12',311)]:
        page.select_option(".eval-mode", ev)
        page.select_option(".reach-mode", head)
        assert page.locator('[data-supported-pairs]').evaluate_all("els=>els.reduce((s,e)=>s+Number(e.dataset.supportedPairs),0)")==total
    if (ROOT / "data/support/local/timetree/annotation-ages.js").exists():
        assert page.locator(".at-chart circle").count()==1162
    assert page.locator(".at-reach tbody tr").count() == 12
    page.set_viewport_size({"width": 390, "height": 800})
    page.locator(".source-open").click()
    assert pick.bounding_box()["width"] <= 390
    page.keyboard.press("Escape")
    page.goto((ROOT / "index.html").as_uri() + "#view=sources&sourceView=providers")
    expect(page.locator(".provider-row")).to_have_count(56)
    item = page.locator(".provider-row[data-provider=Phytozome]")
    item.locator("summary").first.click()
    expect(item).to_contain_text("spud.dual")
    expect(item.locator("option")).to_have_count(92)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.goto((ROOT / "index.html").as_uri() + "#view=plan")
    for mode, total in [("T1", 215), ("T12", 1162)]:
        page.select_option(".pl-tier", mode)
        got = page.evaluate(
            """k=>Object.values(annotationRecords).filter(s=>s.ncbi_taxid===s.owner).flatMap(
            s=>Object.values(s.features).map(items=>labelOptions(items,k)[0])
          ).filter(e=>e&&e.t>0).map(e=>e.provider)""",
            mode,
        )
        assert len(got) == total
        assert not set(got) & {"Carbon-A", "TOGA"}
        expect(page.locator(".pl-on-run")).to_have_count(6)
    page.goto(
        (ROOT / "index.html").as_uri()
        + "#view=sources&sourceView=providers&provider=SpudDB"
    )
    expect(page.locator(".provider-row[data-provider=Phytozome] .provider-release")).to_contain_text("SpudDB")
    page.locator(".provider-index input").fill("Phytozome")
    expect(page.locator(".provider-row")).to_have_count(1)
    assert not errors, errors
    browser.close()
