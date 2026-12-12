"""Check the Data disclosures and all twelve table scenarios against the shipped summary."""

import os
from itertools import product
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from site_payload import payload

ROOT = Path(__file__).resolve().parents[1]
atlas = payload("annotation-evidence")
totals = atlas["volumes"]
groups = list(totals["ID"]["2"]["by_division"])


def check_reference_volumes(page):
    fixture = {"referenceRelease": {"version": "fixture"},
               "volumes": totals, "taxonomy": atlas["taxonomy"]}
    page.goto("about:blank")
    page.set_content('<main></main>')
    page.evaluate("""v=>{window.annotationAtlas=v;
        window.matrixNumber=n=>n.toLocaleString('en-US');
        window.taxonomyScopeCue=()=>'';}""", fixture)
    page.add_script_tag(path=str(ROOT / "site/data.js"))
    page.evaluate("renderData(document.querySelector('main'),s=>s)")
    expect(page.get_by_role("columnheader", name="Windows", exact=True)).to_have_count(1)
    expect(page.locator(".volume-note")).to_have_count(0)
    page.locator('[data-toggle="ID"]').click()
    division = groups[0]
    expect(page.locator(f'#volume-ID-taxa [data-taxon="{division}"]')).to_be_visible()
    width = "8192"
    n, b = totals["ID"]["2"]["by_division"][division]["counts"][width]
    cells = page.locator(f'#volume-ID-taxa [data-taxon="{division}"] td')
    expect(cells.nth(1)).to_have_attribute("title", f"{n:,} window" + ("" if n == 1 else "s"))
    expect(cells.nth(2)).to_have_attribute("title", f"{b:,} token" + ("" if b == 1 else "s"))
    page.evaluate("""division=>{
      delete annotationAtlas.volumes.ID[1].by_division[division];
      renderData(document.querySelector('main'),s=>s);
    }""", division)
    expect(page.get_by_role("alert")).to_contain_text("incomplete")
    expect(page.locator("table")).to_have_count(0)

with sync_playwright() as driver:
    browser = driver.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHROMIUM_CHANNEL"))
    page = browser.new_page(viewport={"width": 1200, "height": 850})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "index.html").as_uri() + "#view=data")
    expect(page.locator("#page-title")).to_have_text("Data")
    expect(page.locator(".volume-parent:visible")).to_have_count(6)
    expect(page.locator(".volume-breakdown:visible")).to_have_count(0)
    first = page.get_by_role("button", name="Derived evaluations", exact=True)
    first.focus()
    first.press("Enter")
    expect(first).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#volume-evalTier-taxa tr:visible")).to_have_count(len(groups))
    first.press("Space")
    expect(first).to_have_attribute("aria-expanded", "false")
    expect(page.locator(".volume-breakdown:visible")).to_have_count(0)
    for button in page.locator(".volume-toggle").all():
        button.click()
        expect(button).to_have_attribute("aria-expanded", "true")
    for w, e, t in product((8192, 131072, 1048576), (1, 2), (2, 3)):
        for name, val in zip(("width", "evalTier", "trainTier"), (w, e, t)):
            page.locator(f'label:has([name="{name}"][value="{val}"])').click()
        expect(page.locator(".volume-breakdown:visible")).to_have_count(6)
        expected = {}
        for keys, level, label in [(('ID', 'OD'), e, 'evalTier'), (('outside', 'unmapped'), t, 'trainTier')]:
            def by_row(key, group):
                spec = totals[key][str(level)]
                if group is not None:
                    spec = spec['by_division'][group]
                return [spec['species'], spec['total_species'], *spec['counts'][str(w)]]

            for group in [None, *groups]:
                values = {key: by_row(key, group) for key in keys}
                values[label] = list(map(sum, zip(*values.values())))
                for key, metrics in values.items():
                    selector = f'[data-group="{key}"]' if group is None else f'#volume-{key}-taxa [data-taxon="{group}"]'
                    expected[selector] = metrics
        rendered = page.locator(".volume table").evaluate('''(table, rows)=>{
            const compact = new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3});
            const integer = new Intl.NumberFormat('en-US');
            return Object.entries(rows).flatMap(([key,[species,total,windows,tokens]])=>{
                const cells = table.querySelector(key).cells;
                const actual = Array.from(cells).slice(1).map(c=>c.textContent.trim());
                const expected = [`${integer.format(species)} of ${integer.format(total)}`, compact.format(windows), compact.format(tokens)];
                return String(actual)===String(expected) ? [] : [key, actual, expected];
            });
        }''', expected)
        assert not rendered, (w, e, t, rendered)
    for group in groups:
        heading = page.locator(f'#volume-unmapped-taxa [data-taxon="{group}"] th')
        assert heading.evaluate('(node) => node.firstChild.textContent') == atlas['taxonomy']['divisions'][group]['label']
        notes = atlas['taxonomy']['metadata']['nodes'].get('division:' + group, {}).get('notes', [])
        expect(heading.locator('.taxonomy-scope-cue')).to_have_count(int(bool(notes)))
    for width in (390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        assert page.locator(".volume-table").evaluate("d=>d.scrollWidth<=d.clientWidth")
    page.set_viewport_size({"width": 1200, "height": 850})
    check_reference_volumes(page)
    assert not errors, errors
    browser.close()
print("All Data scenarios and taxonomic disclosures verified.")
