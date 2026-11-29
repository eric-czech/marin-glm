"""Organism resolution changes rows, never the underlying task associations."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
D=json.loads((ROOT/'data/site-data.json').read_text());C=D['coverage']
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1920,'height':1080});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    url=(ROOT/'index.html').as_uri();page.goto(url);page.wait_for_selector('.coverage-dot')
    assert page.locator('.coverage-detail').input_value()=='clade'
    assert page.locator('.coverage-detail option').all_text_contents()==['Clade','Model species','Identified organisms']
    default=page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')
    for view,field in [('clade','clade'),('species','row'),('allSpecies','allSpeciesRow')]:
        page.locator('.coverage-detail').select_option(view)
        expected=set()
        for t in C['tasks']:
            rows={m[field] for m in t['mappings']}
            if 'synthetic' in rows and rows-{'synthetic','unknown'}:rows.remove('synthetic')
            expected|={(m[field],f,t['id']) for m in t['mappings'] if m[field] in rows for f in m['trainingComponents']}
        observed=set(map(tuple,page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')))
        assert observed==expected,(view,len(observed),len(expected))
        assert page.locator('tr[data-taxon]').count()==len(C['presentation']['views'][view]['rows'])
        assert page.locator('.coverage-matrix tbody .matrix-division').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon]').count()
        assert page.locator('.coverage-matrix tbody .matrix-group').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon]').count()
        assert not page.locator('.coverage-division,.coverage-section').count()
        assert not page.locator('a[href="undefined"],a[href="null"]').count()
    # Full names accompany the common names, rather than replacing them.
    page.locator('.coverage-detail').select_option('species')
    for key,scientific,common in [('mammalia-sp-9606','Homo sapiens','human'),('mammalia-sp-10090','Mus musculus','mouse'),('angiosperms-sp-3635','Gossypium hirsutum','cotton')]:
        row=page.locator(f'tr[data-taxon="{key}"] .matrix-organism')
        assert scientific in row.inner_text() and common in row.inner_text()
        assert 'ncbi.nlm.nih.gov' in row.locator('a').get_attribute('href')
    remainder=page.locator('[data-expand-organisms="eudicots"]');assert remainder.count()==1
    remainder.click();assert page.locator('.coverage-detail').input_value()=='allSpecies'
    assert page.locator('tr[data-taxon="eudicots-sp-51240"]').count()==1
    assert page.locator('tr[data-taxon="cyanobacteriota-sp-1148"] .matrix-organism').inner_text().count('Synechocystis')>=1
    hdv=page.locator('tr[data-taxon="ribozyviria-sp-12475"] .matrix-organism')
    assert hdv.locator('.organism-scientific').count()==0
    assert 'ncbi.nlm.nih.gov' in hdv.locator('a').get_attribute('href')
    page.locator('.coverage-detail').select_option('clade')
    assert page.locator('tr[data-taxon="angiosperms"]').count()==0
    assert page.locator('tr[data-taxon="angiosperms-unresolved"]').count()==0
    assert page.locator('tr[data-taxon="magnoliids"]').count()==1
    assert page.locator('tr[data-taxon="nymphaeales"]').count()==1
    assert page.locator('tr[data-taxon="monocots-other"]').count()==1
    assert 'Species not specified' not in page.locator('.coverage-matrix').inner_text()
    assert 'Species not identified' in page.locator('.coverage-matrix').inner_text()
    assert page.locator('tr[data-taxon="bacillariophyta"] .matrix-organism a').get_attribute('href').endswith('id=2836')
    assert page.locator('tr[data-taxon="pandanales"] .matrix-organism a').get_attribute('href').endswith('id=40550')
    details=page.locator('.matrix-taxonomy summary').first;details.click()
    assert page.locator('.matrix-taxonomy[open]').count()==1
    details.click()
    # Filtering and alternate resolutions in Evaluations do not change Plan.
    page.locator('.coverage-detail').select_option('allSpecies');page.locator('#suite').select_option('spliceai2-evals')
    page.locator('#navigation [data-view="plan"]').click();page.wait_for_selector('.plan-mark')
    observed=page.locator('.plan-mark').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')
    assert observed==default
    partial=page.locator('.plan-mark.partial');assert partial.count()>0
    partial.first.focus();assert 'Selected organisms:' in page.locator('.plan-tooltip').inner_text()
    construction=page.locator('.plan-construction-mark');assert construction.count()==1
    assert construction.get_attribute('data-plan-row')=='rodentia'
    construction.focus();assert 'mouse' in page.locator('.plan-tooltip').inner_text()
    assert 'rat' not in page.locator('.plan-tooltip').inner_text().split('Organisms:')[1].split('\n')[0]
    # Plan exposes the same three resolutions independently, preserving policy.
    for view in ['species','allSpecies','clade']:
        page.locator('.plan-organism-view').select_option(view)
        assert page.evaluate('new Set([...document.querySelectorAll(".plan-mark")].map(e=>e.dataset.planTask)).size')==len(C['tasks'])
        assert page.evaluate('new Set([...document.querySelectorAll(".plan-mark.chosen")].map(e=>e.dataset.planTask)).size')==381
        assert page.locator('tr[data-plan-row]').count()==len(C['presentation']['views'][view]['rows'])
        construction_row=page.locator('.plan-construction-mark').get_attribute('data-plan-row')
        assert construction_row==('rodentia' if view=='clade' else 'mammalia-sp-10090')
    # Index columns do not consume the entire phone viewport when scrolling.
    page.set_viewport_size({'width':390,'height':844});page.goto(url);page.wait_for_selector('.coverage-dot')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.locator('.coverage-scroll').evaluate('(e)=>e.scrollLeft=500')
    assert page.locator('.coverage-matrix tbody .matrix-organism').first.evaluate('(e)=>getComputedStyle(e).position')=='static'
    assert page.locator('.coverage-matrix tbody .matrix-division').first.evaluate('(e)=>getComputedStyle(e).position')=='sticky'
    assert not errors,errors
    browser.close()
print('All organism projections, source limits, index spans, Plan selection rollups and narrow-screen scrolling passed.')
