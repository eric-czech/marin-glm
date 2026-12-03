"""Organism resolution changes rows, never the underlying task associations."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
D=json.loads((ROOT/'data/site-data.json').read_text());C=D['coverage']
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1920,'height':1080});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    url=(ROOT/'index.html').as_uri();page.goto(url+'#view=evaluations');page.wait_for_selector('.coverage-dot')
    assert page.locator('.coverage-detail').input_value()=='clade'
    assert page.locator('.coverage-detail option').all_text_contents()==['Species & groups','Taxonomy groups','Identified organisms']
    default=page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')
    for view,field in [('clade','projectRow'),('units','unitRow'),('allSpecies','allSpeciesRow')]:
        page.locator('.coverage-detail').select_option(view)
        expected=set()
        for t in C['tasks']:
            rows={m[field] for m in t['mappings']}
            if 'synthetic' in rows and rows-{'synthetic','unknown'}:rows.remove('synthetic')
            expected|={(m[field],f,t['id']) for m in t['mappings'] if m[field] in rows for f in m['trainingComponents']}
        observed=set(map(tuple,page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')))
        assert observed==expected,(view,len(observed),len(expected))
        assert page.locator('tr[data-taxon]').count()==len({r for r,_,_ in expected})
        rails=page.locator('.coverage-matrix tbody .matrix-domain')
        assert rails.evaluate_all('(es)=>es.map(e=>e.dataset.domain)')==['Eukaryotes','Bacteria','Archaea','Viruses','']
        assert rails.evaluate_all('(es)=>es.reduce((n,e)=>n+e.rowSpan,0)')==len({r for r,_,_ in expected})
        assert page.locator('.coverage-matrix tbody .matrix-division').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon]').count()
        assert page.locator('.coverage-matrix tbody .matrix-group').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon] .matrix-organism:not(.wide)').count()
        assert not page.locator('.coverage-division,.coverage-section,a[href="undefined"],a[href="null"]').count()
    page.locator('.coverage-detail').select_option('clade')
    assert page.locator('tr[data-taxon="focus-9606"]').count()==1
    assert page.locator('tr[data-taxon="focus-10090"]').count()==1
    animals=next(r for r in C['projectIndex']['rows'] if 9913 in r['ids'])
    rid=animals['id']
    assert 9823 in animals['ids']
    toggle=page.locator(f'button[data-expand-organisms="{rid}"]')
    toggle.click()
    assert page.locator('.coverage-matrix .matrix-domain').evaluate_all('(es)=>es.reduce((n,e)=>n+e.rowSpan,0)')==page.locator('tr[data-taxon]').count()
    leaf=C['projectIndex']['species']['9913']['id']
    cell=page.locator(f'.coverage-dot[data-row="{leaf}"]').first
    assert cell.is_visible()
    cell.click()
    page.reload()
    assert toggle.get_attribute('aria-expanded')=='true'
    assert cell.is_visible()
    page.goto(url+'#view=annotations')
    assert page.locator('[data-at-row="focus-10090"] [data-feature="CDS"]').inner_text()=='1'
    page.select_option('.at-filter','focal')
    page.select_option('.at-view','units')
    assert page.locator('tr[data-at-row]').count()==85
    page.select_option('.at-view','allSpecies')
    assert page.locator('tr[data-at-row]').count()==170
    page.select_option('.at-filter','ref')
    assert page.locator('tr[data-at-row]').count()==231
    page.locator('.at-search').fill('10090')
    assert page.locator('tr[data-at-row]').count()==1
    assert page.locator('.at-matrix .domain-name').inner_text()=='Eukaryotes'
    assert not page.locator('.at-matrix .matrix-domain span').count()
    page.locator('button[data-feature="Enhancer"]').click()
    assert 'Villar' in page.locator('.at-info').inner_text()
    page.locator('.at-info button[data-pick]').last.evaluate('(b)=>b.click()')
    assert page.locator('.at-species').count()==1
    page.set_viewport_size({'width':390,'height':844})
    page.locator('.at-reset').click()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.locator('.at-scroll').evaluate('(e)=>e.scrollWidth>e.clientWidth')
    assert not errors,errors
    browser.close()
print('Verified all task contributions in all three views, drill-down, species scopes and annotation filters.')
