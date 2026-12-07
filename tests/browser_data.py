"""Verify the shipped Data page and the estimate and exact reference renderers."""

import os
import re
from itertools import product
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from site_payload import payload

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = (8192, 131072, 1048576)


def check_scenarios(page, totals, *, exact, full_labels=True):
    expect(page.locator(".volume tbody tr")).to_have_count(6)
    expect(page.get_by_role("columnheader", name="Windows" if exact else "Est. windows", exact=True)).to_have_count(1)
    expect(page.locator(".volume-note")).to_have_count(0 if exact else 1)
    for w, e, t in product(WIDTHS, (1, 2), (2, 3)):
        for name, val in zip(("width", "evalTier", "trainTier"), (w, e, t)):
            page.locator(f'label:has([name="{name}"][value="{val}"])').click()
        for keys, level, label in [(("ID", "OD"), e, "evalTier"), (("outside", "unmapped"), t, "trainTier")]:
            values = {}
            for key in keys:
                spec = totals[key][str(level)]
                values[key] = [spec["species"], *spec["counts"][str(w)], spec.get("total_species", 0)]
            values[label] = list(map(sum, zip(*values.values())))
            for key, (species, n, b, population) in values.items():
                cells = page.locator(f'.volume [data-group="{key}"] td')
                if exact:
                    expect(cells.first).to_have_text(f"{species:,} of {population:,}")
                else:
                    expect(cells.first).to_have_text(re.compile(rf"^{species:,}\s+of\s+"))
                for i, (v, unit) in enumerate(((n, "window"), (b, "token")), start=1):
                    expected = page.evaluate(
                        "x=>new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3}).format(x)", v
                    )
                    expect(cells.nth(i)).to_have_text(expected)
                    if full_labels:
                        full = ("" if exact else "Approximately ") + f"{v:,} {unit}" + ("" if v == 1 else "s")
                        for attr in ("aria-label", "title"):
                            expect(cells.nth(i)).to_have_attribute(attr, full)


def sample_volumes():
    volumes = {}
    for index, group in enumerate(("ID", "OD", "outside", "unmapped"), 1):
        volumes[group] = {}
        for tier in ((1, 2) if group in ("ID", "OD") else (2, 3)):
            species = 0 if group == "unmapped" and tier == 2 else tier
            counts = {}
            for width in WIDTHS:
                n = species * (index * 1048576 // width + 1)
                counts[str(width)] = [n, n * width - species]
            volumes[group][str(tier)] = {"species": species, "total_species": index + 3, "counts": counts}
    return volumes


def render_fixture(page, atlas, species=None):
    page.goto("about:blank")
    page.set_content('<main id="fixture"></main>')
    page.evaluate("v=>{window.annotationAtlas=v; window.matrixNumber=n=>n.toLocaleString('en-US')}", atlas)
    if species is not None:
        page.evaluate("v=>{window.annotationRecords=v}", species)
    page.add_script_tag(path=str(ROOT / "site/data.js"))
    page.evaluate("renderData(document.querySelector('main'))")


def check_fixtures(page):
    volumes = sample_volumes()
    release = {"version": "sample", "date": "2026-12-07"}
    render_fixture(page, {"referenceRelease": release, "volumes": volumes})
    check_scenarios(page, volumes, exact=True)
    expect(page.locator(".volume")).not_to_contain_text("estimate", ignore_case=True)

    # Omission of a denominator outside the default settings must invalidate the whole summary.
    del volumes["ID"]["1"]["total_species"]
    render_fixture(page, {"referenceRelease": release, "volumes": volumes})
    expect(page.get_by_role("alert")).to_contain_text("incomplete")
    expect(page.locator("table")).to_have_count(0)

    # A released v6 estimate has counts and uncertainty statistics. Species denominators
    # in this path still come from the Taxonomy records.
    species = {}
    for group, tiers in volumes.items():
        for v in tiers.values():
            v.pop("total_species", None)
            v.update({"missing": 0, "breadth": v["counts"], "measured": v["counts"]})
        top = max(map(int, tiers))
        last = 0
        for tier in sorted(map(int, tiers)):
            for i in range(last, tiers[str(tier)]["species"]):
                species[f"{group}-{i}"] = {
                    "role": group if group in ("ID", "OD") else None,
                    "placed": group == "outside",
                    "features": {"cds": [{"cat": f"T{tier}"}]},
                }
            last = tiers[str(tier)]["species"]
        assert last == tiers[str(top)]["species"]
    render_fixture(page, {"volumes": volumes}, species)
    check_scenarios(page, volumes, exact=False)

    # A release marker paired with legacy estimates must not make them appear exact.
    render_fixture(page, {"referenceRelease": release, "volumes": volumes}, species)
    expect(page.get_by_role("alert")).to_contain_text("incomplete")
    expect(page.locator("table")).to_have_count(0)


with sync_playwright() as driver:
    browser = driver.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHROMIUM_CHANNEL"))
    page = browser.new_page(viewport={"width": 1200, "height": 850})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=data")
    expect(page.locator("#page-title")).to_have_text("Data")
    atlas = payload("annotation-evidence")
    exact = atlas.get("referenceRelease") is not None
    check_scenarios(page, atlas["volumes"], exact=exact, full_labels=exact)
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        assert page.locator(".volume-table").evaluate("d=>d.scrollWidth<=d.clientWidth")
    page.set_viewport_size({"width": 1200, "height": 850})
    check_fixtures(page)
    assert not errors, errors
    browser.close()
print("Verified the shipped Data page, estimate and reference summaries, and incomplete-release handling.")
