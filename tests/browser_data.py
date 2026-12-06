"""Check all twelve control combinations against the shipped summary."""

from itertools import product
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from site_payload import payload

ROOT = Path(__file__).resolve().parents[1]
totals = payload("annotation-evidence")["volumes"]
with sync_playwright() as driver:
    browser = driver.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 850})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=data")
    expect(page.locator("#page-title")).to_have_text("Data")
    expect(page.locator(".volume tbody tr")).to_have_count(6)
    for w, e, t in product((8192, 131072, 1048576), (1, 2), (2, 3)):
        for name, val in zip(("width", "evalTier", "trainTier"), (w, e, t)):
            page.locator(f'label:has([name="{name}"][value="{val}"])').click()
        for keys, level, label in [(("ID", "OD"), e, "evalTier"), (("outside", "unmapped"), t, "trainTier")]:
            values = {}
            for key in keys:
                spec = totals[key][str(level)]
                values[key] = [spec["species"], *spec["counts"][str(w)]]
            values[label] = list(map(sum, zip(*values.values())))
            for key, (species, n, b) in values.items():
                cells = page.locator(f'.volume [data-group="{key}"] td')
                expect(cells.first).to_contain_text(f"{species:,}")
                for i, v in enumerate((n, b), start=1):
                    expected = page.evaluate(
                        "x=>new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3}).format(x)",
                        v,
                    )
                    expect(cells.nth(i)).to_have_text(expected)
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        assert page.locator(".volume-table").evaluate("d=>d.scrollWidth<=d.clientWidth")
    assert not errors, errors
    browser.close()
print("All Data scenarios and totals verified.")
