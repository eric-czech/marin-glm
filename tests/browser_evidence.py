"""Check unique species, provider highlights, exclusion reasons and transfer disclosure."""

import os
from site_payload import payload, features
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.environ.get('PLAYWRIGHT_CHROMIUM_CHANNEL'))
    page = browser.new_page(viewport={"width": 1480, "height": 940})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=annotations")
    row = page.locator('[data-at-row="focus-10090"]')
    cell = row.locator("[data-feature=cds]")
    a=payload("annotation-evidence")
    exact=bool(a.get("referenceRelease"))
    mouse=a["species"]["10090"]
    if exact:
        placed=(mouse.get("referenceFeatures",{}).get("cds") or [[0,0]]*3)[2][0]
        expect(cell).to_have_text("1" if placed else "–")
    else:
        expect(cell).to_have_text("1")
    if os.getenv("SCREEN"):
        page.locator(".at-main").screenshot(path=ROOT / "data/support/cache/grid.png")
    page.locator(".source-open").click()
    pick = page.locator(".source-picker")
    if os.getenv("SCREEN"):
        pick.screenshot(path=ROOT / "data/support/cache/picker.png")
    if exact:
        expect(pick.locator('[data-lens="T4"]')).to_have_count(0)
        accepted=[e for e in features(10090).get("cds",[]) if (e.get("accepted") or 0)>0]
        if accepted:
            e=accepted[0]
            pick.locator('tr[data-provider="'+e['provider']+'"] [data-lens="'+e['cat']+'"]').click()
            expect(cell).to_have_text("1/1")
            page.locator(".source-clear").click()
        else:
            page.keyboard.press("Escape")
        cell.click()
        expect(page.locator(".species-sources")).to_contain_text("Project reference")
    else:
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
        expect(page.locator(".excluded-list")).to_contain_text("Excluded")
        expect(page.locator(".excluded-list")).to_have_attribute("open", "")
        page.locator(".source-clear").click()
    page.locator(".at-search").fill("10090")
    expect(page.locator("tr[data-at-row]")).to_have_count(1)
    page.locator(".source-open").click()
    all_tiers=pick.locator('tr[data-provider=""] button[data-lens="T123"]')
    if exact and not any(bands[2][0] for bands in mouse.get("referenceFeatures",{}).values()):
        expect(all_tiers).to_have_count(0)
    else:
        expect(all_tiers).to_have_text("1")
    page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".at-search").fill("9544")
    expect(page.locator("tr[data-at-row]")).to_have_count(1)
    page.locator("[data-feature=cds]").first.click()
    expect(page.locator(".species-sources")).to_contain_text("Donor species")
    page.locator(".at-policy > summary").click()
    expect(page.locator(".at-policy")).to_contain_text("TimeTree")
    page.set_viewport_size({"width": 390, "height": 800})
    page.locator(".source-open").click()
    assert pick.bounding_box()["width"] <= 390
    page.keyboard.press("Escape")
    page.goto((ROOT / "index.html").as_uri() + "#view=sources&sourceView=providers")
    expect(page.locator(".provider-row")).to_have_count(len(payload("annotation-evidence")["providers"]))
    expect(page.locator(".provider-group")).to_have_count(4)
    expect(page.locator(".tier-cases")).to_contain_text("Yo Kikuchi")
    for rule, feature in [("C.junction", "Intron"), ("ref.triple", "CDS")]:
        case = page.locator(f'.tier-case:has([data-rule-link="{rule}"])')
        expect(case.locator(".case-features")).to_have_text(feature)
    for tier in payload("annotation-evidence")["tiers"]:
        page.locator(f".tier-guide [data-tier='{tier['id']}']").click()
        expect(page.locator(".tier-case")).to_have_count(len(tier["examples"]))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator('[data-rule-link="exclude.partial"][data-source="Carbon-A"]').click()
    expect(page.locator('.provider-row[data-provider="Carbon-A"] [data-rule="exclude.partial"]')).to_be_focused()
    page.locator(".provider-group:has([data-provider=Phytozome]) > summary").click()
    item = page.locator(".provider-row[data-provider=Phytozome]")
    item.locator("summary").first.click()
    expect(item).to_contain_text("spud.dual")
    assert item.locator('a').count()>0
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.goto((ROOT / "index.html").as_uri() + "#view=evaluations&evalView=derived")
    a=payload("annotation-evidence")
    for mode in ["T1","T12"]:
        page.select_option(".pl-tier", mode)
        if exact:
            expected=sum(bands[len(mode)-2][0]>0 for s in a["species"].values() if s.get("selected")
                         for bands in s.get("referenceFeatures",{}).values())
        else:
            expected=sum(any(e["cat"] in {"T"+c for c in mode[1:]} and e.get("n") for e in items)
                         for s in a["species"].values() if s.get("selected")
                         for items in s["detail"]["features"].values())
        expect(page.locator(".pl-anno")).to_have_count(expected)
        expect(page.locator(".pl-on-run")).to_have_count(len(a["planning"]["runFeatures"]))
    page.goto((ROOT / "index.html").as_uri()
        + "#view=sources&sourceView=providers&provider=Phytozome&species=4113&release=191fcb93590912da718c")
    expect(page.locator(".provider-row[data-provider=Phytozome] .provider-release")).to_contain_text("SpudDB")
    page.locator(".provider-index input").fill("Phytozome")
    expect(page.locator(".provider-row")).to_have_count(1)
    assert not errors, errors
    browser.close()
