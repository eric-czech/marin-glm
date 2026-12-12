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

    visit('taxonomy&taxonomySection=species-tree')
    overview = page.locator('#tx-structure-heading')
    species_tree = page.locator('#tx-tree-heading')
    assert nav.get_by_role('link').all_text_contents() == ['Overview', 'Species tree']
    assert nav.locator('button').count() == 0
    expect(species_tree).to_be_focused()
    expect(current).to_have_text('Species tree')
    page.locator('.tx-sort').select_option('Highest % reserved')
    page.locator('.tx-scope').select_option('division:plants')
    nav.get_by_role('link', name='Overview').click()
    expect(overview).to_be_focused()
    expect(current).to_have_text('Overview')
    assert 'taxonomySection=overview' in page.url
    assert 'branch=division%3Aplants' in page.url
    expect(page.locator('.tx-sort')).to_have_value('Highest % reserved')
    nav.get_by_role('link', name='Species tree').click()
    expect(species_tree).to_be_focused()
    expect(page.locator('.tx-scope')).to_have_value('division:plants')
    assert 'taxonomySection=species-tree' in page.url
    page.go_back()
    expect(overview).to_be_focused()
    visit('taxonomy&taxonomySection=overview')
    expect(overview).to_be_focused()
    expect(current).to_have_text('Overview')
    page.set_viewport_size({'width':375,'height':760})
    toggle.click()
    nav.get_by_role('link', name='Species tree').click()
    expect(species_tree).to_be_focused()
    expect(nav).to_be_hidden()
    expect(page.locator('#outline-location')).to_have_text('Species tree')
    assert species_tree.bounding_box()['y'] >= toggle.bounding_box()['height']
    page.set_viewport_size({'width':1280,'height':720})

    visit('annotations')
    page.locator('.at-feature').select_option('enhancer')
    evidence = nav.get_by_role('button',name='Enhancer evidence')
    evidence.click()
    expect(page.locator('.at-info h4').first).to_have_text('Enhancer evidence')
    button('ID & OD selections').click()
    assert page.locator('.at-policy').evaluate('e => e.open')
    nav.get_by_role('link',name='Annotation coverage',exact=True).click()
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
    expect(page.locator('.base-architecture .lm-figure')).to_have_count(2)
    for width in (320,375,961,1001,1200):
        page.set_viewport_size({'width':width,'height':760})
        assert page.locator('.lm-block').evaluate_all('els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)')
        assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    assert not errors, errors
    browser.close()
    print('Sections, scroll tracking, disclosure jumps, filters and mobile sidebar passed.')
