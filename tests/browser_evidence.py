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
    assert not carbon.locator('[data-lens="Curated"]').count()
    carbon.locator('[data-lens="Predicted"]').click()
    expect(page.locator(".source-open")).to_contain_text("Carbon-A")
    expect(cell).to_have_text("1/1")
    page.locator(".source-clear").click()
    row.locator('[data-excluded="cds"]').click()
    expect(page.locator(".source-problems")).to_contain_text("Why evidence was excluded")
    expect(page.locator(".excluded-list")).to_have_attribute("open", "")
    page.locator(".at-search").fill("10090")
    page.locator(".source-open").click()
    expect(pick.locator('tr[data-provider=""] button[data-lens="Usable"]')).to_have_text("1")
    page.keyboard.press("Escape")
    page.locator(".at-reset").click()
    page.locator(".at-search").fill("Macaca mulatta")
    page.locator("[data-feature=cds]").first.click()
    expect(page.locator(".species-sources")).to_contain_text("Transferred from")
    page.locator(".at-reach > summary").click()
    page.select_option(".reach-mode", "Usable")
    assert page.locator(".at-reach tbody tr").count() == 12
    page.set_viewport_size({"width": 390, "height": 800})
    page.locator(".source-open").click()
    assert pick.bounding_box()["width"] <= 390
    page.keyboard.press("Escape")
    assert not errors, errors
    browser.close()
