"""Organism resolution changes rows, never the underlying task associations."""
from collections import defaultdict
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from site_payload import payload

ROOT=Path(__file__).resolve().parents[1]
D=json.loads((ROOT/'data/support/cache/site-data.json').read_text());C=D['coverage']
with sync_playwright() as p:
    browser=p.chromium.launch();page=browser.new_page(viewport={'width':1920,'height':1080});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    url=(ROOT/'index.html').as_uri();page.goto(url+'#view=evaluations');page.wait_for_selector('.coverage-dot')
    assert page.locator('.coverage-detail').input_value()=='mixed'
    assert len(page.locator('.coverage-detail option').all_text_contents())==4
    default=page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')
    for view,field in [('mixed','projectRow'),('taxa','taxonRow'),('allSpecies','allSpeciesRow'),('branches','branchRow')]:
        page.locator('.coverage-detail').select_option(view)
        expected=set()
        for t in C['tasks']:
            expected|={(m[field],f,t['id']) for m in t['mappings'] if m['evaluated'] for f in m['trainingComponents']}
        observed=set(map(tuple,page.locator('.coverage-dot').evaluate_all('(bs)=>bs.map(b=>[b.dataset.row,b.dataset.feature,b.dataset.coverageTask])')))
        assert observed==expected,(view,len(observed),len(expected))
        assert page.locator('tr[data-taxon]').count()==len({r for r,_,_ in expected})
        rails=page.locator('.coverage-matrix tbody .matrix-domain')
        assert rails.evaluate_all('(es)=>es.map(e=>e.dataset.domain)')==['Eukaryotes','Bacteria','Archaea','Viruses','']
        assert rails.evaluate_all('(es)=>es.reduce((n,e)=>n+e.rowSpan,0)')==len({r for r,_,_ in expected})
        stripes=page.locator('.coverage-matrix [data-lineage-tag]')
        assert set(stripes.evaluate_all('(es)=>es.map(e=>e.dataset.lineageTag)'))=={'vertebrates','invertebrates','angiosperm'}
        assert stripes.evaluate_all('''(es)=>es.every(e=>
            e.matches('th.matrix-group, th.matrix-organism.wide') &&
            e.closest('tr').dataset.lineage===(e.dataset.lineageTag==='angiosperm'?'plants':'animals') &&
            getComputedStyle(e).backgroundImage.startsWith('linear-gradient('))''')
        assert set(stripes.locator('.matrix-lineage-label').all_text_contents())=={'Vertebrates','Invertebrates','Angiosperm'}
        for branch in ('other-invertebrates','other-plants'):
            expect(page.locator(f'tr[data-parent-node="{branch}"] [data-lineage-tag]')).to_have_count(0)
        assert page.locator('.coverage-matrix tbody .matrix-division').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon]').count()
        if view=='branches':
            assert not page.locator('.coverage-matrix tbody .matrix-group').count()
        else:
            assert page.locator('.coverage-matrix tbody .matrix-group').evaluate_all('(ts)=>ts.reduce((n,t)=>n+t.rowSpan,0)')==page.locator('tr[data-taxon] .matrix-organism:not(.wide)').count()
        assert not page.locator('.coverage-division,.coverage-section,a[href="undefined"],a[href="null"]').count()
    page.locator('.coverage-detail').select_option('mixed')
    assert page.locator('tr[data-taxon="focus-9606"]').count()==1
    assert page.locator('tr[data-taxon="focus-10090"]').count()==1
    animals=next(r for r in C['projectIndex']['rows'] if 9913 in r['ids'])
    rid=animals['id']
    assert 9823 in animals['ids']
    toggle=page.locator(f'button[data-expand-organisms="{rid}"]')
    toggle.click()
    assert page.locator('.coverage-matrix .matrix-domain').evaluate_all('(es)=>es.reduce((n,e)=>n+e.rowSpan,0)')==page.locator('tr[data-taxon]').count()
    assert str(page.locator('tr[data-taxon]').count())+' rows' in page.locator('.coverage-detail option:checked').text_content()
    assert 'expanded' in page.locator('#ev-row-note').inner_text()
    leaf=C['projectIndex']['species']['9913']['id']
    cell=page.locator(f'.coverage-dot[data-row="{leaf}"]').first
    assert cell.is_visible()
    cell.click()
    page.reload()
    assert toggle.get_attribute('aria-expanded')=='true'
    assert cell.is_visible()
    page.goto(url+'#view=annotations')
    assert page.locator('[data-at-row="focus-10090"] [data-feature="cds"]').inner_text()=='1'
    assert page.locator('.at-scroll').evaluate('el=>el.clientHeight')==700
    rec=payload('annotation-evidence')['species']
    selected=sum(bool(s.get('selected')) for s in rec.values())
    reserved=sum(bool(s.get('owner')) for s in rec.values())
    branch_taxa=defaultdict(list)
    for taxon in C['projectIndex']['taxa']:
        if taxon['ids']:
            branch_taxa['branch-'+taxon['branch']].append(taxon['id'])
    for name,n in [('mixed',sum(bool(r['ids']) for r in C['projectIndex']['rows'])),
                   ('taxa',sum(map(len,branch_taxa.values()))),('allSpecies',len(rec)),
                   ('branches',len(branch_taxa))]:
        assert page.locator('.at-view option[value="'+name+'"]').text_content().endswith(f'{n:,} rows')
    def annotation_counts():
        return dict(page.locator('[data-at-row]').evaluate_all("""rows=>rows.map(row=>[
            row.dataset.atRow,[...row.querySelectorAll('.at-value')].map(b=>Number(b.textContent)||0)])"""))
    page.select_option('.at-view','taxa')
    taxon_counts=annotation_counts()
    page.select_option('.at-view','branches')
    assert annotation_counts()=={
        branch:[sum(column) for column in zip(*(taxon_counts[c] for c in taxa))]
        for branch,taxa in branch_taxa.items()
    }
    toggle=page.locator('[data-expand-organisms="branch-other-mammals"]')
    toggle.press('Enter')
    assert toggle.get_attribute('aria-expanded')=='true'
    assert page.locator('.at-matrix tbody .child').count()==len(branch_taxa['branch-other-mammals'])
    assert not page.locator('.at-matrix tbody .child .project-toggle').count()
    toggle.press('Enter')
    assert not page.locator('.at-matrix tbody .child').count()
    page.goto(url+'#view=annotations&taxonDetail=branches&branch=division%3Aplants')
    expect(page.locator('.at-matrix [data-lineage-tag="angiosperm"]')).to_have_count(5)
    expect(page.locator('.at-matrix .matrix-lineage-label')).to_have_text('Angiosperm')
    expect(page.locator('tr[data-at-row="branch-other-plants"] [data-lineage-tag]')).to_have_count(0)
    page.goto(url+'#view=annotations&taxonDetail=branches&branch=branch%3Aglires&species=10090&element=cds')
    expect(page.locator('.at-view')).to_have_value('branches')
    expect(page.locator('tr[data-at-row]')).to_have_count(1)
    expect(page.locator('tr[data-at-row="branch-other-mammals"]')).to_be_visible()
    mammal_note=page.locator('tr[data-at-row="branch-other-mammals"] .taxonomy-scope-cue')
    mammal_note.hover()
    expect(page.locator('.taxonomy-scope-tip')).to_contain_text('excluding Primates')
    expect(page.locator('tr[data-at-row="branch-other-mammals"] .matrix-lineage-label')).to_have_text('Vertebrates')
    expect(page.get_by_label('Link to this species and feature')).to_have_attribute(
        'href','#view=annotations&species=10090&element=cds&subset=all&taxonDetail=branches')
    page.select_option('.at-view','taxa')
    assert 'taxonDetail=taxa' in page.url and 'branch=branch%3Aother-mammals' in page.url
    page.reload()
    expect(page.locator('.at-view')).to_have_value('taxa')
    page.locator('.at-reset').click()
    assert 'taxonDetail=' not in page.url
    page.goto(url+'#view=annotations&taxonDetail=unknown')
    expect(page.locator('.at-view')).to_have_value('mixed')
    page.goto(url+'#view=annotations')
    page.select_option('.at-view','mixed')
    page.locator('.scope-trigger').press('ArrowDown')
    page.wait_for_function("document.activeElement.dataset.scope==='all'")
    assert page.locator('[data-scope=reserved] .scope-name b').inner_text()==f'{reserved:,}'
    page.keyboard.press('ArrowDown')
    page.keyboard.press('Enter')
    assert page.locator('.at-filter').input_value()=='selected'
    assert 'development' in page.locator('#species-note').inner_text()
    page.select_option('.at-view','taxa')
    assert page.locator('tr[data-at-row]').count()==len({s["taxon_id"] for s in rec.values() if s.get("selected")})
    page.select_option('.at-view','allSpecies')
    seen=set()
    while True:
        ids=set(page.locator('[data-at-row]').evaluate_all("rs=>rs.map(r=>r.dataset.atRow)"))
        assert not seen & ids
        seen.update(ids)
        next_page=page.locator('[data-step="1"]')
        if not next_page.is_enabled():break
        next_page.click()
    assert len(seen)==selected
    extra=next(k for k,s in rec.items() if not s['placed'])
    page.goto(url+'#view=annotations&species='+extra)
    expect(page.locator('.at-filter')).to_have_value('all')
    expect(page.locator('.species-sources')).to_contain_text('Not reserved · no TimeTree match')
    page.locator('.at-reset').click()
    page.select_option('.at-view','allSpecies')
    page.locator('.at-search').fill('10090')
    expect(page.locator('tr[data-at-row]')).to_have_count(1)
    assert all(label.endswith('1 row') for label in page.locator('.at-view option').all_text_contents())
    assert page.locator('[data-scope=evalOnly] b').text_content()=='0'
    assert page.locator('.at-matrix .domain-name').inner_text()=='Eukaryotes'
    assert not page.locator('.at-matrix .matrix-domain span').count()
    page.locator('button[data-feature="enhancer"]').click()
    assert 'Villar' in page.locator('.at-info').inner_text()
    page.locator('.at-info button[data-pick]').last.evaluate('(b)=>b.click()')
    assert page.locator('.at-species').count()==1
    page.set_viewport_size({'width':390,'height':740})
    page.locator('.at-reset').click()
    assert abs(page.locator('.at-scroll').evaluate('el=>el.clientHeight')-740*.91)<1
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.locator('.at-scroll').evaluate('(e)=>e.scrollWidth>e.clientWidth')
    page.locator('.scope-trigger').click()
    page.wait_for_function("document.activeElement.dataset.scope==='all'")
    page.keyboard.press('End')
    assert page.locator('#scope-menu').evaluate('''m=>{
       const r=m.getBoundingClientRect(),b=document.activeElement.getBoundingClientRect();
       return r.left>=0 && r.right<=innerWidth && r.bottom<=innerHeight &&
         b.top>=m.firstElementChild.getBoundingClientRect().bottom && b.bottom<=r.bottom;
    }''')
    page.keyboard.press('Escape')
    assert page.locator('.scope-trigger').evaluate("e=>e===document.activeElement")
    page.goto((ROOT/'reports/evo-evaluation-coverage.html').as_uri())
    short_group=page.locator('#matrix .matrix-group[data-lineage-tag="invertebrates"]')
    expect(short_group).to_have_count(1)
    other_animals=page.locator('#matrix .matrix-group').filter(has_text='Other animals')
    expect(other_animals).to_have_count(1)
    expect(other_animals.locator('.matrix-lineage-label')).to_have_count(0)
    expect(other_animals).to_have_css('background-image','none')
    group_label=short_group.locator('.matrix-lineage-label')
    expect(group_label).to_have_text('Invertebrates')
    expect(group_label).to_have_css('display','block')
    expect(page.locator('#matrix [data-division="plants"] [data-lineage-tag="angiosperm"] .matrix-lineage-label').first).to_have_text('Angiosperm')
    expect(page.locator('#matrix .matrix-group').filter(has_text='Other plants')).to_have_css('background-image','none')
    assert not errors,errors
    browser.close()
print('Verified evaluation layouts, annotation branch totals, drill-down, species scopes and annotation filters.')
