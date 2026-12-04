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
    expect(page.locator("tr.group")).to_have_count(14)
    page.locator("#row-grasses").click()
    expect(page.locator("#branch")).to_have_value("land-plants")
    expect(page.locator(".panel")).to_contain_text("Rice")
    page.locator(".panel summary").click()
    expect(page.locator(".panel")).to_contain_text("Poaceae")
    page.locator("#search").fill("9606")
    page.locator("#results button").first.click()
    expect(page.locator(".hit")).to_contain_text("NCBI TaxID 9606")
    page.locator("#branch").select_option("viruses")
    expect(page.locator("tr.group")).to_have_count(2)
    page.goto("https://example.org/taxonomy/#unit=grasses")
    expect(page.locator("#branch")).to_have_value("monocots")
    assert page.evaluate("""async ()=>{
      const {loadRegistry}=await import('./registry.mjs');
      const reg=await loadRegistry();
      const changed=reg.checkNcbiLineage(9606,[2759,33090,3193,58023,58024,3398,4447,4479,9606]);
      return changed.status==='review' && changed.suggested==='grasses' &&
        reg.byTaxid.get(9606).clade==='primates' && reg.counts({branch:'viruses'}).evals===11;
    }""")
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    browser.close()
print("Verified taxonomy navigation, descendants, species links and NCBI mapping.")
