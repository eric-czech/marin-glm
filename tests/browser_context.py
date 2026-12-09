"""Context features remain consistent across the matrix, filters and task protocols."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
DATA=json.loads((ROOT/'data/support/cache/site-data.json').read_text())
tasks={t['id']:t for t in DATA['coverage']['tasks']}
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={'width':1920,'height':1080})
    page.on('pageerror',lambda e:errors.append(str(e)))
    url=(ROOT/'index.html').as_uri()
    page.goto(url+'#view=evaluations');page.wait_for_selector('.coverage-dot')
    assert page.locator('.coverage-feature').count()==22
    assert page.locator('.coverage-phase').all_text_contents()==['Pretraining','Midtraining','Posttraining']
    assert page.locator('.coverage-matrix thead tr').count()==3
    structural=page.locator('.coverage-dot[data-feature="post-rna-structure"]')
    assert set(structural.evaluate_all('(es)=>es.map(e=>e.dataset.coverageTask)'))=={'aido-rna-inverse-folding','beacon-structural-imputation'}
    for tid,model in [('aido-rna-inverse-folding','AIDO.RNA'),('beacon-structural-imputation','BEACON-B')]:
        page.locator(f'.coverage-dot[data-feature="post-rna-structure"][data-coverage-task="{tid}"]').focus()
        page.wait_for_function('(model)=>!document.querySelector(".coverage-tooltip").hidden && document.querySelector(".coverage-tooltip").textContent.includes(model)',arg=model)
    assert page.locator('[data-coverage-feature="post-msa"]').count()==1
    msa=page.locator('.coverage-dot[data-feature="post-msa"][data-coverage-task="evo-brca1"]')
    msa.first.focus();page.wait_for_function('!document.querySelector(".coverage-tooltip").hidden')
    assert 'CENO-P' in page.locator('.coverage-tooltip').inner_text()
    assert 'MSA-conditioned' in page.locator('.coverage-tooltip').inner_text()
    assert page.locator('.coverage-dot[data-feature="pre-chromatin"][data-coverage-task="ceno-tad"]').count()>0
    assert page.locator('.coverage-dot[data-feature="mid-genomic"][data-coverage-task="ceno-tad-attention"]').count()>0
    assert page.locator('.coverage-dot[data-feature="post-expression"][data-coverage-task="ntv3-tracks-rna"]').count()>0
    assert page.locator('.coverage-dot[data-feature="mid-genomic"][data-coverage-task="ntv3-tracks-rna"]').count()==0
    page.locator('.coverage-feature-detail').select_option('individual')
    page.select_option('#region','context-retrieval')
    assert page.locator('[data-coverage-feature="whole"]').count()==1
    expected={tid for tid,t in tasks.items() if 'context-retrieval' in t['features']}
    dots=page.locator('.coverage-dot[data-feature="whole"]')
    assert set(dots.evaluate_all('(ds)=>ds.map(d=>d.dataset.coverageTask)'))==expected
    assert page.locator('.coverage-dot[data-coverage-task="ceno-niah"][data-row="synthetic"]').count()==1
    assert page.locator('.coverage-dot[data-coverage-task="evo-deg"][data-row="archaea-unresolved"][data-feature="whole"]').count()==0
    for tid,phrase in [('evo-deg','Gene-only'),('ceno-tad-attention','checkpoint'),
                       ('ntv3-tracks-rna','Test whether prediction improves with more context'),('spliceai-sites-coding','separately trained')]:
        page.locator(f'.coverage-dot[data-feature="whole"][data-coverage-task="{tid}"]').first.focus()
        page.wait_for_function('(phrase)=>!document.querySelector(".coverage-tooltip").hidden && document.querySelector(".coverage-tooltip").textContent.includes(phrase)',arg=phrase)
        assert 'Protocol' in page.locator('.coverage-tooltip').inner_text()
    page.goto(url+'#view=evaluations&mode=tasks&region=context-retrieval&perPage=250')
    page.wait_for_selector('.compact-task-row')
    assert set(page.locator('.compact-task-row').evaluate_all('(rs)=>rs.map(r=>r.dataset.id)'))==expected
    page.goto(url+'#view=evaluations&mode=tasks&region=context-retrieval&population=archaea')
    page.wait_for_function('document.querySelector("nav a[aria-current=page]") !== null')
    assert page.locator('.compact-task-row[data-id="evo-deg"]').count()==0
    page.goto(url+'#view=evaluations&task=spliceai-sites-coding');page.wait_for_selector('.task-detail-row')
    detail=page.locator('.task-detail-row:not([hidden])')
    assert 'Protocol-specific feature' in detail.inner_text()
    protocol=detail.locator('.protocol').filter(has=page.locator('h4',has_text='SpliceAI flanking-context architecture comparison'))
    assert protocol.locator('.protocol-feature a.citation').count()==1
    assert 'architecture and training differ' in protocol.inner_text()
    # The detailed biological view retains the original protocol classification.
    page.goto(url+'#view=evaluations&featureDetail=individual&region=context-retrieval');page.wait_for_selector('.coverage-dot')
    assert set(page.locator('.coverage-dot[data-feature="whole"]').evaluate_all('(ds)=>ds.map(d=>d.dataset.coverageTask)'))==expected
    page.goto(url+'#view=evaluations');page.wait_for_selector('.coverage-dot');page.mouse.move(0,0)
    page.screenshot(path='/tmp/marin-glm-context.png')
    assert not errors,errors
    browser.close()
print('Context classification, population scope, protocol citations and both feature views passed.')
