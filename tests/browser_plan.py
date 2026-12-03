"""Planning preserves default coverage and scopes the approved ID/OD policy."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
D=json.loads((ROOT/'data/site-data.json').read_text())
S={s['task_id']:s for s in D['policy_selections']}
with sync_playwright() as p:
    b=p.chromium.launch();page=b.new_page(viewport={'width':1920,'height':1080});errors=[];network=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
    url=(ROOT/'index.html').as_uri()
    page.goto(url);page.wait_for_selector('.plan-mark')
    assert page.locator('#navigation a').all_text_contents()==['Planning','Architecture','Evaluations','Annotations','Splits','Sources']
    assert page.locator('#navigation a[aria-current="page"]').inner_text()=='Planning'
    assert page.locator('#page-title').inner_text()=='Planning'
    assert 'Audit notes' not in page.locator('body').inner_text()
    assert page.locator('.policy-table tbody tr').count()==10
    assert '7 ID' in page.locator('.plan-summary').inner_text()
    assert '3 OD' in page.locator('.plan-summary').inner_text()
    assert '1 task requires input preparation' in page.locator('.plan-summary').inner_text()
    assert page.locator('.plan-construction-mark').count()==0

    page.locator('#navigation [data-view="architecture"]').click()
    page.get_by_role('heading',name='Architecture',exact=True).wait_for()
    tabs=page.locator('#section-navigation')
    assert tabs.locator('a').all_text_contents()==['Base language model','Genomic annotation classifier']
    assert page.locator('.base-architecture figure').count()==2
    tabs.get_by_text('Genomic annotation classifier').click()
    assert 'archView=classifier' in page.url
    assert page.locator('.head-architecture figure').is_visible()
    page.go_back()
    page.wait_for_selector('.base-architecture')
    assert page.locator('#coverage').is_hidden()

    page.locator('#navigation [data-view="annotations"]').click()
    page.get_by_role('heading',name='Annotations',exact=True).wait_for()
    assert page.get_by_role('button',name='Mammals, CDS, 11 of 11 matrix species with native evidence').is_visible()
    assert page.locator('#coverage').is_hidden()

    page.locator('#navigation [data-view="evaluations"]').click();page.wait_for_selector('.coverage-dot')
    expected=page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask,b.querySelector("svg").innerHTML,[...b.classList].filter(c=>c.startsWith("mode-")||["protein","panel"].includes(c)).sort().join(" ")])')
    expected_rows=page.locator('tr[data-taxon]').evaluate_all('(rs)=>rs.map(r=>r.dataset.taxon)')
    features=page.locator('[data-coverage-feature]').evaluate_all('(fs)=>fs.map(f=>f.dataset.coverageFeature)')
    headers=page.locator('.coverage-matrix [data-header-stage],.coverage-matrix [data-header-group]').evaluate_all('(hs)=>hs.map(h=>[h.textContent,h.colSpan])')
    # Evaluation filters cannot change the policy's starting projection.
    page.locator('#suite').select_option('spliceai2-evals')
    assert page.locator('.coverage-dot').count()<len(expected)
    page.locator('#navigation [data-view="plan"]').click();page.wait_for_selector('.plan-mark')
    observed=page.locator('.plan-mark').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask,b.querySelector("svg").innerHTML,[...b.classList].filter(c=>c.startsWith("mode-")||["protein","panel"].includes(c)).sort().join(" ")])')
    assert observed==expected
    assert page.locator('tr[data-plan-row]').evaluate_all('(rs)=>rs.map(r=>r.dataset.planRow)')==expected_rows
    assert page.locator('thead [data-plan-feature]').evaluate_all('(fs)=>fs.map(f=>f.dataset.planFeature)')==features
    assert page.locator('.plan-matrix [data-header-stage],.plan-matrix [data-header-group]').evaluate_all('(hs)=>hs.map(h=>[h.textContent,h.colSpan])')==headers
    assert page.locator('thead [data-plan-feature]').evaluate_all('(bs)=>bs.every(b=>b.scrollWidth<=b.clientWidth)')
    assert page.locator('#section-navigation a').all_text_contents()==['1. Define evaluation policy']

    metadata={t['id']:t for t in D['coverage']['tasks']}
    def selected_organisms(row,feature,tid):
        s=S.get(tid)
        if not s:return set()
        return {m['allSpeciesRow'] for m in metadata[tid]['mappings'] if m['clade']==row
                and any(a['component']==feature and a['protocol']==s['protocol_id']
                        and s['evaluation_id'] in a['collections'] for a in m['trainingAssignments'])}
    triples={(r,f,t) for r,f,t,*_ in expected}
    selected={(r,f,t) for r,f,t in triples if selected_organisms(r,f,t)}
    observed_chosen=set(map(tuple,page.locator('.plan-mark.chosen').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')))
    assert observed_chosen==selected
    assert {t for r,f,t in selected}==set(S)
    for distribution in ['ID','OD']:
        seen=set(map(tuple,page.locator(f'.plan-mark[data-selection="{distribution}"]').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')))
        assert seen=={(r,f,t) for r,f,t in selected if S[t]['distribution']==distribution}
    occupied={(r,f) for r,f,t in triples};covered={(r,f) for r,f,t in selected}
    partial={(r,f,t) for r,f,t in selected if selected_organisms(r,f,t)<{m['allSpeciesRow'] for m in metadata[t]['mappings'] if m['clade']==r and f in m['trainingComponents']}}
    assert set(map(tuple,page.locator('.plan-mark.partial').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')))==partial
    assert f'{len(covered)} of {len(occupied)}' in page.locator('.plan-summary').inner_text()
    assert not page.locator('.plan-mark[data-plan-feature="post-msa"].chosen').count()
    assert not page.locator('.plan-mark[data-plan-feature="post-text"].chosen').count()
    assert not page.locator('.plan-mark[data-plan-task="dnafoundation-tad"].chosen').count()
    assert page.locator('.plan-mark.policy-id').first.evaluate('(e)=>getComputedStyle(e).borderTopStyle')=='dashed'
    assert page.locator('.plan-mark.policy-od').first.evaluate('(e)=>getComputedStyle(e).borderTopStyle')=='solid'
    assert page.locator('.plan-phase').all_text_contents()==['Pretraining','Midtraining','Posttraining']
    clipped=page.locator('.plan-mark').evaluate_all('(bs)=>bs.filter(b=>{const r=b.getBoundingClientRect(),p=b.closest("td").getBoundingClientRect();return r.left<p.left||r.right>p.right||r.top<p.top||r.bottom>p.bottom}).length')
    assert clipped==0

    page.locator('.plan-mark[data-plan-task="evo-brca2"].chosen').first.focus()
    tooltip=page.locator('.plan-tooltip').inner_text()
    assert 'OD · Held-out task / assay reporting' in tooltip
    assert 'Carbon centered-window BRCA2 scoring' in tooltip
    assert 'prepare and verify' in tooltip
    page.locator('.plan-mark[data-plan-task="mrna-mrl-sample-egfp"].chosen').first.focus()
    assert 'target_mrl_egfp_unmod' in page.locator('.plan-tooltip').inner_text()
    page.locator('.policy-selection-details>summary').click()
    assert page.locator('.policy-table a[href*="huggingface.co/datasets/"]').count()==8
    assert page.locator('.policy-table a[href*="GSE270424"]').count()==1
    page.locator('.plan-selection-input[value="policy-evo-brca2"]').uncheck()
    assert not page.locator('.plan-mark[data-plan-task="evo-brca2"].chosen').count()
    assert '9 selected tasks' in page.locator('.plan-summary').inner_text()
    assert '2 OD' in page.locator('.plan-summary').inner_text()
    assert '0 tasks require input preparation' in page.locator('.plan-summary').inner_text()
    page.locator('.plan-reset').click()
    assert page.locator('.plan-mark.chosen').count()==len(selected)
    page.locator('.policy-table a[href*="task=carbon-clinvar-coding"]').click()
    page.wait_for_selector('.task-detail-cell');assert 'task=carbon-clinvar-coding' in page.url

    page.goto(url+'#view=sources');page.wait_for_selector('.model-table')
    assert page.locator('#section-navigation a').all_text_contents()==['Models','Papers','Projects']
    page.locator('#section-navigation a').nth(1).click();page.wait_for_selector('.paper-table')
    page.locator('#section-navigation a').nth(2).click();page.wait_for_selector('.project-table')
    for alias in ['models','papers','projects']:
        page.goto(url+'#view='+alias)
        assert page.locator('#navigation [aria-current="page"]').inner_text()=='Sources'
    page.goto(url+'#view=splits');page.wait_for_selector('[data-split-page="contamination"]')
    page.locator('#section-navigation a').nth(1).click()
    assert page.locator('[data-split-page="strategies"]').is_visible()
    page.locator('#section-navigation a').nth(2).click()
    assert page.locator('[data-split-page="checks"]').is_visible()
    page.reload();assert page.locator('[data-split-page="checks"]').is_visible()
    # Existing Plan URLs continue to work; removed Audit routes fall back to Planning.
    page.goto(url+'#view=audit');page.wait_for_selector('.plan-mark')
    assert page.locator('#page-title').inner_text()=='Planning'
    page.goto(url+'#task=carbon-clinvar-coding');page.wait_for_selector('.task-detail-cell')
    assert page.locator('#page-title').inner_text()=='Evaluations'
    page.goto(url+'#view=plan');page.wait_for_selector('.plan-mark')
    page.evaluate('window.scrollTo(0,0)')
    page.screenshot(path='/tmp/marin-glm-planning-desktop.png')
    page.set_viewport_size({'width':390,'height':844});page.goto(url);page.wait_for_selector('.plan-mark')
    assert page.locator('.plan-matrix-wrap').evaluate('(e)=>e.scrollWidth>e.clientWidth')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.locator('.policy-selection-details>summary').click()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.locator('.policy-table-wrap').evaluate('(e)=>e.scrollWidth>e.clientWidth')
    assert page.locator('.policy-label').evaluate_all('(es)=>es.every(e=>e.getBoundingClientRect().height<24)')
    page.screenshot(path='/tmp/marin-glm-planning-mobile.png')
    assert not errors,errors
    assert not network,network
    b.close()
print(f'Planning: exact default coverage preserved; 10 ID/OD selections scoped to source protocols; {len(covered)} / {len(occupied)} combinations selected; navigation, variants, links and mobile layout verified.')
