"""Exercise the release-only views with placed, provider-only and published-only coverage."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = "matrix-controls project-index coverage splits plan evidence annotations taxonomy data sidebar app".split()
# Keep production taxonomy, source metadata and published mappings. Replace placement
# summaries in memory for two mammals so their exact totals can be checked by hand.
FIXTURE = """
atlasData.referenceRelease={version:'fixture',date:'2026-12-07'};
for(const s of Object.values(atlasData.species)){
  s.referenceFeatures={};
  if(s.detail)for(const items of Object.values(s.detail.features))for(const e of items)e.accepted=null;
}
for(const sym of atlasData.symbols)sym.accepted=false;
const mouse=atlasData.species[10090], source=mouse.detail;
const provider=e=>source.releases[e.release].provider;
const cds=source.features.cds, mark=(rows,providerName,tier,n)=>{
  const e=rows.find(e=>e.cat===tier&&provider(e)===providerName);
  if(!e)throw Error('Missing fixture provider '+providerName);
  e.accepted=n;
};
mark(cds,'GENCODE','T1',0);
mark(cds,'Ensembl','T2',13);
mark(cds,'RefSeq','T2',7);
mark(source.features.rrna,'GENCODE','T2',1);
mouse.referenceFeatures={cds:[[0,0],[15,9],[15,9]],rrna:[[0,0],[1,0],[1,0]]};
const panda=atlasData.species[9646];
panda.referenceFeatures={cds:[[2,1],[2,1],[2,1]]};
panda.features.cds=[...panda.features.cds,atlasData.symbols.push({provider:'RefSeq',cat:'T1',accepted:true})-1];
"""


def document(exact):
    shipped = (ROOT / "index.html").read_text()
    begin = "elements.forEach(el=>el.remove());"
    head = shipped.split(begin, 1)[0] + begin
    scripts = "\n".join((ROOT / "site" / (name + ".js")).read_text() for name in SCRIPTS)
    return head + (FIXTURE if exact else "") + "\n" + scripts + "\n</script></body></html>"


with sync_playwright() as driver:
    browser = driver.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHROMIUM_CHANNEL"))
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("https://release.example/**", lambda r: r.fulfill(content_type="text/html", body=document(True)))
    page.route("https://baseline.example/**", lambda r: r.fulfill(content_type="text/html", body=document(False)))

    def mouse_plan(url):
        page.goto(url + "/#view=plan")
        page.locator(".pl-search").fill("10090")
        expect(page.locator("[data-plan-row]")).to_have_count(1)
        return sorted(page.locator("[data-plan-test]").evaluate_all(
            "xs=>xs.map(x=>[x.closest('button').dataset.planFeature,x.dataset.planTest])"
        ))

    baseline = mouse_plan("https://baseline.example")
    assert baseline and mouse_plan("https://release.example") == baseline
    cds = page.locator('[data-plan-feature="cds"]')
    enhancer = page.locator('[data-plan-feature="enhancer"]')
    rrna = page.locator('[data-plan-feature="rrna"]')
    expect(cds).to_have_attribute("data-cat", "T2")
    expect(cds.locator(".pl-value")).to_have_attribute("title", "T1 + T2 · Project reference · 15 distinct intervals · 9 positive 2-kb windows")
    expect(rrna.locator(".pl-value")).to_contain_text("0")
    assert enhancer.locator("[data-plan-test]").count() > 0
    expect(enhancer.locator(".pl-empty")).to_have_text("–")
    expect(page.locator(".pl-gain")).to_contain_text("1 species × feature cells")
    enhancer.click()
    expect(page.locator("dialog[open]")).to_contain_text("0 distinct intervals · 0 positive 2-kb windows")
    expect(page.locator("dialog[open]")).to_contain_text("Published")
    page.keyboard.press("Escape")
    cds.click()
    expect(page.locator("dialog[open] .source-card")).to_have_count(2)
    expect(page.locator("dialog[open]")).to_contain_text("13 accepted source assertions")
    expect(page.locator("dialog[open]")).not_to_contain_text("Largest coverage")
    page.keyboard.press("Escape")
    page.select_option(".pl-tier", "T1")
    expect(page.locator(".pl-gain")).to_contain_text("0 species × feature cells")
    expect(cds.locator(".pl-empty")).to_have_text("–")

    page.goto("https://release.example/#view=annotations&species=10090&element=cds")
    expect(page.locator(".species-sources")).to_contain_text("15 distinct intervals · 9 positive 2-kb windows")
    expect(page.locator(".at-evidence")).to_contain_text("Provider only · 0 assertions placed")
    expect(page.locator(".at-evidence")).to_contain_text("Provider only · no reference placement available")
    page.select_option(".at-view", "allSpecies")
    page.locator(".at-search").fill("10090")
    expect(page.locator("[data-at-row]")).to_have_count(1)
    cell = page.locator('button[data-feature="cds"]')
    expect(cell).to_have_text("1")
    expect(cell.locator('[data-swatch="T2"]')).to_have_count(1)
    expect(page.locator('button[data-feature="enhancer"]')).to_have_text("–")
    expect(page.locator('.group-sources [data-provider="GENCODE"]')).to_have_count(0)
    expect(page.locator('.group-sources [data-provider="Ensembl"] [data-lens="T2"]')).to_have_text("1")
    expect(page.locator('.group-sources [data-provider="RefSeq"] [data-lens="T2"]')).to_have_text("1")
    page.locator('.group-sources [data-provider="RefSeq"] [data-lens="T2"]').click()
    expect(cell).to_contain_text("1/1")
    expect(page.locator('.source-open')).to_contain_text("RefSeq")
    page.goto("https://release.example/#view=taxonomy&taxid=10090")
    expect(page.locator('dialog[open] [data-class="cds"] b')).to_have_text("T2")
    expect(page.locator('dialog[open] [data-class="enhancer"] b')).to_have_text("—")
    expect(page.locator('dialog[open] [data-class="rrna"] b')).to_have_text("T2")
    page.goto("https://release.example/#view=taxonomy&taxid=9646")
    expect(page.locator('dialog[open] [data-class="cds"] b')).to_have_text("T1")
    assert not errors, errors
    browser.close()
print("Verified release coverage across Annotations, Planning and Taxonomy, including published-only cells.")
