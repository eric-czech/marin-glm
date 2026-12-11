"""Check that frozen headers cover exactly the row index during two-axis scrolling."""

from pathlib import Path

from playwright.sync_api import sync_playwright

URL = (Path(__file__).resolve().parents[1] / "index.html").as_uri()


def check(browser):
    page = browser.new_page(viewport={"width": 430, "height": 880})
    for view, selector in (("evaluations&evalView=derived", ".at-scroll"),
                           ("annotations", ".at-scroll"), ("evaluations", ".coverage-scroll")):
        page.goto(URL + "#view=" + view + "&taxonDetail=branches")
        wrap = page.locator(selector)
        for width in (430, 640, 720, 780, 781, 920):
            page.set_viewport_size({"width": width, "height": 880})
            result = wrap.evaluate("""async w=>{
                // Allow the Evaluations column sizer to run after a resize.
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                const rect=e=>e.getBoundingClientRect(), q=s=>w.querySelector(s);
                const origin=rect(w).left+w.clientLeft, top=rect(w).top+w.clientTop;
                const rows=['.matrix-organism:not(.wide)','.matrix-organism.wide']
                    .map(s=>q('tbody '+s)).filter(Boolean);
                // A hidden Branch column can still contribute one pixel on narrow screens.
                const close=(a,b)=>Math.abs(a-b)<=1;
                for(const x of [0,65,w.scrollWidth/2,w.scrollWidth]){
                    w.scrollLeft=x; w.scrollTop=320;
                    const rail=rect(q('thead .matrix-rail-head')), header=rect(q('thead .matrix-organism'));
                    const domain=rect(q('tbody .matrix-domain'));
                    const tagHead=rect(q('thead .matrix-tag-head'));
                    const tag=rect(q('tbody .matrix-tag'));
                    if(!close(tagHead.left,domain.right)||!close(tagHead.left,tag.left)||
                        !close(tagHead.right,tag.right)||!close(tagHead.top,top))
                        return ['tag rail',x,tagHead.left,domain.right,tag.left,tagHead.right,tag.right];
                    if(!close(rail.left,origin)||!close(rail.right,domain.right)||!close(rail.top,top))
                        return ['rail',x,rail.left,origin,rail.right,domain.right,rail.top,top];
                    if(!close(header.top,top)||!rows.length)return ['header',x,header.top,top];
                    for(const row of rows){
                        if(!close(header.right,rect(row).right))
                            return ['edge',x,header.right,rect(row).right];
                    }
                }
            }""")
            assert result is None, (browser.browser_type.name, view, width, result)
    page.close()


with sync_playwright() as driver:
    engines = [driver.chromium]
    if Path(driver.webkit.executable_path).exists():
        engines.append(driver.webkit)
    for engine in engines:
        browser = engine.launch()
        check(browser)
        browser.close()
        print(f"Verified frozen matrix corners in {engine.name}.")
