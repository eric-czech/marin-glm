"use strict";
function createPlanExplorer(root,{db,esc,tasks,taskList,coverageMatrix}){
  const policy=db.evaluation_policies[0];
  const evals=Object.fromEntries(db.evaluations.map(e=>[e.id,e]));
  const meta=Object.fromEntries(db.coverage.tasks.map(t=>[t.id,t]));
  const choices=db.policy_selections.filter(s=>s.policy_id===policy.id).sort((a,b)=>a.sort_order-b.sort_order);
  const active=new Set(choices.map(s=>s.id));
  const shape=coverageSymbolSVG;
  const labels={ID:'Development monitoring',OD:'Final species test'};
  const link=(url,label,html=false)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${html?label:esc(label)}</a>`;
  const assignmentsFor=(tid,row,feature)=>coverageCellAssignments(meta[tid],row,feature,snapshot.field);
  const matches=(s,a)=>s.species_taxid===a.taxid&&s.protocol_id===a.protocol&&a.collections.includes(s.evaluation_id);
  const selectionsFor=(tid,row,feature)=>choices.filter(s=>active.has(s.id)&&s.task_id===tid&&assignmentsFor(tid,row,feature).some(a=>matches(s,a)));
  const selectedAssignments=(tid,row,feature)=>assignmentsFor(tid,row,feature).filter(a=>choices.some(s=>active.has(s.id)&&s.task_id===tid&&matches(s,a)));
  const hideTooltip=()=>{const tip=root.querySelector('.plan-tooltip');if(tip)tip.hidden=true;};
  window.addEventListener('scroll',hideTooltip,{passive:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hideTooltip();});
  const expanded=new Set();
  let snapshot,widthObserver,organismView=db.coverage.organismViews.default;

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
      return `<tr data-policy-selection="${esc(s.id)}"><td><label class="policy-choice"><input class="plan-selection-input" type="checkbox" value="${esc(s.id)}" ${active.has(s.id)?'checked':''} aria-label="Include ${esc(s.title)}"><span class="policy-label policy-${s.distribution.toLowerCase()}">${s.distribution}</span></label></td><td><a href="#view=evaluations&mode=tasks&task=${encodeURIComponent(t.id)}">${esc(s.title)}</a></td><td>${esc(p.name)}<small>${esc(evals[s.evaluation_id].name)}${v?' · '+esc(v.name):''}</small><details><summary>Scope</summary><p>${esc(s.scope)}</p></details></td><td>${esc(s.purpose)}<small>${esc(s.preparation)}</small></td><td>${resourceLinks(s)} · <a href="#view=annotations&species=${s.species_taxid}&element=${s.task_id.includes('promoter')?'Promoter':s.task_id.includes('lncrna')?'ncRNA':'CDS'}">Species evidence</a></td></tr>`;
    }).join('')}</tbody></table></div>`;
  }

  function render(){
    // Use the actual unfiltered Evaluations projection. Policy marks cannot
    // change its tasks, scientific classifications, taxonomy or source shapes.
    snapshot=coverageMatrix.snapshot(taskList,{taxonDetail:organismView,expandedRows:[...expanded].join(',')});
    const {rows,features}=snapshot,entries=coverageIndexLayout(rows);
    const step=db.plan_steps.find(s=>s.id===policy.step_id);
    root.innerHTML=`<section class="plan" id="plan-${esc(step.id)}">
      <div class="plan-step-heading"><h2>${step.sort_order}. ${esc(step.title)}</h2><a href="#view=evaluations">Task definitions and full coverage in Evaluations</a></div>
      <p>Published species slices share the <a href="#view=annotations">annotation holdouts</a>. ID guides development. OD results and any OD head fitting stay sealed until the model and protocol are fixed. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/evaluation-policy.md">Panel rationale and release checks</a></p><div class="plan-summary" role="status" aria-live="polite"></div>
      <div class="plan-legend-line"><strong>Selection</strong><span class="plan-legend"><span class="plan-keybox policy-id">${shape('circle')}</span>ID: development monitoring</span><span class="plan-legend"><span class="plan-keybox policy-od">${shape('circle')}</span>OD: final species test</span><span class="plan-legend partial-legend" hidden><span class="plan-keybox partial-key">${shape('circle')}</span>Corner border: selected for some organisms in this row</span></div>
      <div class="plan-legend-line"><strong>Task type (color)</strong>${db.coverage.modes.map((m,i)=>`<span class="plan-legend mode-${i}">${shape('circle')}${esc(m)}</span>`).join('')}</div>
      <div class="plan-legend-line"><strong>Evaluation source (shape)</strong>${db.coverage.sources.map(s=>`<span class="plan-legend">${shape(s.shape)}${esc(s.label)}</span>`).join('')}</div>
      <div class="plan-options"><details class="policy-selection-details"><summary>Selected tasks and protocols</summary>${selectionTable()}<button class="secondary plan-reset" type="button">Restore policy selection</button><p>Checkbox changes affect this browser view only. The published policy is stored in the <a href="data/catalogue.sqlite">database</a>.</p></details>
      <label class="plan-organisms-control">Organisms<select class="plan-organism-view">${matrixViews.map(v=>`<option value="${v.id}" ${v.id===organismView?'selected':''}>${esc(v.label)}</option>`).join('')}</select></label></div>
      <div class="project-trail"></div><div class="plan-matrix-wrap" tabindex="0" role="region" aria-label="Condensed evaluation policy coverage"><table class="plan-matrix" aria-label="Default evaluation coverage with ID and OD selections"><colgroup><col><col class="plan-domain-col"><col class="plan-clade-col"><col class="plan-organism-col">${features.map(()=>'<col>').join('')}</colgroup>${coverageHeaderHTML(features,indexCorner(),'plan')}<tbody>${entries.map(entry=>{
        const r=entry.row;
        return `<tr data-plan-row="${esc(r.id)}" class="${entry.divisionSpan?'matrix-division-start':''}">${matrixIndex(entry,{esc})}${r.cells.map((c,i)=>{
          const n=c.tasks.length,shade=n?Math.min(.17,.025+Math.log2(n+1)*.022):0;
          return `<td class="plan-cell ${i===0||features[i].group!==features[i-1].group?'group-start':''}" data-plan-row="${esc(r.id)}" data-plan-feature="${esc(c.feature)}" style="background:rgba(45,72,58,${shade.toFixed(3)})"><div class="plan-marks">${c.tasks.map(tid=>{
            const m=meta[tid];
            return `<button type="button" class="plan-mark mode-${m.mode}${m.protein?' protein':''}${tasks[tid].status==='source-limited'?' panel':''}" data-plan-task="${esc(tid)}" data-plan-row="${esc(r.id)}" data-plan-feature="${esc(c.feature)}" aria-label="${esc(tasks[tid].name+'; '+r.name+'; '+features[i].label)}">${shape(db.coverage.sources[m.source].shape)}</button>`;
          }).join('')}</div></td>`;
        }).join('')}</tr>`;
      }).join('')}</tbody></table></div><div class="plan-tooltip" id="plan-task-tooltip" role="tooltip" hidden></div></section>`;
    const matrix=root.querySelector('.plan-matrix'),matrixWrap=root.querySelector('.plan-matrix-wrap');
    const size=()=>{coverageSizeColumns(matrix,matrixWrap.clientWidth,indexWidths(matrixWrap.clientWidth),66);matrixWrap.style.setProperty('--matrix-header-height',matrix.tHead.offsetHeight+'px');};
    widthObserver?.disconnect();if(window.ResizeObserver){widthObserver=new ResizeObserver(size);widthObserver.observe(matrixWrap);}size();
    bindMatrixPaths(matrix,root.querySelector('.project-trail'));
    matrix.addEventListener('click',e=>{
      const button=e.target.closest('[data-expand-organisms]');
      if(!button)return;
      const id=button.dataset.expandOrganisms,top=matrixWrap.scrollTop,left=matrixWrap.scrollLeft;
      toggleRow(expanded,id);
      const wasOpen=root.querySelector('.policy-selection-details').open;
      render();
      root.querySelector('.policy-selection-details').open=wasOpen;
      root.querySelector('.plan-matrix-wrap').scrollTo(left,top);
      root.querySelector('[data-expand-organisms="'+id+'"]')?.focus({preventScroll:true});
    });
    update();
    const q=sel=>root.querySelector(sel),tip=q('.plan-tooltip');
    q('.plan-organism-view').addEventListener('change',e=>{organismView=e.target.value;render();});
    q('.policy-selection-details').addEventListener('change',e=>{
      if(!e.target.matches('.plan-selection-input'))return;
      e.target.checked?active.add(e.target.value):active.delete(e.target.value);update();
    });
    q('.plan-reset').addEventListener('click',()=>{choices.forEach(s=>active.add(s.id));for(const input of root.querySelectorAll('.plan-selection-input'))input.checked=true;update();});
    const targetOf=e=>e.target.closest('[data-plan-task],thead [data-plan-feature]');
    const show=(target,x,y)=>{
      if(target.dataset.planTask){
        const id=target.dataset.planTask,t=tasks[id],row=target.dataset.planRow,f=target.dataset.planFeature;
        const chosen=selectionsFor(id,row,f),context=assignmentsFor(id,row,f),picked=selectedAssignments(id,row,f);
        const scopedSources=coverageProtocolSources(t,picked.length?picked:context);
        tip.innerHTML=`<strong>${esc(t.name)}</strong><p>${esc(db.coverage.modes[meta[id].mode])} · ${esc(t._outputLabel)}</p><dl><dt>Evaluation</dt><dd>${esc((scopedSources.collections.length?scopedSources.collections:t._collectionNames).join('; '))}</dd><dt>Paper</dt><dd>${esc((scopedSources.papers.length?scopedSources.papers:t._paperNames).join('; '))}</dd><dt>Models</dt><dd>${esc((scopedSources.models.length?scopedSources.models:t._modelNames).join('; ')||'No task-specific model run cited')}</dd><dt>Selection</dt><dd>${chosen.length?chosen.map(s=>s.distribution+' · '+labels[s.distribution]).join('; '):'Not selected'}</dd></dl>${chosen.map(s=>`<p><strong>Selected protocol:</strong> ${esc(t._protocols.find(p=>p.id===s.protocol_id).name)}</p><p><strong>Selected scope:</strong> ${esc(s.scope)}</p><p><strong>Inputs:</strong> ${esc(s.preparation)}</p>`).join('')}${context.length?`<p><strong>Organisms:</strong> ${esc([...new Set(context.map(a=>a.organism))].slice(0,4).join('; '))}${new Set(context.map(a=>a.organism)).size>4?' …':''}</p>`:''}${target.classList.contains('partial')?`<p><strong>Selected organisms:</strong> ${esc([...new Set(picked.map(a=>a.organism))].join('; '))}</p>`:''}`;
      }else{
        const f=features.find(f=>f.id===target.dataset.planFeature);tip.innerHTML=`<strong>${esc(f.label)}</strong><p>${esc(f.definition)}</p><p>${esc(f.sampling)}</p>`;
      }
      target.setAttribute('aria-describedby','plan-task-tooltip');tip.hidden=false;
      const r=tip.getBoundingClientRect();tip.style.left=Math.max(6,Math.min(x+12,innerWidth-r.width-6))+'px';tip.style.top=Math.max(6,Math.min(y+14,innerHeight-r.height-6))+'px';
    };
    q('table.plan-matrix').addEventListener('pointermove',e=>{const t=targetOf(e);if(t)show(t,e.clientX,e.clientY);else tip.hidden=true;});
    q('table.plan-matrix').addEventListener('focusin',e=>{const t=targetOf(e);if(t){const r=t.getBoundingClientRect();show(t,r.right,r.bottom);}});
    q('table.plan-matrix').addEventListener('pointerleave',()=>tip.hidden=true);
    q('table.plan-matrix').addEventListener('focusout',()=>tip.hidden=true);
    matrixWrap.addEventListener('scroll',()=>tip.hidden=true,{passive:true});
    q('table.plan-matrix').addEventListener('click',e=>{const t=targetOf(e);if(t?.dataset.planTask){tip.hidden=true;location.hash='view=evaluations&mode=tasks&task='+encodeURIComponent(t.dataset.planTask);}});
  }

  function update(){
    const chosenTasks=new Set();let total=0,covered=0;
    for(const b of root.querySelectorAll('.plan-mark')){
      const id=b.dataset.planTask,selected=selectionsFor(id,b.dataset.planRow,b.dataset.planFeature),yes=selected.length>0;
      b.classList.toggle('chosen',yes);
      b.classList.toggle('policy-id',selected.some(s=>s.distribution==='ID'));
      b.classList.toggle('policy-od',selected.some(s=>s.distribution==='OD'));
      const allOrganisms=new Set(assignmentsFor(id,b.dataset.planRow,b.dataset.planFeature).map(a=>a.organismRow));
      const selectedOrganisms=new Set(selectedAssignments(id,b.dataset.planRow,b.dataset.planFeature).map(a=>a.organismRow));
      const partial=yes&&selectedOrganisms.size<allOrganisms.size;b.classList.toggle('partial',partial);
      if(yes){chosenTasks.add(id);b.dataset.selection=selected[0].distribution;}else delete b.dataset.selection;
      b.setAttribute('aria-label',tasks[id].name+'; '+(selected[0]?selected[0].distribution+' · '+labels[selected[0].distribution]:'Not selected')+'; '+b.dataset.planRow+'; '+b.dataset.planFeature);
    }
    for(const c of root.querySelectorAll('.plan-cell')){if(!c.querySelector('.plan-mark')||c.parentElement.querySelector('.matrix-organism.child'))continue;total++;covered+=Boolean(c.querySelector('.plan-mark.chosen'));}
    root.querySelector('.partial-legend').hidden=!root.querySelector('.plan-mark.partial');
    const selected=choices.filter(s=>active.has(s.id)),id=selected.filter(s=>s.distribution==='ID').length,od=selected.length-id;
    const preparation=selected.filter(s=>s.requires_preparation).length;
    root.querySelector('.plan-summary').innerHTML=`<span><strong>${covered} of ${total}</strong> organism-group / training-data combinations have selected tasks</span><span><strong>${chosenTasks.size}</strong> published tasks · species slices <strong>${id} ID</strong> · <strong>${od} OD</strong></span><span><strong>${preparation}</strong> ${preparation===1?'slice requires':'slices require'} overlap removal</span>`;
  }
  return {render};
}
