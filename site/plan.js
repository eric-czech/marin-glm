"use strict";
function createDerivedEvaluations(root,{db,esc,tasks}){
  const policy=db.evaluation_policies[0];
  const evals=Object.fromEntries(db.evaluations.map(e=>[e.id,e]));
  const choices=db.policy_selections.filter(s=>s.policy_id===policy.id).sort((a,b)=>a.sort_order-b.sort_order);
  let threshold='T12';
  const active=new Set(choices.map(s=>s.id));
  const index=db.coverage.projectIndex, mapping=annotationAtlas.planning;
  const features=db.coverage.features;
  const meta=Object.fromEntries(db.coverage.tasks.map(t=>[t.id,t]));
  const coverage=new Map();
  for(const test of mapping.tasks){
    for(const [taxid,entry] of Object.entries(test.species)){
      const t=Number(taxid);
      if(!coverage.has(t))coverage.set(t,{});
      for(const f of Object.keys(entry))(coverage.get(t)[f]??=[]).push(test);
    }
  }
  const matches=(t,f)=>coverage.get(t)?.[f]||[];
  const via=(g,t,f)=>features.filter(src=>g.species[t][f].includes(src.id));
  function provenance(g,t,f,links){
    const cells=via(g,t,f).map(src=>{
      const label=esc(src.label);
      const url='#view=evaluations&mode=coverage&featureDetail=individual&taxonDetail=allSpecies'+
        '&cellRow='+encodeURIComponent(index.species[t].id)+'&cellFeature='+encodeURIComponent(f)+
        '&region='+encodeURIComponent(src.id);
      return links?`<a href="${esc(url)}">${label}</a>`:label;
    });
    return cells.join(' · ')+' → '+esc(classById[f].display_name);
  }
  const collectionNames=(g,t,f)=>(g.collections[t]?.[f]??[]).map(id=>evals[id].name);
  const otherFeatures=(g,t)=>Object.keys(g.species[t]).map(f=>classById[f].display_name).join(', ');
  function mapTable(){
    return `<details><summary>How public evaluation features map to annotation classes</summary>
      <table class="pl-map"><thead><tr><th>Public evaluation feature</th><th>Annotation class</th><th>Match rule</th></tr></thead><tbody>${features.map(src=>{
        const r=mapping.featureMap[src.id];
        return `<tr><th scope="row">${esc(src.label)}</th><td>${esc(r.classes.map(c=>classById[c].display_name).join(', ')||'–')}</td><td>${r.kind==='none'?'No match':esc(r.note)}</td></tr>`;
      }).join('')}</tbody></table></details>`;
  }
  function legend(groups,run){
    if(!groups.length)return '';
    const entries=groups.map(g=>meta[g.id]);
    const modes=db.coverage.modes.map((m,i)=>entries.some(e=>e.mode===i)?
      `<span class="coverage-legend mode-${i}"><span class="coverage-swatch"></span>${esc(m)}</span>`:'').join('');
    const sources=db.coverage.sources.map((s,i)=>{
      const present=entries.filter(e=>e.source===i);
      if(!present.length)return '';
      const used=new Set(groups.filter(g=>present.some(e=>e.id===g.id)).flatMap(g=>Object.values(g.collections).flatMap(f=>Object.values(f).flat())));
      const names=(s.evaluations||[]).filter(id=>used.has(id)).map(id=>evals[id].name
        .replace(/ (zero-shot tasks|supervised tasks|genome annotation|evaluations|original benchmark|revised benchmark|regulatory tasks)$/,''));
      const label=names.length?[...new Set(names)].join(' / '):s.label;
      return `<span class="coverage-legend" title="${esc(s.label)}">${coverageSymbolSVG(s.shape,'neutral')}${esc(label)}</span>`;
    }).join('');
    const flags=[run?'✓ Planned published evaluation':'',entries.some(e=>e.protein)?'Outline · protein inputs':'',
      entries.some(e=>tasks[e.id].status==='source-limited')?'Faded · incomplete source details':''];
    return `<div><strong>Task type</strong>${modes}${flags.filter(Boolean).map(x=>'<span class="coverage-legend">'+x+'</span>').join('')}</div>
      <div><strong>Source</strong>${sources}</div>`;
  }
  function annotationCounts(s,f,threshold){
    if(!hasReferenceRelease)return labelOptions(s.features[f],threshold)[0];
    const tier=threshold==='T1'?1:2;
    const [n,t]=referenceFeature(s,f,tier);
    if(n===0)return;
    const cat=tier===2&&n>referenceFeature(s,f,1)[0]?'T2':'T1';
    return {n,t,cat};
  }
  const selectedSpecies=Object.values(annotationRecords).filter(s=>s.selected);
  const link=(url,label)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  const anchor=s=>mapping.runFeatures[s.id];
  const annotationLink=(t,id)=>'#view=annotations&species='+t+'&element='+id;
  const taskLink=s=>'#view=evaluations&mode=tasks&task='+encodeURIComponent(s.task_id);
  const short=new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:1});
  const floorShort=new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:1,roundingMode:'floor'});
  const record=t=>annotationRecords[t];
  const role=s=>s.role;
  const tag=s=>`<span class="pl-role ${s.role}">${role(s)}</span>`;
  const expanded=new Set();
  const filters={stage:"",branch:"",published:'',query:""};

  function resourceLinks(s){
    return JSON.parse(s.evidence_urls_json).map(url=>{
      let label='Source';
      if(url.includes('huggingface.co/datasets/'))label='HF data';
      else if(url.includes('fitness_processed_assays.zip'))label='RNAGym data';
      else if(url.includes('ncbi.nlm.nih.gov/geo/'))label='GEO data';
      else if(url.includes('zenodo.org/'))label='Original data';
      else if(url.includes('github.com/'))label=url.endsWith('.py')?'Evaluation code':'Manifest';
      else if(url.includes('nature.com/'))label='Experimental paper';
      return link(url,label);
    }).join(' · ');
  }

  function selectionTable(){
    return `<div class="policy-table-wrap"><table class="policy-table"><thead><tr><th>Selection</th><th>Task</th><th>Selected protocol / variant</th><th>Purpose and inputs</th><th>Data / methods</th></tr></thead><tbody>${choices.map(s=>{
      const t=tasks[s.task_id],p=t._protocols.find(p=>p.id===s.protocol_id),v=db.variants.find(v=>v.id===s.variant_id);
      return `<tr data-policy-selection="${esc(s.id)}"><td><label class="policy-choice"><input class="plan-selection-input" type="checkbox" value="${esc(s.id)}" ${active.has(s.id)?'checked':''} aria-label="Include ${esc(s.title)}"><span class="policy-label policy-${s.distribution.toLowerCase()}">${s.distribution}</span></label></td><td><a href="#view=evaluations&mode=tasks&task=${encodeURIComponent(t.id)}">${esc(s.title)}</a></td><td>${esc(p.name)}<small>${esc(evals[s.evaluation_id].name)}${v?' · '+esc(v.name):''}</small><details><summary>Scope</summary><p>${esc(s.scope)}</p></details></td><td>${esc(s.purpose)}<small>${esc(s.preparation)}</small></td><td>${resourceLinks(s)} · <a href="#view=annotations&species=${s.species_ncbi_taxid}&element=${anchor(s)}">Species evidence</a></td></tr>`;
    }).join('')}</tbody></table></div>`;
  }

  function render(state){
    const step=db.plan_steps.find(s=>s.id===policy.step_id);
    const stages=[
      {id:'',label:'ID + OD',note:'Development (ID) and final evaluation (OD) species.'},
      {id:'ID',label:'ID',note:'Species used for development.'},
      {id:'OD',label:'OD',note:'Species selected for final evaluation.'}
    ];
    const tests=[
      {id:'',label:'All selections',note:'Species chosen for ID development or OD final evaluation. Relatives reserved only to protect those evaluations appear in Annotations and Taxonomy.'},
      {id:'yes',label:'With published evaluations',note:'Species with a published evaluation mapped to at least one feature. Includes evaluations we have not selected.'},
      {id:'run',label:'With published + planned evaluations',note:'Species with at least one published evaluation we plan to run (✓). All their mapped published evaluations stay visible.'}
    ];
    const options=specs=>specs.map(o=>`<option value="${o.id}">${esc(o.label)}</option>`).join('');
    root.innerHTML=`<section class="atlas plan" id="plan-${esc(step.id)}">
      <div class="plan-step-heading"><h2>ID &amp; OD evaluation coverage</h2><span><a href="#view=annotations">Annotations</a></span></div>
      <p>${hasReferenceRelease?'Numbers count annotations on each species’ project reference across all providers at your cutoff.':'Numbers show the most windows available from a single annotation release at your cutoff.'} Each symbol is a task from Evaluations. The feature can be the target or the context. Hover to see what was scored, or select a cell for details. OD stays sealed until the final model and protocol are fixed.</p>
      <div class="at-controls pl-filters">
        <label>Row layout<select class="pl-view counted" aria-describedby="pl-row-note">${options(matrixViews)}</select></label>
        <label>Selection<select class="pl-stage counted" aria-describedby="pl-stage-note">${options(stages)}</select></label>
        <label>Species included<select class="pl-published counted" aria-describedby="pl-species-note">${options(tests)}</select></label>
        <label>Taxonomy<select class="pl-branch"><option value="">All taxa</option>${taxonomyOptions(index,annotationAtlas.taxonomy,esc)}</select></label>
        <label>Find<input type="search" class="pl-search" placeholder="Species, group or ID"></label>
        <button class="secondary at-reset">Reset</button>
      </div>
      <div class="matrix-notes" aria-live="polite"></div>
      <div class="tier-policies"><label>Derived labels <select class="pl-tier"><option value="T1">T1 only</option><option value="T12">T1 + T2</option></select></label><span class="pl-gain" aria-live="polite"></span><a href="#view=sources&sourceView=providers">Tier definitions ↗</a></div>
      <div class="pl-keys"></div>
      <div class="coverage-legends pl-legend"></div>
      <div class="at-caption pl-summary" role="status"></div>
      <div class="at-main"><div class="project-trail"></div><div class="at-scroll plan-matrix-wrap" tabindex="0" role="region" aria-label="Selected species coverage">
        <table class="at-matrix plan-matrix feature-grid" aria-label="Selected species, annotation coverage and published evaluations"></table></div>
      </div>
      <div class="plan-options">
        <details><summary>How to read coverage</summary>
          <p>Select a cell for exact counts and sources. ${hasReferenceRelease?'A region is a distinct interval including strand. Count each complete 2,048 bp window once when any qualifying interval overlaps it, across all providers and assemblies placed on the same reference. A short chromosome or terminal fragment can have intervals and zero complete windows.':'The numbers come from the release with the most positive windows at this cutoff. A tie favors a release with T1 windows. Overlapping T1 and T2 windows count once within that release. Changing the cutoff can change the reference. A region is a distinct interval, including strand where supplied. Each complete 2,048 bp window counts once if it overlaps any positive base. “src” indicates a source without a count in the displayed unit.'} Neutrality cannot be inferred from an empty cell.</p>
          <p>Each symbol marks a public evaluation for the species. The feature can be the target or the input context. Different task IDs stay separate, even for reused benchmarks or linked scores. A task mapped through several columns appears once per destination cell and counts once per species. Broad labels require an identified component. Pooled studies, incomplete releases and tasks we have not selected stay visible. The tier applies only to annotation counts. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/evaluation-policy.md">Published evaluation policy</a> · <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/annotation-policy.md">Sources and counting rules</a></p>
          ${mapTable()}
        </details>
        <details class="policy-selection-details"><summary>Planned published evaluations and protocols</summary>${selectionTable()}<button class="secondary plan-reset" type="button">Restore planned evaluations</button><p>Checkboxes change the ✓ markers and which species appear under “With published + planned evaluations” for this view only.</p></details>
      </div>
      <div class="coverage-tooltip pl-tip" role="tooltip" hidden></div>
      <dialog class="pl-detail" aria-labelledby="pl-detail-title"><form method="dialog"><button aria-label="Close details">×</button></form><div></div></dialog>
    </section>`;
    const q=x=>root.querySelector(x),table=q('.plan-matrix'),wrap=q('.at-scroll'),dialog=q('dialog');
    const stage=q('.pl-stage'),only=q('.pl-published'),branch=q('.pl-branch'),search=q('.pl-search');
    const layout=q('.pl-view');layout.value=state.taxonDetail;
    stage.value=filters.stage;search.value=filters.query;only.value=filters.published;
    restoreTaxonomyScope(branch,state.branch||'',annotationAtlas.taxonomy);
    table.style.setProperty('--rail-width',indexRailWidth+'px');
    const all=projectRows(index,'allSpecies',new Set(),new Set(selectedSpecies.map(s=>s.ncbi_taxid))).filter(r=>r.ids.length);
    const columns=annotationAtlas.features.map(id=>classById[id]);
    let selected;
    const slices=(t,c)=>selected.filter(s=>s.species_ncbi_taxid===t&&anchor(s)===c);
    const checked=(g,t,c)=>slices(t,c).some(s=>g.id===s.task_id);

    function symbol(g,onRun){
      const m=meta[g.id],status=tasks[m.id].status;
      const cls=`coverage-dot mode-${m.mode}${m.protein?' protein':''}${status==='source-limited'?' panel':''}`;
      return `<span class="${cls}${onRun?' pl-on-run':''}" data-plan-test="${esc(m.id)}">${coverageSymbolSVG(db.coverage.sources[m.source].shape)}</span>`;
    }
    const flags=new Set();
    function button(t,c,paired){
      const s=record(t),groups=matches(t,c.id);
      const src=annotationCounts(s,c.id,threshold);
      let value='–',description=hasReferenceRelease&&!s.referenceAssembly?referenceStatus(s):'No qualifying annotation at this tier';
      if(src){
        flags.add(src.cat);
        if(src.bound&&src.t!=null)flags.add('bound');
        const windows=src.t!=null?(src.bound?'≥'+floorShort.format(src.t):short.format(src.t)):null;
        value=paired?(windows??'src'):`<span>${src.n!=null?short.format(src.n):'src'}</span><small>${windows??'–'}</small>`;
        if(value.includes('src'))flags.add('src');
        description=hasReferenceRelease?tierName(threshold)+' · Project reference · '+referenceCoverageText([src.n,src.t]):
          [tierName(src.cat==='T2'?'T12':'T1'),sourceCounts(src),src.m].join(' · ');
      }
      if(value.includes('–'))flags.add('missing');
      if(!src&&!groups.length&&!(hasReferenceRelease&&(s.referenceOmissionReason||s.features[c.id]?.length)))return `<span class="pl-empty" title="${esc(description)}" aria-label="${esc(description)}">${value}</span>`;
      const marks=groups.map(g=>symbol(g,checked(g,t,c.id))).join('');
      const label=esc([role(s),index.species[t].label,c.display_name,description,
        ...groups.map(g=>tasks[g.id].name+(checked(g,t,c.id)?' (planned)':''))].join(' · '));
      return `<button class="pl-cell${src?' pl-anno':''}" data-cat="${src?.cat||''}" data-ncbi-taxid="${t}" data-plan-feature="${c.id}" aria-label="${label}">
        <span class="pl-value${src?'':' pl-empty'}" title="${esc(description)}">${value}</span>
        <span class="pl-marks" aria-hidden="true">${marks}</span></button>`;
    }
    function branchRow(entry){
      const {row}=entry;
      const cells=columns.map(c=>{
        const n=row.ids.filter(t=>labelOptions(record(t).features[c.id],threshold)[0]?.t>0).length;
        const taskCount=new Set(row.ids.flatMap(t=>matches(t,c.id).map(g=>g.id))).size;
        const label=`${row.label} · ${c.display_name} · ${n} of ${row.ids.length} species with positive windows · ${matrixQuantity(taskCount,'published tasks')}`;
        return `<td data-group="${c.parent_id}" class="pl-branch-value${n?' has-windows':''}" title="${esc(label)}">
          ${n?`<span>${matrixNumber(n)}/${matrixNumber(row.ids.length)}</span>`:'<span class="pl-empty">–</span>'}
          ${taskCount?`<small>${matrixQuantity(taskCount,'tasks')}</small>`:''}</td>`;
      }).join('');
      return `<tr data-plan-row="${esc(row.id)}">${matrixIndex(entry,{esc})}${cells}</tr>`;
    }
    function update(resetScroll=true){
      Object.assign(filters,{stage:stage.value,branch:branch.value,published:only.value,query:search.value});
      selected=choices.filter(s=>active.has(s.id));
      const query=search.value.trim().toLowerCase();
      const inScope=all.filter(r=>{
        const t=r.ids[0];
        return withinScope(index,r.branch,branch.value)&&
          (annotationRecords[query]?.ncbi_taxid?String(t)===query:!query||[t,r.label,r.common,r.displayLabel,index.species[t].key,index.species[t].alias].join(' ').toLowerCase().includes(query));
      });
      const onRunList=new Set(selected.map(s=>s.species_ncbi_taxid));
      const rowsFor=(stage,only)=>inScope.filter(r=>{
        const t=r.ids[0],s=record(t);
        return (!stage||stage===s.role||stage===role(s))&&
          (!only||({yes:coverage.has(t),run:onRunList.has(t)})[only]);
      });
      const rows=rowsFor(stage.value,only.value);
      const stageCounts=Object.fromEntries(stages.map(o=>[o.id,rowsFor(o.id,only.value).length]));
      const testCounts=Object.fromEntries(tests.map(o=>[o.id,rowsFor(stage.value,o.id).length]));
      const stageNote=countOptions(stage,stages,stageCounts,'species');
      const speciesNote=countOptions(only,tests,testCounts,'species');
      const visible=new Set(rows.map(r=>r.ids[0])),shown=selected.filter(s=>visible.has(s.species_ncbi_taxid));
      const layouts=Object.fromEntries(matrixViews.map(v=>[v.id,projectRows(index,v.id,expanded,visible).filter(r=>r.ids.length)]));
      const displayed=layouts[layout.value];
      countOptions(layout,matrixViews,Object.fromEntries(matrixViews.map(v=>[v.id,layouts[v.id].length])),'rows');
      const groups=mapping.tasks.filter(g=>Object.keys(g.species).some(t=>visible.has(+t)));
      flags.clear();
      hideTip();
      matrixNotes(q('.matrix-notes'),[
        ['Rows',rowNote(layout.value,displayed),'pl-row-note'],
        ['Selection',stageNote,'pl-stage-note'],
        ['Species',speciesNote,'pl-species-note'],
        ['Columns',`${columns.length} functional classes. Tasks spanning several columns count once per species.`]
      ]);
      table.style.setProperty('--columns',columns.length);
      const entries=coverageIndexLayout(displayed,annotationAtlas.taxonomy.metadata);
      table.innerHTML=`<colgroup>${indexRailColumn}<col class="matrix-division-col"><col class="matrix-group-col"><col class="matrix-organism-col"></colgroup><colgroup span="${columns.length}"></colgroup>${featureHeaders(columns,esc,layout.value)}
        <tbody>${entries.map(entry=>{
          if(entry.row.kind==='branch')return branchRow(entry);
          const ids=[...entry.row.ids].sort((a,b)=>role(record(a)).localeCompare(role(record(b))));
          const paired=ids.length>1;
          if(paired)entry.row={...entry.row,common:''};
          // Reserve identical space for a species across every cell in a grouped row.
          const heights=ids.map(t=>{
            const largest=Math.max(0,...Object.values(coverage.get(t)||{}).map(gs=>gs.length));
            return (paired?22:38)+12*Math.ceil(largest/4);
          });
          const badge=paired?`<span class="pl-members">${ids.map((t,i)=>
            `<span style="line-height:${heights[i]}px" title="${esc(index.species[t].name)}">${tag(record(t))} ${esc(index.species[t].label)}</span>`).join('')}</span>`:tag(record(ids[0]));
          const cells=columns.map(c=>{
            const value=paired?ids.map((t,i)=>`<div class="pl-pair ${record(t).role}" style="height:${heights[i]}px;--mark-space:${heights[i]-22}px">${button(t,c,true)}</div>`).join(''):button(ids[0],c,false);
            return `<td data-group="${c.parent_id}">${value}</td>`;
          }).join('');
          return `<tr style="height:${heights.reduce((a,b)=>a+b,0)+1}px;--mark-space:${paired?0:heights[0]-38}px" data-plan-row="${esc(entry.row.id)}" ${paired?'':'data-taxid="'+ids[0]+'"'}>${matrixIndex(entry,{esc,count:badge})}${cells}</tr>`;
        }).join('')}</tbody>`;
      const speciesRows=displayed.filter(r=>r.kind!=='branch');
      const paired=speciesRows.some(r=>r.ids.length>1);
      const countKey=speciesRows.some(r=>r.ids.length===1)?'Regions above positive 2-kb windows. ':'';
      const keys=[layout.value===branchLayout.id?'Branch rows show species with positive windows out of species in the row, plus distinct published tasks.':'',
        countKey+(paired?'Grouped rows show windows only, ID above OD.':''),
        flags.has('T1')?'<span class="cur-key">T1</span>':'',
        flags.has('T2')?'<span class="pred-key">Includes T2</span>':'',
        flags.has('bound')?'≥ lower bound':'',flags.has('src')?'src · source only':'',
        flags.has('missing')?'– no derived count':'',
        ];
      q('.pl-keys').innerHTML=keys.filter(Boolean).map(x=>'<span>'+x+'</span>').join('');
      q('.pl-legend').innerHTML=speciesRows.length?legend(groups,shown.length):'';
      let first=0,second=0,both=0;
      for(const t of visible)for(const f of annotationAtlas.features){
        const evidence=record(t).features[f]||[];
        const t1=hasReferenceRelease?referenceFeature(record(t),f,1)[1]>0:evidence.some(e=>e.cat==='T1'&&e.t>0);
        const t12=hasReferenceRelease?referenceFeature(record(t),f,2)[1]>0:t1||evidence.some(e=>e.cat==='T2'&&e.t>0);
        if(t1)first++;
        if(t12)second++;
        if((threshold==='T1'?t1:t12)&&matches(t,f).length)both++;
      }
      const positiveCells=threshold==='T1'?first:second;
      q('.pl-gain').textContent=`${matrixNumber(positiveCells)} species × feature cells with ${threshold==='T1'?'T1':'T1–2'} windows · ${matrixNumber(both)} also have published evaluations · T2 adds ${matrixNumber(second-first)} cells over T1`;
      const ids=rows.filter(r=>record(r.ids[0]).role==='ID').length;
      const covered=[...visible].filter(t=>coverage.has(t)).length;
      const combinations=groups.reduce((n,g)=>n+Object.keys(g.species).filter(t=>visible.has(+t)).length,0);
      q('.pl-summary').textContent=rows.length?`${ids} ID · ${rows.length-ids} OD · ${matrixQuantity(groups.length,'published tasks')} across ${covered} species · ${combinations} species × task combinations · ${shown.length} planned pairings`:'No selected species match these filters.';
      if(resetScroll)wrap.scrollTo(0,0);
      bindMatrixPaths(table,q('.project-trail'),'Point to a row for its lineage. Select a cell to inspect the evidence.');
    }
    function scope(g,t,f,links=false){
      const task=tasks[g.id];
      const sources=meta[g.id].mappings.filter(m=>+m.speciesId===+t&&m.genomic[f]&&m.note);
      const relations=via(g,t,f).map(src=>mapping.featureMap[src.id]).filter(rule=>rule.kind==='related');
      const membership=links&&sources.length?sources.map(m=>`<p><b>Species evidence</b> · ${esc(m.note)} ${m.url?.startsWith("https://")?`<a href="${esc(m.url)}" target="_blank" rel="noopener">Source</a>`:''}</p>`).join(''):'';
      return `<p>${provenance(g,t,f,links)}</p><p><b>Scored target</b> · ${esc(task.target)}</p>
        ${relations.map(rule=>`<p>${esc(rule.note)}</p>`).join('')}${g.note?`<p>${esc(g.note)}</p>`:''}${membership}
        ${Object.keys(g.species[t]).length>1?`<p>One task across ${esc(otherFeatures(g,t))}.</p>`:''}`;
    }
    const tip=q('.pl-tip');
    function hideTip(){tip.hidden=true;}
    table.addEventListener('pointermove',e=>{
      const dot=e.target.closest('[data-plan-test]');
      if(!dot)return hideTip();
      const b=dot.closest('button'),t=+b.dataset.ncbiTaxid,f=b.dataset.planFeature;
      const g=matches(t,f).find(g=>g.id===dot.dataset.planTest),m=meta[dot.dataset.planTest];
      tip.innerHTML=`<strong>${esc(tasks[g.id].name)}</strong><br>${esc(index.species[t].label)} · ${esc(db.coverage.modes[m.mode])}
        ${checked(g,t,f)?' · ✓ Planned published evaluation':''}<br>${esc(collectionNames(g,t,f).join(' · '))}
        ${scope(g,t,f)}`;
      tip.hidden=false;
      tip.style.left=Math.max(8,Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8))+'px';
      tip.style.top=Math.max(8,Math.min(e.clientY+14,innerHeight-tip.offsetHeight-8))+'px';
    });
    table.onpointerleave=hideTip;
    wrap.onscroll=hideTip;
    function testDetails(t,g,f){
      const task=tasks[g.id],sample=g.testSlices?.[t];
      const status=checked(g,t,f)?'✓ Planned published evaluation':'Published evaluation · not planned';
      return `<h4>${symbol(g,false)} <a href="${taskLink({task_id:g.id})}">${esc(task.name)}</a></h4>
        <small>${esc(db.coverage.modes[meta[g.id].mode])} · ${status} · ${esc(collectionNames(g,t,f).join(' · '))}</small>
        ${scope(g,t,f,true)}
        ${g.evidence?link(g.evidence,'Source'):''}
        ${sample?`<p>Test split · ${sample.positive} positive · ${sample.negative} negative · ${link(sample.lookup||'https://www.uniprot.org/taxonomy?query=mnemonic%3A'+sample.tag,sample.tag)} · ${link(g.release,'Pinned release')}</p>${sample.note?`<p>${esc(sample.note)}</p>`:''}`:''}
        <details><summary>Task ID and scope</summary><code>${esc(g.id)}</code>
          <p>${esc(task.description)}</p><p>${esc(task.limitations)}</p></details>`;
    }
    table.onclick=event=>{
      const toggle=event.target.closest('[data-expand-organisms]');
      if(toggle){
        const id=toggle.dataset.expandOrganisms;
        toggleRow(expanded,id);update(false);
        table.querySelector(`[data-expand-organisms="${CSS.escape(id)}"]`)?.focus({preventScroll:true});
        return;
      }
      const b=event.target.closest('button[data-plan-feature]');
      if(!b)return;
      const t=+b.dataset.ncbiTaxid,s=record(t),c=columns.find(x=>x.id===b.dataset.planFeature);
      hideTip();
      const items=s.features[c.id]||[],tests=slices(t,c.id);
      const sources=hasReferenceRelease?items.filter(e=>acceptedEvidence(e)&&inTier(e,threshold)):labelOptions(items,threshold);
      const focus=event.target.closest('[data-plan-test]')?.dataset.planTest;
      const groups=[...matches(t,c.id)].sort((a,b)=>(b.id===focus)-(a.id===focus));
      const byPolicy=k=>{
        const e=labelOptions(items,k)[0];
        return '<small>'+tierName(k)+' · '+(e?esc((sourceCounts(e)||'Reported only')+' · '+annotationSourceText(e.provider)+' · '+annotationSourceText(e.assembly||e.m)):'No evidence')+'</small>';
      };
      dialog.querySelector('div').innerHTML=`<small>${tag(s)} ${esc(index.species[t].name)} · Taxon <a href="#view=taxonomy&taxon=${esc(s.taxon_id)}">${esc(index.taxa.find(r=>r.taxon_id===s.taxon_id).label)}</a></small>
        <h3 id="pl-detail-title">${esc(index.species[t].label)} · ${esc(c.display_name)}</h3><p>${esc(c.definition)}</p>
        ${t!==s.owner?`<p>Already reserved within the TimeTree radius of <a href="${annotationLink(s.owner,c.id)}">${esc(index.species[s.owner].label)}</a>.</p>`:''}
        <p><strong>Derived</strong> · ${hasReferenceRelease?esc(referenceStatus(s))+(s.referenceAssembly?' · '+referenceCoverageText(referenceFeature(s,c.id,threshold==='T1'?1:2)):''):sources.length?esc(sourceCounts(sources[0])||'Source only'):'No qualifying annotation at this tier'}</p>
        ${groups.length?`<p><strong>Published</strong> · ${matrixQuantity(groups.length,'tasks')}</p>`:''}
        ${groups.map(g=>testDetails(t,g,c.id)).join('')}
        ${tests.map(v=>`<h4>Planned published evaluation</h4><a href="${taskLink(v)}">${esc(v.title)}</a><p>${esc(v.scope)}</p><h4>Protocol</h4><strong>${esc(tasks[v.task_id]._protocols.find(p=>p.id===v.protocol_id).name)}</strong><p>${esc(v.preparation)}</p><small>${resourceLinks(v)}</small>`).join('')}
        ${items.length&&!hasReferenceRelease?'<h4>Largest coverage at each threshold</h4>'+byPolicy('T1')+byPolicy('T12'):''}
        ${hasReferenceRelease?(sources.length?'<h4>Providers contributing to this count</h4>'+sources.map(e=>evidenceCard(e,esc,c.id)).join(''):''):sources.map((v,i)=>{
          const tiers=items.filter(e=>e.release===v.release&&inTier(e,threshold));
          const base=tiers.find(e=>e.cat==='T1')?.t||0;
          const delta=v.cat==='T2'&&v.t!=null?' · '+matrixNumber(v.t-base)+' additional counted windows from T2 on this release':'';
          return `<h4>${i?'Alternative annotation':'Displayed annotation'}</h4><p>${esc(sourceCounts(v))}${delta}</p>${tiers.map(e=>evidenceCard(e,esc)).join('')}`;
        }).join('')}
        <a href="${annotationLink(t,c.id)}">Open species in Annotations ↗</a>`;
      dialog.showModal();dialog.scrollTop=0;
    };
    dialog.onclick=e=>{if(e.target===dialog||e.target.closest('a[href^="#"]'))dialog.close();};
    q('.pl-tier').value=threshold;
    q('.pl-tier').onchange=e=>{threshold=e.target.value;update(false);};
    [stage,only].forEach(el=>el.onchange=()=>update());
    branch.onchange=()=>{syncTaxonomyScope(branch.value);update();};
    layout.onchange=()=>{syncRowLayout(layout.value,'allSpecies');update();};
    search.oninput=()=>update();
    q('.at-reset').onclick=()=>{expanded.clear();layout.value='allSpecies';syncRowLayout(layout.value,'allSpecies');stage.value=only.value=branch.value=search.value='';syncTaxonomyScope('');q('.pl-tier').value=threshold='T12';update();};
    q('.policy-selection-details').onchange=e=>{
      if(!e.target.matches('.plan-selection-input'))return;
      e.target.checked?active.add(e.target.value):active.delete(e.target.value);update(false);
    };
    q('.plan-reset').onclick=()=>{
      choices.forEach(s=>active.add(s.id));
      root.querySelectorAll('.plan-selection-input').forEach(el=>el.checked=true);update(false);
    };
    update();
  }
  return {render};
}
