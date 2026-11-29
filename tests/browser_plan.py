"""Policy selection changes borders, never default coverage associations."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
D=json.loads((ROOT/'data/site-data.json').read_text())
with sync_playwright() as p:
    b=p.chromium.launch();page=b.new_page(viewport={'width':1920,'height':1080});errors=[];network=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:network.append(r.url) if r.url.startswith(('http:','https:')) else None)
    url=(ROOT/'index.html').as_uri()
    page.goto(url);page.wait_for_selector('.coverage-dot')
    expected=page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask,b.querySelector("svg").innerHTML,[...b.classList].filter(c=>c.startsWith("mode-")||["protein","panel"].includes(c)).sort().join(" ")])')
    expected_rows=page.locator('tr[data-taxon]').evaluate_all('(rs)=>rs.map(r=>r.dataset.taxon)')
    features=page.locator('[data-coverage-feature]').evaluate_all('(fs)=>fs.map(f=>f.dataset.coverageFeature)')
    headers=page.locator('.coverage-matrix [data-header-stage],.coverage-matrix [data-header-group]').evaluate_all('(hs)=>hs.map(h=>[h.textContent,h.colSpan])')
    # Current evaluation filters must not leak into the policy projection.
    page.locator('#suite').select_option('spliceai2-evals')
    assert page.locator('.coverage-dot').count()<len(expected)
    page.locator('#navigation [data-view="plan"]').click();page.wait_for_selector('.plan-mark')
    observed=page.locator('.plan-mark').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask,b.querySelector("svg").innerHTML,[...b.classList].filter(c=>c.startsWith("mode-")||["protein","panel"].includes(c)).sort().join(" ")])')
    assert observed==expected
    assert page.locator('tr[data-plan-row]').evaluate_all('(rs)=>rs.map(r=>r.dataset.planRow)')==expected_rows
    assert page.locator('thead [data-plan-feature]').evaluate_all('(fs)=>fs.map(f=>f.dataset.planFeature)')==features
    assert page.locator('.plan-matrix [data-header-stage],.plan-matrix [data-header-group]').evaluate_all('(hs)=>hs.map(h=>[h.textContent,h.colSpan])')==headers
    assert page.locator('thead [data-plan-feature]').evaluate_all('(bs)=>bs.every(b=>b.scrollWidth<=b.clientWidth)')
    assert page.locator('#section-navigation a').count()==len(D['plan_steps'])==1
    assert page.locator('#section-navigation a[aria-current="page"]').inner_text()=='1. Define evaluation policy'
    selections={r['evaluation_id'] for r in D['policy_collections'] if r['selected']}
    individuals={r['task_id'] for r in D['policy_tasks']}
    decisions={(r['evaluation_id'],r['task_id']):r for r in D['policy_task_decisions']}
    memberships={t['id']:{m['evaluation_id'] for m in D['evaluation_tasks'] if m['task_id']==t['id']} for t in D['tasks']}
    metadata={t['id']:t for t in D['coverage']['tasks']}
    protocol_scopes={}
    for s in D['policy_protocols']:protocol_scopes.setdefault((s['evaluation_id'],s['task_id']),set()).add(s['protocol_id'])
    def selected_organisms(row,feature,tid):
        result=set()
        for m in metadata[tid]['mappings']:
            if m['clade']!=row:continue
            if tid in individuals:result.add(m['allSpeciesRow']);continue
            for a in m['trainingAssignments']:
                if a['component']!=feature:continue
                for eid in set(a['collections'])&selections:
                    if (eid,tid) in protocol_scopes and a['protocol'] not in protocol_scopes[eid,tid]:continue
                    s=decisions.get((eid,tid))
                    if s is None:result.add(m['allSpeciesRow']);continue
                    if not s['eligible']:continue
                    rs=json.loads(s['rows_json']) if s['rows_json'] else None;fs=json.loads(s['features_json']) if s['features_json'] else None
                    if (rs is None or m['allSpeciesRow'] in rs) and (fs is None or feature in fs):result.add(m['allSpeciesRow'])
        return result
    def chosen(row,feature,tid):return bool(selected_organisms(row,feature,tid))
    triples={(r,f,t) for r,f,t,*_ in expected}
    selected={(r,f,t) for r,f,t in triples if chosen(r,f,t)}
    observed_chosen=set(map(tuple,page.locator('.plan-mark.chosen').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')))
    assert observed_chosen==selected
    occupied={(r,f) for r,f,t in triples};covered={(r,f) for r,f,t in selected}
    members={}
    for t in metadata.values():
        for m in t['mappings']:members.setdefault(m['clade'],set()).add(m['allSpeciesRow'])
    planned={(row,c['feature_id']) for c in D['policy_constructions'] for row,ids in members.items() if ids&set(json.loads(c['rows_json']))}-covered
    partial={(r,f,t) for r,f,t in selected if selected_organisms(r,f,t)<{m['allSpeciesRow'] for m in metadata[t]['mappings'] if m['clade']==r and f in m['trainingComponents']}}
    assert set(map(tuple,page.locator('.plan-mark.partial').evaluate_all('(bs)=>bs.map(b=>[b.dataset.planRow,b.dataset.planFeature,b.dataset.planTask])')))==partial
    summary=page.locator('.plan-summary').inner_text()
    assert f'{len(covered)} of {len(occupied)}' in summary
    assert f'{len({t for r,f,t in selected})}' in summary
    assert len(planned)==page.locator('.plan-cell.planned').count()==1
    assert 'bordered symbols' not in summary and 'cells' not in summary
    assert not page.locator('.plan-mark[data-plan-task^="ntv3-tracks-"].chosen').count()
    for tid in ['spliceai2-gtag-detection','spliceai2-gtag-usage','spliceai2-sqtl-detection','spliceai2-sqtl-effect','bend-opensplice','ntv3-design-fly','ntv3-design-fly-specificity','ntv3-design-plant-promoter']:
        assert page.locator(f'.plan-mark[data-plan-task="{tid}"].chosen').count()>0
    assert page.locator('.plan-mark[data-plan-task="botanic1-causal"].chosen').count()==1
    assert page.locator('.plan-mark[data-plan-task="botanic1-causal"][data-plan-feature="pre-genes"].chosen').count()==1
    assert not page.locator('.plan-mark[data-plan-feature="post-msa"].chosen').count()
    assert not page.locator('.plan-mark[data-plan-task="aido2-coverage-rna"][data-plan-feature="post-expression"].chosen').count()
    assert page.locator('.plan-phase').all_text_contents()==['Pretraining','Midtraining','Posttraining']
    assert page.locator('.plan-matrix thead tr').count()==3
    clipped=page.locator('.plan-mark').evaluate_all('(bs)=>bs.filter(b=>{const r=b.getBoundingClientRect(),p=b.closest("td").getBoundingClientRect();return r.left<p.left||r.right>p.right||r.top<p.top||r.bottom>p.bottom}).length')
    assert clipped==0
    page.locator('.plan-mark[data-plan-task="ntv3-design-fly"]').first.focus()
    assert 'Released scope' in page.locator('.plan-tooltip').inner_text()
    page.locator('.plan-options summary').first.click()
    page.locator('.plan-selection input[value="ntv3-evals"]').uncheck()
    assert page.locator('.plan-mark.chosen').count()<len(selected)
    page.locator('.plan-reset').click();assert page.locator('.plan-mark.chosen').count()==len(selected)
    page.locator('.plan-options summary').first.click()
    page.locator('.plan-mark[data-plan-task="spliceai2-gtag-detection"]').first.click()
    page.wait_for_selector('.task-detail-cell');assert 'task=spliceai2-gtag-detection' in page.url
    page.goto(url+'#view=sources');page.wait_for_selector('.model-table')
    assert page.locator('#navigation [aria-current="page"]').inner_text()=='Sources'
    assert page.locator('#section-navigation a').all_text_contents()==['Models','Papers','Projects']
    page.locator('#section-navigation a').nth(1).click();page.wait_for_selector('.paper-table')
    page.locator('#section-navigation a').nth(2).click();page.wait_for_selector('.project-table')
    for alias in ['models','papers','projects']:
        page.goto(url+'#view='+alias)
        assert page.locator('#navigation [aria-current="page"]').inner_text()=='Sources'
    page.goto(url+'#view=splits');page.wait_for_selector('[data-split-page="contamination"]')
    assert page.locator('[data-split-page="contamination"]').is_visible()
    assert page.locator('[data-split-page="strategies"]').is_hidden()
    page.locator('#section-navigation a').nth(1).click()
    assert page.locator('[data-split-page="strategies"]').is_visible()
    assert page.locator('[data-split-page="contamination"]').is_hidden()
    page.locator('#section-navigation a').nth(2).click()
    assert page.locator('[data-split-page="checks"]').is_visible()
    page.reload();assert page.locator('[data-split-page="checks"]').is_visible()
    page.set_viewport_size({'width':390,'height':844});page.goto(url+'#view=plan');page.wait_for_selector('.plan-mark')
    assert page.locator('.plan-matrix-wrap').evaluate('(e)=>e.scrollWidth>e.clientWidth')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors,errors
    assert not network,network
    b.close()
print('Plan matches every default association, shape, task type and row order; selection scopes and section navigation verified.')
