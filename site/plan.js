"use strict";
function createPlanExplorer(root,{db,esc,tasks}){
  const policy=db.evaluation_policies[0];
  const evals=Object.fromEntries(db.evaluations.map(e=>[e.id,e]));
  const choices=db.policy_selections.filter(s=>s.policy_id===policy.id).sort((a,b)=>a.sort_order-b.sort_order);
  let threshold='T12';
  const active=new Set(choices.map(s=>s.id));
  const index=db.coverage.projectIndex, mapping=annotationAtlas.planning;
  const selectedSpecies=Object.values(annotationRecords).filter(s=>s.owner===s.ncbi_taxid||s.supplement);
  const link=(url,label)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  const anchor=s=>mapping.columns.find(c=>c.id===mapping.tasks[s.task_id]).related_feature;
  const annotationLink=(t,id)=>'#view=annotations&species='+t+'&element='+id;
  const taskLink=s=>'#view=evaluations&mode=tasks&task='+encodeURIComponent(s.task_id);
  const short=new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:1});
  const floorShort=new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:1,roundingMode:'floor'});
  const record=t=>annotationRecords[t];
  const role=s=>s.role+(s.supplement?"+":s.role==="OD"&&!s.active?"*":"");
  const tag=s=>`<span class="pl-role ${s.role}">${role(s)}</span>`;
  const expanded=new Set();
  const filters={layout:"allSpecies",stage:"",branch:"",published:'',query:""};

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

  function render(){
    const step=db.plan_steps.find(s=>s.id===policy.step_id);
    const stages=[
      {id:'',label:'ID + OD',note:'Development (ID) and final evaluation (OD) species.'},
      {id:'ID',label:'ID',note:'Species used for development.'},
      {id:'OD',label:'OD',note:'Species reserved for final evaluation, including distance-only OD.'},
      {id:'OD*',label:'Distance-only OD',note:'Final evaluation species with no additional genome excluded by the distance rule.'}
    ];
    const tests=[
      {id:'',label:'All selections',note:'Focal species and selected relatives. A plus sign marks a relative used only for the indicated feature.'},
      {id:'focal',label:'Focal species',note:'One ID and one OD species per cellular clade.'},
      {id:'supplement',label:'Selected relatives',note:'Species already inside a focal radius. Only features that fill a gap appear here.'},
      {id:'yes',label:'With a published test',note:'Requires a published test checked in the protocol list below.'}
    ];
    const options=specs=>specs.map(o=>`<option value="${o.id}">${esc(o.label)}</option>`).join('');
    const branches=new Set(index.clades.filter(c=>c.ids.some(t=>record(t).owner===t))
      .flatMap(c=>[c.branch,...index.ancestors[c.branch]]));
    root.innerHTML=`<section class="atlas plan" id="plan-${esc(step.id)}">
      <div class="plan-step-heading"><h2>ID &amp; OD evaluation coverage</h2><span><a href="#view=annotations">Annotations</a> · <a href="#view=evaluations">Evaluations</a></span></div>
      <p>Derived evals show annotation coverage available to build window tests. Published evals count selected tests for each species. OD stays sealed until the final model and protocol are fixed.</p>
      <div class="at-controls pl-filters">
        <label>Row layout<select class="pl-view counted" aria-describedby="pl-row-note">${options(matrixViews)}</select></label>
        <label>Selection<select class="pl-stage counted" aria-describedby="pl-stage-note">${options(stages)}</select></label>
        <label>Species included<select class="pl-published counted" aria-describedby="pl-species-note">${options(tests)}</select></label>
        <label>Branch<select class="pl-branch"><option value="">All branches</option>${Object.entries(index.branches).filter(([k])=>branches.has(k)).map(([k,v])=>`<option value="${k}">${esc(v.join(' › '))}</option>`).join('')}</select></label>
        <label>Find<input type="search" class="pl-search" placeholder="Species, group or ID"></label>
        <button class="secondary at-reset">Reset</button>
      </div>
      <div class="matrix-notes" aria-live="polite"></div>
      <div class="tier-policies"><label>Derived labels <select class="pl-tier"><option value="T1">T1 only</option><option value="T12">T1 + T2</option></select></label><span class="pl-gain" aria-live="polite"></span><a href="#view=sources&sourceView=providers">Tier definitions ↗</a></div>
      <div class="pl-keys"><span class="cur-key">T1</span><span class="pred-key">Includes T2</span><span class="pl-count-key"></span><span><b>≥</b> lower bound</span><span><b>•</b> source only</span><span><b>–</b> no qualifying label (Derived) or no selected test (Published)</span><span><b>OD*</b> distance only</span><span><b>ID+ / OD+</b> selected relative · blank cells outside scope</span></div>
      <div class="at-main"><div class="project-trail"></div><div class="at-scroll plan-matrix-wrap" tabindex="0" role="region" aria-label="Selected species coverage">
        <table class="at-matrix plan-matrix feature-grid" aria-label="Selected species, annotation coverage and published tests"></table></div>
        <div class="at-caption pl-summary" role="status"></div>
      </div>
      <div class="plan-options">
        <details><summary>How to read coverage</summary>
          <p>Select a cell for exact counts and sources. Prefer releases with counted T1 windows, then other counted references, then Carbon-A or TOGA. Within each group choose the largest number of windows. Within a release T1 + T2 counts overlapping windows once. The reference can change between thresholds. This is available coverage. Prefer T1 for primary tests and report T2 supplements separately. A region is a distinct interval, including strand where supplied. Each complete 2,048 bp window counts once if it overlaps any positive base. A dot means the source supplies other units or no coordinates. Neutrality cannot be inferred from an empty cell.</p>
          <p>Gene completion and promoter strength measure different outcomes from CDS and promoter presence. Derived lncRNA measures genomic overlap. The published lncRNA test distinguishes spliced lncRNA from mRNA. Published counts refer to selected tests, independent of the annotation tier. Select a count to see the protocol. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/evaluation-policy.md">Selection policy</a> · <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/annotation-policy.md">Sources and counting rules</a></p>
        </details>
        <details class="policy-selection-details"><summary>Published species selections and protocols</summary>${selectionTable()}<button class="secondary plan-reset" type="button">Restore published selections</button><p>Checkbox changes affect this view only.</p></details>
      </div>
      <dialog class="pl-detail" aria-labelledby="pl-detail-title"><form method="dialog"><button aria-label="Close details">×</button></form><div></div></dialog>
    </section>`;
    const q=x=>root.querySelector(x),table=q('.plan-matrix'),wrap=q('.at-scroll'),dialog=q('dialog');
    const stage=q('.pl-stage'),only=q('.pl-published'),branch=q('.pl-branch'),search=q('.pl-search');
    const layout=q('.pl-view');layout.value=filters.layout;
    stage.value=filters.stage;branch.value=filters.branch;search.value=filters.query;only.value=filters.published;
    table.style.setProperty('--rail-width',indexRailWidth+'px');
    const all=projectRows(index,'allSpecies',new Set(),new Set(selectedSpecies.map(s=>s.ncbi_taxid))).filter(r=>r.ids.length);
    let columns,selected;
    const slices=(t,c)=>selected.filter(s=>s.species_ncbi_taxid===t&&mapping.tasks[s.task_id]===c);
    function headers(derived,tests){
      const band=(kind,n)=>n?`<th scope="colgroup" colspan="${n}" data-block="${kind}"><span>${kind} evals</span></th>`:'';
      const selected=tests.length?`<th data-group="published" scope="colgroup" colspan="${tests.length}">Test count</th>`:'';
      return `<thead><tr>${indexCorner(layout.value).replaceAll('__ROWSPAN__','3')}${band('Derived',derived.length)}${band('Published',tests.length)}</tr>
        <tr>${featureGroupHeaders(derived,esc)}${selected}</tr>
        <tr>${featureLeafHeaders(columns,esc)}</tr></thead>`;
    }
    const planned=(s,f)=>!s.supplement||Object.hasOwn(s.supplement,f);
    function button(t,c,paired){
      const context=[role(record(t)),index.species[t].label,c.display_name];
      const empty=why=>`<span class="pl-empty" title="${why}" aria-label="${why}">–</span>`;
      const cell=(cls,cat,description,value)=>{
        const detail=esc([...context,...description].filter(Boolean).join(' · '));
        return `<button class="${cls}" data-cat="${cat}" data-ncbi-taxid="${t}" data-plan-feature="${c.id}" title="${detail}" aria-label="${detail}">${value}</button>`;
      };
      if(c.parent_id==='published'){
        const matches=slices(t,c.id);
        if(!matches.length)return empty('No published test selected');
        return cell('pl-test','',[matrixQuantity(matches.length,'selected tests'),...matches.map(s=>s.title)],matches.length);
      }
      if(!planned(record(t),c.id))return '<span class="pl-empty" aria-label="Outside this relative’s selection" title="Outside this relative’s selection"></span>';
      const src=labelOptions(record(t).features[c.id],threshold)[0];
      if(!src)return empty('No qualifying annotation at this tier');
      const windows=src.t!=null?(src.bound?'≥'+floorShort.format(src.t):short.format(src.t)):null;
      const value=paired?(windows??'•'):`<span>${src.n!=null?short.format(src.n):'•'}</span><small>${windows??'–'}</small>`;
      return cell('pl-anno',src.cat,[tierName(src.cat==='T2'?'T12':'T1'),sourceCounts(src),src.m],value);
    }
    function update(resetScroll=true){
      Object.assign(filters,{layout:layout.value,stage:stage.value,branch:branch.value,published:only.value,query:search.value});
      selected=choices.filter(s=>active.has(s.id));
      const query=search.value.trim().toLowerCase();
      const inScope=all.filter(r=>{
        const t=r.ids[0];
        return withinBranch(index,r.branch,branch.value)&&
          (!query||[t,r.label,r.common,r.displayLabel,index.species[t].key,index.species[t].alias].join(' ').toLowerCase().includes(query));
      });
      const published=new Set(selected.map(s=>s.species_ncbi_taxid));
      const rowsFor=(stage,only)=>inScope.filter(r=>{
        const t=r.ids[0],s=record(t);
        return (!stage||stage===s.role||stage===role(s))&&(!only||(only==='yes'?published.has(t):only==='supplement'?!!s.supplement:!s.supplement));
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
      const used=new Set(shown.map(s=>mapping.tasks[s.task_id]));
      const derived=annotationAtlas.features.map(id=>classById[id]);
      const outcomes=mapping.columns.filter(c=>used.has(c.id)).map(c=>({...c,parent_id:'published'}));
      columns=[...derived,...outcomes];
      const extra=outcomes.length;
      matrixNotes(q('.matrix-notes'),[
        ['Rows',rowNote(layout.value,displayed),'pl-row-note'],
        ['Selection',stageNote,'pl-stage-note'],
        ['Species',speciesNote,'pl-species-note'],
        ['Columns',extra?`${columns.length} in total. ${derived.length} derived features and ${extra} published ${extra===1?'outcome':'outcomes'}.`:`${derived.length} derived features. No published tests selected for these species.`]
      ]);
      table.style.setProperty('--columns',columns.length);
      table.innerHTML=`<colgroup><col style="width:var(--rail-width)"><col style="width:96px"><col style="width:88px"><col style="width:204px"></colgroup><colgroup span="${derived.length}"></colgroup>${extra?`<colgroup class="pl-published-cols" span="${extra}"></colgroup>`:''}${headers(derived,outcomes)}
        <tbody>${coverageIndexLayout(displayed).map(entry=>{
          const ids=[...entry.row.ids].sort((a,b)=>role(record(a)).localeCompare(role(record(b))));
          const paired=ids.length>1;
          if(paired)entry.row={...entry.row,common:''};
          const badge=paired?`<span class="pl-members">${ids.map(t=>
            `<span title="${esc(index.species[t].name)}">${tag(record(t))} ${esc(index.species[t].label)}</span>`).join('')}</span>`:tag(record(ids[0]));
          const cells=columns.map(c=>{
            const value=paired?ids.map(t=>`<div class="pl-pair ${record(t).role}">${button(t,c,true)}</div>`).join(''):button(ids[0],c,false);
            return `<td data-group="${c.parent_id}">${value}</td>`;
          }).join('');
          return `<tr data-plan-row="${esc(entry.row.id)}" ${paired?'':'data-taxid="'+ids[0]+'"'}>${matrixIndex(entry,{esc,count:badge})}${cells}</tr>`;
        }).join('')}</tbody>`;
      q('.pl-count-key').textContent='Derived · regions above positive 2-kb windows'+
        (displayed.some(r=>r.ids.length>1)?' · Paired rows show ID above OD, with window counts for Derived.':'');
      const counted=k=>rows.reduce((n,r)=>n+annotationAtlas.features.filter(f=>planned(record(r.ids[0]),f)&&record(r.ids[0]).features[f]?.some(e=>inTier(e,k)&&e.t>0)).length,0);
      const first=counted('T1'),second=counted('T12');
      q('.pl-gain').textContent=`${matrixNumber(first)} species × feature cells with T1 windows · T2 adds ${matrixNumber(second-first)} · ${matrixNumber(second)} combined`;
      const ids=rows.filter(r=>record(r.ids[0]).role==='ID').length;
      q('.pl-summary').textContent=rows.length?`${ids} ID · ${rows.length-ids} OD · ${shown.length} published species selections · Select a cell for exact counts, reference and protocol.`:'No selected species match these filters.';
      if(resetScroll)wrap.scrollTo(0,0);
      bindMatrixPaths(table,q('.project-trail'),'Point to a row for its lineage. Select a cell to inspect the evidence.');
    }
    table.onclick=event=>{
      const toggle=event.target.closest('[data-expand-organisms]');
      if(toggle){toggleRow(expanded,toggle.dataset.expandOrganisms);update(false);return;}
      const b=event.target.closest('button[data-plan-feature]');
      if(!b)return;
      const t=+b.dataset.ncbiTaxid,s=record(t),c=columns.find(x=>x.id===b.dataset.planFeature);
      const published=c.parent_id==='published';
      const items=published?[]:s.features[c.id]||[],sources=labelOptions(items,threshold),tests=published?slices(t,c.id):[];
      const byPolicy=k=>{
        const e=labelOptions(items,k)[0];
        return '<small>'+tierName(k)+' · '+(e?esc((sourceCounts(e)||'Reported only')+' · '+e.provider+' · '+(e.assembly||e.m)):'No evidence')+'</small>';
      };
      dialog.querySelector('div').innerHTML=`<small>${tag(s)} ${esc(index.species[t].name)} · Clade <a href="taxonomy/#clade=${esc(s.clade_id)}">${esc(index.clades.find(r=>r.clade_id===s.clade_id).label)}</a></small>
        <h3 id="pl-detail-title">${esc(index.species[t].label)} · ${esc(c.display_name)}</h3><p>${esc(c.definition)}</p>
        ${s.supplement?`<p>Reserved with <a href="${annotationLink(s.owner,c.id)}">${esc(index.species[s.owner].label)}</a>. This relative adds spatial support for ${esc(c.display_name)} at ${s.supplement[c.id]===1?'T1':'T1 + T2'} without excluding another species.</p>`:''}
        ${tests.map(v=>`<h4>Selected published test</h4><a href="${taskLink(v)}">${esc(v.title)}</a><p>${esc(v.scope)}</p><h4>Protocol</h4><strong>${esc(tasks[v.task_id]._protocols.find(p=>p.id===v.protocol_id).name)}</strong><p>${esc(v.preparation)}</p><small>${resourceLinks(v)}</small>`).join('')}
        ${items.length?'<h4>Preferred release at each threshold</h4>'+byPolicy('T1')+byPolicy('T12'):''}
        ${sources.map((v,i)=>{
          const tiers=items.filter(e=>e.release===v.release&&inTier(e,threshold));
          const base=tiers.find(e=>e.cat==='T1')?.t||0;
          const delta=v.cat==='T2'&&v.t!=null?' · '+matrixNumber(v.t-base)+' additional counted windows from T2 on this release':'';
          return `<h4>${i?'Alternative annotation':'Displayed annotation'}</h4><p>${esc(sourceCounts(v))}${delta}</p>${tiers.map(e=>evidenceCard(e,esc)).join('')}`;
        }).join('')}
        <a href="${annotationLink(t,c.related_feature||c.id)}">Open species in Annotations ↗</a>`;
      dialog.showModal();dialog.scrollTop=0;
    };
    dialog.onclick=e=>{if(e.target===dialog||e.target.closest('a[href^="#"]'))dialog.close();};
    q('.pl-tier').value=threshold;
    q('.pl-tier').onchange=e=>{threshold=e.target.value;update(false);};
    [stage,only,branch,layout].forEach(el=>el.onchange=()=>update());
    search.oninput=()=>update();
    q('.at-reset').onclick=()=>{expanded.clear();layout.value='allSpecies';stage.value=only.value=branch.value=search.value='';q('.pl-tier').value=threshold='T12';update();};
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
