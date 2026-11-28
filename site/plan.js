"use strict";
function createPlanExplorer(root,{db,esc,tasks,taskList,coverageMatrix}){
  const policy=db.evaluation_policies[0],nodes=Object.fromEntries(db.coverage.presentation.nodes.map(n=>[n.id,n]));
  const evals=Object.fromEntries(db.evaluations.map(e=>[e.id,e]));
  const meta=Object.fromEntries(db.coverage.tasks.map(t=>[t.id,t]));
  const initial=new Set(db.policy_collections.filter(c=>c.policy_id===policy.id&&c.selected).map(c=>c.evaluation_id));
  const selected=new Set(initial),initialTasks=new Set(db.policy_tasks.filter(t=>t.policy_id===policy.id).map(t=>t.task_id)),selectedTasks=new Set(initialTasks);
  const eligibility={};
  for(const d of db.policy_task_decisions.filter(d=>d.policy_id===policy.id)){
    (eligibility[d.evaluation_id]??={})[d.task_id]={eligible:d.eligible,note:d.note,rows:JSON.parse(d.rows_json),features:JSON.parse(d.features_json)};
  }
  const construction=db.policy_constructions.filter(c=>c.policy_id===policy.id).map(c=>({...c,rows:JSON.parse(c.rows_json)}));
  const shape=coverageSymbolSVG;
  const link=(url,label)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  const eligible=(eid,tid,row,feature)=>{const s=eligibility[eid]?.[tid];return !eligibility[eid]||Boolean(s?.eligible&&(!s.rows||s.rows.includes(row))&&(!s.features||s.features.includes(feature)));};
  const selectedSources=(tid,row,feature)=>tasks[tid]._suites.filter(eid=>selected.has(eid)&&eligible(eid,tid,row,feature));
  const constructionFor=(row,feature)=>construction.filter(c=>c.feature_id===feature&&c.rows.includes(row));
  function lineage(id){const path=[];for(let n=nodes[id];n;n=nodes[n.parent])path.unshift(n);return path;}
  const hideTooltip=()=>{const tip=root.querySelector('.plan-tooltip');if(tip)tip.hidden=true;};
  window.addEventListener('scroll',hideTooltip,{passive:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hideTooltip();});
  let snapshot;
  function render(){
    // Obtain the real unfiltered Evaluations projection, never the current filters
    // or a separately maintained copy of its taxonomy/category assignments.
    snapshot=coverageMatrix.defaultSnapshot(taskList);
    const {rows,features}=snapshot,groups=[];
    const display=new Set(['eukaryota','animals','plants','fungi','bacteria','archaea','viruses','unplaced','vertebrates','mammalia','aves','insecta','nematoda','cnidaria','land','angiosperms','monocots','eudicots','poaceae','arecales','ascomycota','basidiomycota','pseudomonadota','bacillota','cyanobacteriota','chlorobiota','duplodnaviria','riboviria','floreoviria','alveolata','stramenopiles','lycophytes','amoebozoa','apicomplexa','schizosaccharomycetes','rhodophyta','thermodesulfobacteriota']);
    for(const r of rows){
      const path=lineage(r.parent).filter(n=>display.has(n.id)||n.id===r.parent),key=path.map(n=>n.id).join('|'),prev=groups.at(-1);
      if(prev?.key===key)prev.rows.push(r);else groups.push({key,path,rows:[r]});
    }
    const bands=[];
    for(const g of groups){
      const domain=g.path.find(n=>n.rank==='Domain'||['viruses','unplaced'].includes(n.id))||g.path[0],major=g.path.find(n=>['animals','plants','fungi'].includes(n.id)),key=[domain?.id,major?.id].join('|');
      let band=bands.at(-1);if(band?.key!==key){band={key,domain,major,n:0,first:g};bands.push(band);}band.n+=g.rows.length;g.band=band;
    }
    const featureGroups=[];
    for(const f of features){const p=featureGroups.at(-1);if(p?.label===f.group)p.n++;else featureGroups.push({label:f.group,n:1});}
    const step=db.plan_steps.find(s=>s.id===policy.step_id);
    root.innerHTML=`<section class="plan" id="plan-${esc(step.id)}"><div class="plan-step-heading"><h2>${step.sort_order}. ${esc(step.title)}</h2><a href="#view=evaluations">Task definitions and full coverage in Evaluations</a></div><div class="plan-summary" role="status" aria-live="polite"></div><div class="plan-legend-line"><strong>Selection</strong><span class="plan-legend"><span class="plan-keybox">${shape('circle')}</span>Border: selected task</span><span class="plan-legend"><span class="plan-construction-key" aria-hidden="true">+</span>Dashed box: benchmark construction required</span></div><div class="plan-legend-line"><strong>Task type (color)</strong>${db.coverage.modes.map((m,i)=>`<span class="plan-legend mode-${i}">${shape('circle')}${esc(m)}</span>`).join('')}</div><div class="plan-legend-line"><strong>Evaluation source (shape)</strong>${db.coverage.sources.map(s=>`<span class="plan-legend">${shape(s.shape)}${esc(s.label)}</span>`).join('')}</div><div class="plan-options"><details><summary>Review or adjust selected evaluations</summary><div class="plan-selection"></div><button class="secondary plan-reset" type="button">Restore policy selection</button><p>Changes here apply to this browser view. Published choices are preserved in the <a href="data/catalogue.sqlite">database</a>.</p></details><details><summary>How to read the selection</summary><p>Coverage uses the default Evaluations view: no filters, grouped genomic features and selected organisms. Each symbol is a dataset–target task and can appear for several organisms and features. Task totals count each selected task once. An organism row may represent a species, a broader clade or an unspecified source population.</p><p>Selection applies to the released task variants described on hover. A public release may require accepting HF terms or using a billing project. Hollow shapes use protein inputs; faded shapes have specific source omissions recorded in Evaluations. Selection borders do not change those definitions.</p></details></div><div class="plan-matrix-wrap" tabindex="0" role="region" aria-label="Condensed evaluation policy coverage"><table class="plan-matrix" aria-label="Default evaluation coverage with selected tasks bordered"><colgroup><col class="plan-domain-col"><col class="plan-clade-col"><col class="plan-organism-col">${features.map(()=>'<col>').join('')}</colgroup><thead><tr><th rowspan="2" class="left">Division</th><th rowspan="2" class="left">Clade</th><th rowspan="2" class="left">Organism / clade</th>${featureGroups.map(g=>`<th class="group-start" colspan="${g.n}">${esc(g.label)}</th>`).join('')}</tr><tr>${features.map((f,i)=>`<th class="${i===0||f.group!==features[i-1].group?'group-start':''}"><button type="button" data-plan-feature="${esc(f.id)}">${esc(f.label)}</button></th>`).join('')}</tr></thead><tbody>${groups.map(g=>{
      const {domain,major}=g.band,rest=g.path.filter(n=>n!==domain&&n!==major);
      return g.rows.map((r,j)=>`<tr data-plan-row="${esc(r.id)}">${j===0&&g.band.first===g?`<th class="plan-domain" scope="rowgroup" rowspan="${g.band.n}">${domain?link(domain.sources[0],domain.label):''}${major?`<span>${link(major.sources[0],major.label)}</span>`:''}</th>`:''}${j===0?`<th class="plan-clade" scope="rowgroup" rowspan="${g.rows.length}" title="${esc(lineage(r.parent).map(n=>n.label).join(' / '))}">${rest.length?link(rest.at(-1).sources[0],rest.at(-1).label):'—'}</th>`:''}<th class="plan-organism ${r.kind==='species'?'species':''}" scope="row" title="${esc([r.name,r.common,r.displayLineage].filter(Boolean).join(' · '))}">${r.source?link(r.source,r.name):esc(r.name)}</th>${r.cells.map((c,i)=>{const n=c.tasks.length,shade=n?Math.min(.17,.025+Math.log2(n+1)*.022):0;return `<td class="plan-cell ${i===0||features[i].group!==features[i-1].group?'group-start':''}" data-plan-row="${esc(r.id)}" data-plan-feature="${esc(c.feature)}" style="background:rgba(45,72,58,${shade.toFixed(3)})"><div class="plan-marks">${c.tasks.map(tid=>{const m=meta[tid];return `<button type="button" class="plan-mark mode-${m.mode}${m.protein?' protein':''}${tasks[tid].status==='source-limited'?' panel':''}" data-plan-task="${esc(tid)}" data-plan-row="${esc(r.id)}" data-plan-feature="${esc(c.feature)}" aria-label="${esc(tasks[tid].name+'; '+r.name+'; '+features[i].label)}">${shape(db.coverage.sources[m.source].shape)}</button>`;}).join('')}${constructionFor(r.id,c.feature).map(p=>`<button type="button" class="plan-construction-mark" data-construction="${esc(p.id)}" data-plan-row="${esc(r.id)}" aria-label="${esc(p.name+'; '+r.name+'; benchmark construction required')}">+</button>`).join('')}</div></td>`;}).join('')}</tr>`).join('');
    }).join('')}</tbody></table></div><div class="plan-tooltip" id="plan-task-tooltip" role="tooltip" hidden></div></section>`;
    settings();update();
    const q=sel=>root.querySelector(sel),tip=q('.plan-tooltip');
    q('.plan-selection').addEventListener('change',e=>{const s=e.target.dataset.kind==='task'?selectedTasks:selected;e.target.checked?s.add(e.target.value):s.delete(e.target.value);update();});
    q('.plan-reset').addEventListener('click',()=>{selected.clear();initial.forEach(id=>selected.add(id));selectedTasks.clear();initialTasks.forEach(id=>selectedTasks.add(id));settings();update();});
    const targetOf=e=>e.target.closest('[data-plan-task],.plan-construction-mark,thead [data-plan-feature]');
    const show=(target,x,y)=>{
      if(target.dataset.construction){const c=construction.find(c=>c.id===target.dataset.construction);tip.innerHTML=`<strong>${esc(c.name)}</strong><p>Benchmark construction required</p><p>${esc(c.note)}</p>`;}
      else if(target.dataset.planTask){
        const id=target.dataset.planTask,t=tasks[id],row=target.dataset.planRow,f=target.dataset.planFeature,chosen=selectedSources(id,row,f),context=f==='context-retrieval'?(meta[id].contextProtocols??[]).filter(p=>!p.population||meta[id].mappings.some(m=>m.row===row&&m.population===p.population)):[];
        tip.innerHTML=`<strong>${esc(t.name)}</strong><p>${esc(db.coverage.modes[meta[id].mode])} · ${esc(t._outputLabel)}</p><dl><dt>Evaluation</dt><dd>${esc(t._collectionNames.join('; '))}</dd><dt>Paper</dt><dd>${esc(t._paperNames.join('; '))}</dd><dt>Models</dt><dd>${esc(t._modelNames.join('; ')||(t._collectionModelNames.length?t._collectionModelNames.join('; ')+' (collection participants)':'No task-specific model run cited'))}</dd><dt>Selection</dt><dd>${selectedTasks.has(id)?'Selected individual task':chosen.length?chosen.map(eid=>esc(evals[eid].name)).join('; '):'Not selected'}</dd></dl>${context.map(p=>`<p>${esc(p.rationale)}</p>`).join('')}${chosen.filter(eid=>eligibility[eid]).map(eid=>`<p><strong>Released scope:</strong> ${esc(eligibility[eid][id].note)}</p>`).join('')}${!chosen.length&&!selectedTasks.has(id)?t._suites.filter(eid=>selected.has(eid)&&eligibility[eid]).map(eid=>`<p>${esc(eligibility[eid][id].note)}</p>`).join(''):''}`;
      }else{const f=features.find(f=>f.id===target.dataset.planFeature);tip.innerHTML=`<strong>${esc(f.label)}</strong><p>${esc(f.definition)}</p>`;}
      target.setAttribute('aria-describedby','plan-task-tooltip');tip.hidden=false;const r=tip.getBoundingClientRect();tip.style.left=Math.max(6,Math.min(x+12,innerWidth-r.width-6))+'px';tip.style.top=Math.max(6,Math.min(y+14,innerHeight-r.height-6))+'px';
    };
    q('table').addEventListener('pointermove',e=>{const t=targetOf(e);if(t)show(t,e.clientX,e.clientY);else tip.hidden=true;});
    q('table').addEventListener('focusin',e=>{const t=targetOf(e);if(t){const r=t.getBoundingClientRect();show(t,r.right,r.bottom);}});
    q('table').addEventListener('pointerleave',()=>tip.hidden=true);q('table').addEventListener('focusout',()=>tip.hidden=true);q('.plan-matrix-wrap').addEventListener('scroll',()=>tip.hidden=true,{passive:true});
    q('table').addEventListener('click',e=>{const t=targetOf(e);if(t?.dataset.planTask){tip.hidden=true;location.hash='view=evaluations&mode=tasks&task='+encodeURIComponent(t.dataset.planTask);}else if(t?.dataset.construction)window.open(construction.find(c=>c.id===t.dataset.construction).evidence_url,'_blank','noopener');});
  }
  function settings(){
    const r=root.querySelector('.plan-selection');
    r.innerHTML=[...initialTasks].map(tid=>`<label><input type="checkbox" data-kind="task" value="${esc(tid)}" ${selectedTasks.has(tid)?'checked':''}><span>${esc(tasks[tid].name)} <small>Individual task</small></span></label>`).join('')+db.evaluations.filter(e=>initial.has(e.id)).sort((a,b)=>(initial.has(b.id)-initial.has(a.id))||a.name.localeCompare(b.name)).map(e=>`<label><input type="checkbox" data-kind="collection" value="${esc(e.id)}" ${selected.has(e.id)?'checked':''}><span>${esc(e.name)}${eligibility[e.id]?'<small>Released tasks / variants only</small>':''}</span></label>`).join('');
  }
  function update(){
    const chosenTasks=new Set(),contributing=new Set();let total=0,covered=0,planned=0;
    for(const b of root.querySelectorAll('.plan-mark')){
      const id=b.dataset.planTask,sources=selectedSources(id,b.dataset.planRow,b.dataset.planFeature),yes=selectedTasks.has(id)||sources.length>0;
      b.classList.toggle('chosen',yes);if(yes){chosenTasks.add(id);sources.forEach(eid=>contributing.add(eid));if(selectedTasks.has(id))tasks[id]._suites.forEach(eid=>contributing.add(eid));}
    }
    for(const c of root.querySelectorAll('.plan-cell')){if(!c.querySelector('.plan-mark'))continue;total++;const yes=!!c.querySelector('.plan-mark.chosen'),construction=!!c.querySelector('.plan-construction-mark');covered+=yes;planned+=!yes&&construction;c.classList.toggle('planned',!yes&&construction);}
    root.querySelector('.plan-summary').innerHTML=`<span><strong>${covered} of ${total}</strong> organism × genomic feature combinations covered</span><span><strong>${planned}</strong> additional ${planned===1?'combination requires':'combinations require'} benchmark construction</span><span><strong>${chosenTasks.size}</strong> selected tasks from <strong>${contributing.size}</strong> evaluation collections</span>`;
  }
  return {render};
}
