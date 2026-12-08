"""Check page navigation, scroll tracking and the live annotation outline."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

url = (Path(__file__).resolve().parents[1] / 'index.html').as_uri()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': 1280, 'height': 720})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    nav = page.locator('#section-navigation')
    current = nav.locator('[aria-current=location]')
    toggle = page.locator('#outline-toggle')

    def visit(route):
        page.goto(url + '#view=' + route)
        expect(page.locator('#navigation [aria-current=page]')).to_have_attribute(
            'data-view', route.split('&')[0])

    def button(label):
        return nav.get_by_role('button', name=label, exact=True)

    visit('architecture&archView=classifier')
    assert nav.locator('button').all_text_contents() == [
        'Model design', 'Model implementation', 'Model code']
    assert page.locator('.head-architecture .arch-brief').count() == 0
    expect(page.get_by_text('Phylogenetic influence.', exact=True)).to_be_visible()
    sketch = page.locator('.head-architecture > .head-code')
    full = page.locator('.head-full')
    expect(sketch.locator('pre')).to_be_visible()
    expect(sketch.locator('.py-keyword').first).to_have_text('def')
    expect(full.locator('pre')).to_be_hidden()
    full.locator('summary').click()
    expect(full.locator('pre')).to_be_visible()
    expect(full.locator('.py-keyword').first).to_have_text('from')
    full.locator('summary').click()
    button('Model code').click()
    expect(current).to_have_text('Model code')
    button('Model design').focus()
    page.keyboard.press('Enter')
    expect(current).to_have_text('Model design')
    assert page.evaluate('document.activeElement.textContent') == 'Model design'
    for title in ('Model code','Model implementation','Model design'):
        page.get_by_role('heading',name=title,exact=True).evaluate('e=>e.scrollIntoView()')
        expect(current).to_have_text(title)
    toggle.click()
    expect(nav).to_be_hidden()
    page.reload()
    expect(nav).to_be_hidden()
    toggle.click()
    expect(nav).to_be_visible()

    visit('annotations')
    page.locator('.at-feature').select_option('enhancer')
    evidence = nav.get_by_role('button',name='Enhancer evidence')
    evidence.click()
    expect(page.locator('.at-info h4').first).to_have_text('Enhancer evidence')
    button('ID & OD selections').click()
    assert page.locator('.at-policy').evaluate('e => e.open')
    button('Annotation coverage').click()
    expect(page.locator('.at-feature')).to_have_value('enhancer')
    visit('sources&sourceView=papers')
    button('2025').click()
    expect(current).to_have_text('2025')
    visit('evaluations&evalView=derived')
    button('Planned published evaluations and protocols').click()
    assert page.locator('.policy-selection-details').evaluate('e => e.open')
    visit('reports&report=splits&splitSection=contamination')
    button('Genomic span overlap').click()
    expect(current).to_have_text('Genomic span overlap')
    visit('evaluations')
    page.locator('#search').fill('mouse')
    nav.get_by_role('link',name='Tasks').click()
    expect(page.locator('#search')).to_have_value('mouse')
    expect(button('Coverage matrix')).to_have_count(0)

    visit('architecture&archView=classifier')
    page.set_viewport_size({'width': 375, 'height': 760})
    expect(nav).to_be_hidden()
    toggle.click()
    page.keyboard.press('Escape')
    expect(toggle).to_be_focused()
    expect(nav).to_be_hidden()
    toggle.click()
    button('Model code').click()
    expect(nav).to_be_hidden()
    expect(page.locator('#outline-location')).to_have_text('Model code')
    assert page.evaluate('document.activeElement.getBoundingClientRect().top') >= toggle.bounding_box()['height']
    toggle.click()
    nav.get_by_role('link',name='Base language model').click()
    expect(page.locator('.base-architecture')).to_be_visible()
    expect(nav).to_be_hidden()
    assert nav.locator('button').all_text_contents() == ['Model design', 'Model implementation']
    assert page.locator('.base-architecture details, .base-architecture pre').count() == 0
    expect(page.get_by_role('heading', name='Experimental directions')).to_be_visible()
    for width in (320,375,961,1001,1200):
        page.set_viewport_size({'width':width,'height':760})
        assert page.locator('.lm-block').evaluate_all('els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)')
        assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    assert not errors, errors
    browser.close()
    print('Sections, scroll tracking, disclosure jumps, filters and mobile sidebar passed.')
