"use strict";
window.coveragePopulationIds=function(id,populations,groups){
  const out=[],seen=new Set();
  for(let p=populations[id];p&&!seen.has(p.id);p=populations[p.parent_id]){out.push(p.id);seen.add(p.id);}
  for(const [group,members] of Object.entries(groups||{}))if(members.some(id=>seen.has(id))&&!seen.has(group))out.push(group);
  return out;
};
window.coverageSymbolSVG=(()=>{
  const shapes={circle:'<circle cx="6" cy="6" r="4.5"/>',square:'<rect x="1.5" y="1.5" width="9" height="9"/>',triangle:'<path d="M6 1 11 11H1Z"/>',diamond:'<path d="m6 0 6 6-6 6-6-6Z"/>',hexagon:'<path d="M3 1h6l3 5-3 5H3L0 6Z"/>',cross:'<path d="M4 0h4v4h4v4H8v4H4V8H0V4h4Z"/>'};
  return (name,cls='')=>`<svg viewBox="0 0 12 12" aria-hidden="true" class="${cls}">${shapes[name]}</svg>`;
})();
// Both graphics use the same contiguous stage/group spans and leaf ordering.
window.coverageHeaderBands=function(features){
  const bands=[];
  for(const field of (features.some(f=>f.stage)?['stage','group']:['group'])){
    const out=[];
    for(const f of features){const id=field==='stage'?f.stage:(f.groupId||f.group),label=field==='stage'?f.stageLabel:f.group,previous=out.at(-1);if(previous?.id===id)previous.n++;else out.push({id,label,n:1,stage:f.stage});}
    bands.push({field,groups:out});
  }
  return bands;
};
window.coverageHeaderHTML=function(features,corner,prefix){
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const bands=coverageHeaderBands(features);
  return '<thead>'+bands.map((b,i)=>`<tr>${i===0?corner.replaceAll('__ROWSPAN__',bands.length+1):''}${b.groups.map(g=>`<th class="${prefix}-${b.field==='stage'?'phase':'feature-group'} group-start" data-header-${b.field}="${esc(g.id)}" colspan="${g.n}" scope="colgroup">${esc(g.label)}</th>`).join('')}</tr>`).join('')+'<tr>'+features.map((f,i)=>`<th class="${prefix==='coverage'?'coverage-feature ':''}${!i||f.group!==features[i-1].group?'group-start ':''}${!i||f.stage!==features[i-1].stage?'stage-start':''}" scope="col"><button type="button" data-${prefix}-feature="${esc(f.id)}" aria-description="${esc(f.definition)}">${esc(f.label)}</button></th>`).join('')+'</tr></thead>';
};
window.coverageCellAssignments=function(meta,row,component,field='row'){
  const found=meta.mappings.filter(m=>m[field]===row).flatMap(m=>m.trainingAssignments||[]).filter(a=>a.component===component);
  return found.filter((a,i)=>found.findIndex(b=>b.protocol===a.protocol&&b.component===a.component&&b.population===a.population)===i);
};
window.coverageProtocolSources=function(task,assignments){
  return {collections:[...new Set(assignments.flatMap(a=>a.collections||[]).map(id=>task._collectionLabels[id]).filter(Boolean))],models:[...new Set(assignments.flatMap(a=>task._protocolSources[a.protocol]?.models||[]))],papers:[...new Set(assignments.flatMap(a=>task._protocolSources[a.protocol]?.papers||[]))]};
};
window.coverageSizeColumns=function(table,available,fixedWidths,minimum){
  const buttons=[...table.querySelectorAll('thead tr:last-child button')],ctx=document.createElement('canvas').getContext('2d');
  const widths=buttons.map(b=>{const s=getComputedStyle(b);ctx.font=s.fontWeight+' '+s.fontSize+' '+s.fontFamily;return Math.max(minimum,...b.textContent.split(/[\s/()+-]+/).map(w=>ctx.measureText(w).width+12));});
  const fixed=fixedWidths.reduce((a,b)=>a+b,0),base=widths.reduce((a,b)=>a+b,0),width=Math.max(fixed+base,available),extra=widths.length?(width-fixed-base)/widths.length:0;
  table.style.width=width+'px';table.style.minWidth=(fixed+base)+'px';
  table.querySelectorAll('col').forEach((col,i)=>col.style.width=(i<fixedWidths.length?fixedWidths[i]:widths[i-fixedWidths.length]+extra)+'px');
};
// Coverage is a presentation of canonical task IDs, not a second catalogue.
window.createCoverageMatrix=function(element,db,taskLookup,populations,onSelect){
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const link=(url,label)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  const taxonLink=(url,label)=>url?`<a class="coverage-taxon-link" href="${esc(url)}" target="_blank" rel="noopener" title="${esc(label+' — taxonomy source')}">${esc(label)}</a>`:esc(label);
  const tree=db.presentation,nodes=Object.fromEntries(tree.nodes.map(n=>[n.id,n]));
  const shape=coverageSymbolSVG;
  let state={},matching=[],rowTasks={},cells={},rows=[],features=[],currentCell=null;
  let lineageRows=[],lineageKey='',lineageFrame=null;
  const parentIncludes=(id,ancestor)=>coveragePopulationIds(id,populations,db.populationGroups).includes(ancestor);
  element.innerHTML=`<div class="coverage-pane"><div class="coverage-tools"><div class="coverage-nav" aria-label="Jump to a biological division"></div><div class="coverage-controls"><label>Columns<select class="coverage-feature-detail"><option value="grouped">Training data</option><option value="individual">Genomic features</option></select></label><label>Taxon detail<select class="coverage-detail"><option value="species">Selected organisms</option><option value="allSpecies">Every named species</option><option value="clade">Clades only</option></select></label><button type="button" class="secondary coverage-expand" aria-pressed="false">Expand matrix</button></div></div><div class="coverage-legends"></div><p class="coverage-key">Rows group organisms; columns describe the genomic features tested. Each symbol is one task. A single task can appear in several cells. Hover or focus on a column heading for its definition or a symbol for task details. Select a cell to list its tasks.</p><div class="coverage-scroll" role="region" aria-label="Scrollable organism by genomic feature matrix"><table class="coverage-matrix" aria-label="Task associations by biological division and genomic feature"></table></div><div class="coverage-selection" role="status" aria-live="polite"></div></div><div class="coverage-notes"></div><div class="coverage-tooltip" role="tooltip" hidden></div>`;
  const $=selector=>element.querySelector(selector),wrap=$('.coverage-scroll'),table=$('.coverage-matrix');
  function resizeColumns(){
    if(!features.length)return;
    const first=matchMedia('(max-width:850px)').matches?250:260;
    coverageSizeColumns(table,wrap.clientWidth,[first],state.featureDetail==='individual'?58:74);
    const headerRows=table.tHead?.rows;
    if(headerRows?.length===3){table.style.setProperty('--stage-header-height',headerRows[0].getBoundingClientRect().height+'px');table.style.setProperty('--leaf-header-offset',(headerRows[0].getBoundingClientRect().height+headerRows[1].getBoundingClientRect().height)+'px');}
    queueLineage();
  }
  if(window.ResizeObserver)new ResizeObserver(resizeColumns).observe(wrap);
  else window.addEventListener('resize',resizeColumns);
  $('.coverage-legends').innerHTML=`<div><strong>Task type</strong> ${db.modes.map((m,i)=>`<span class="coverage-legend mode-${i}"><span class="coverage-swatch"></span>${esc(m)}</span>`).join('')}</div><div><strong>Source</strong> ${db.sources.map(s=>`<span class="coverage-legend">${shape(s.shape,'neutral')}${esc(s.label)}</span>`).join('')} <details class="coverage-symbol-notes"><summary>Symbol notes</summary><p>Outlined symbols use protein inputs rather than DNA. Faded symbols mark evaluations whose sources omit target, cohort or protocol details; the task records identify those omissions.</p></details></div>`;
  $('.coverage-nav').innerHTML=[['eukaryota','Eukaryota'],['animals','Animals'],['plants','Green plants'],['fungi','Fungi'],['bacteria','Bacteria'],['archaea','Archaea'],['viruses','Viruses'],['context','Unplaced']].map(([id,label])=>`<button type="button" data-jump="${id}">${esc(label)}</button>`).join('');
  function expand(on){$('.coverage-pane').classList.toggle('expanded',on);document.body.classList.toggle('matrix-expanded',on);$('.coverage-expand').setAttribute('aria-pressed',String(on));$('.coverage-expand').textContent=on?'Restore view':'Expand matrix';$('.coverage-tooltip').hidden=true;}
  $('.coverage-expand').addEventListener('click',()=>expand(!$('.coverage-pane').classList.contains('expanded')));
  document.addEventListener('keydown',e=>{if(e.key==='Escape')expand(false);});
  $('.coverage-detail').addEventListener('change',()=>onSelect({taxonDetail:$('.coverage-detail').value,cellRow:'',cellFeature:'',page:''}));
  $('.coverage-feature-detail').addEventListener('change',()=>onSelect({featureDetail:$('.coverage-feature-detail').value,cellRow:'',cellFeature:'',open:'',page:''}));
  $('.coverage-nav').addEventListener('click',e=>{const b=e.target.closest('[data-jump]');if(!b)return;const target=table.querySelector(`[data-group="${b.dataset.jump}"]`);if(target)wrap.scrollTop+=target.getBoundingClientRect().top-wrap.getBoundingClientRect().top-table.tHead.getBoundingClientRect().height;});
  function choose(row,feature,task){onSelect({cellRow:row,cellFeature:feature||'*',open:task||'',page:''});}
  table.addEventListener('click',e=>{
    const heading=e.target.closest('[data-coverage-feature]');if(heading){const r=heading.getBoundingClientRect();showFeatureTooltip(heading,r.right,r.bottom);return;}
    const dot=e.target.closest('[data-coverage-task]');if(dot){choose(dot.dataset.row,dot.dataset.feature,dot.dataset.coverageTask);return;}
    const row=e.target.closest('[data-select-row]');if(row){choose(row.dataset.selectRow,null);return;}
    const cell=e.target.closest('[data-cell-row]');if(cell)choose(cell.dataset.cellRow,cell.dataset.cellFeature);
  });
  $('.coverage-selection').addEventListener('click',e=>{if(e.target.closest('[data-clear-cell]'))onSelect({cellRow:'',cellFeature:'',open:'',page:''});if(e.target.closest('[data-inspect-cell]')){expand(false);document.getElementById('results').scrollIntoView({block:'start'});}});
  const tooltip=$('.coverage-tooltip');
  function placeTooltip(target,html,x,y){
    tooltip.innerHTML=html;tooltip.hidden=false;const r=tooltip.getBoundingClientRect();
    tooltip.style.left=Math.max(8,Math.min(x+14,innerWidth-r.width-8))+'px';tooltip.style.top=Math.max(8,Math.min(y+16,innerHeight-r.height-8))+'px';
    target.setAttribute('aria-describedby','coverage-task-tooltip');
  }
  function showFeatureTooltip(heading,x,y){
    const f=features.find(f=>f.id===heading.dataset.coverageFeature);
    placeTooltip(heading,`<strong>${esc(f.label)}</strong><p>${esc(f.definition)}</p>${f.sampling?`<p><strong>Mixture:</strong> ${esc(f.sampling)}</p>`:""}`,x,y);
  }
  function showTooltip(dot,x,y){
    const t=taskLookup[dot.dataset.coverageTask],meta=db.tasks.find(t=>t.id===dot.dataset.coverageTask);
    const concise=values=>esc(values.slice(0,2).join('; ')+(values.length>2?' +'+(values.length-2):''));
    const note=meta.protein?'Outlined: this evaluation uses protein inputs rather than DNA.':'';
    const limits=t.status==='source-limited'?'Faded: the source omits target, cohort or protocol details; see the task record.':'';
    const viewField={clade:'clade',species:'row',allSpecies:'allSpeciesRow'}[state.taxonDetail||'species'];
    const pops=new Set(meta.mappings.filter(m=>m[viewField]===dot.dataset.row).map(m=>m.population));
    const context=dot.dataset.feature==='context-retrieval'?(meta.contextProtocols??[]).filter(c=>!c.population||pops.has(c.population)):[];
    const training=coverageCellAssignments(meta,dot.dataset.row,dot.dataset.feature,viewField);
    const qualified=training.length?training:context;
    const scopedSources=coverageProtocolSources(t,qualified);
    const contextNames=[...new Set(qualified.map(c=>t._protocols.find(p=>p.id===c.protocol)?.name).filter(Boolean))];
    placeTooltip(dot,`<strong>${esc(t.name)}</strong><br>${esc(db.modes[meta.mode])} · ${esc(t._outputLabel)}<dl><dt>Evaluation</dt><dd>${concise(scopedSources.collections.length?scopedSources.collections:t._collectionNames)}</dd><dt>Paper</dt><dd>${concise(scopedSources.papers.length?scopedSources.papers:t._paperNames)||'Source in task details'}</dd><dt>Models</dt><dd>${concise(scopedSources.models.length?scopedSources.models:t._modelNames)|| (t._collectionModelNames.length?concise(t._collectionModelNames)+' (collection participants; assay runs not specified)':'Dataset source; no task-specific model run cited')}</dd>${contextNames.length?`<dt>Protocol</dt><dd>${concise(contextNames)}</dd>`:''}</dl><span>${esc(rows.find(r=>r.id===dot.dataset.row)?.label)} × ${esc(features.find(f=>f.id===dot.dataset.feature)?.label)}</span>${qualified.length?`<p>${esc(qualified[0].rationale)}</p>`:''}${note||limits?`<p>${esc([note,limits].filter(Boolean).join(' '))}</p>`:''}`,x,y);
  }
  tooltip.id='coverage-task-tooltip';
  function describe(target,x,y){if(target.hasAttribute('data-coverage-feature'))showFeatureTooltip(target,x,y);else showTooltip(target,x,y);}
  table.addEventListener('pointermove',e=>{const target=e.target.closest('[data-coverage-task],[data-coverage-feature]');if(!target){tooltip.hidden=true;return;}describe(target,e.clientX,e.clientY);});
  table.addEventListener('focusin',e=>{const target=e.target.closest('[data-coverage-task],[data-coverage-feature]');if(target)requestAnimationFrame(()=>requestAnimationFrame(()=>{if(document.activeElement===target){const r=target.getBoundingClientRect();describe(target,r.right,r.bottom);}}));});
  table.addEventListener('focusout',()=>tooltip.hidden=true);
  table.addEventListener('pointerleave',()=>tooltip.hidden=true);
  wrap.addEventListener('scroll',()=>{tooltip.hidden=true;queueLineage();},{passive:true});
  table.addEventListener('toggle',queueLineage,true);

  function queueLineage(){
    if(lineageFrame===null)lineageFrame=requestAnimationFrame(()=>{lineageFrame=null;updateLineage();});
  }
  function updateLineage(){
    const holder=table.querySelector('.coverage-lineage');
    if(!holder||!lineageRows.length||wrap.hidden||!wrap.clientHeight)return;
    const top=wrap.getBoundingClientRect().top+table.tHead.getBoundingClientRect().height+1;
    // Offsets can change when a taxonomy disclosure opens or markers reflow.
    // Find the first visible row without caching stale pixel positions.
    let lo=0,hi=lineageRows.length;
    while(lo<hi){const mid=(lo+hi)>>1;if(lineageRows[mid].getBoundingClientRect().bottom<=top)lo=mid+1;else hi=mid;}
    const ids=lineageRows[Math.min(lo,lineageRows.length-1)].dataset.lineage.split(',');
    const key=ids.join(',');if(key===lineageKey)return;
    lineageKey=key;
    holder.innerHTML=ids.map(id=>taxonLink(nodes[id].sources[0],nodes[id].label)).join('<span class="coverage-lineage-separator" aria-hidden="true"> › </span>');
    holder.title=ids.map(id=>nodes[id].label).join(' / ');
    holder.setAttribute('aria-label','Current group: '+holder.title);
  }

  function render(next,matched,unfiltered){
    const oldScroll={top:wrap.scrollTop,left:wrap.scrollLeft};state=next;matching=matched;
    const view=state.taxonDetail||'species',field={clade:'clade',species:'row',allSpecies:'allSpeciesRow'}[view];
    const sourceView=tree.views[view]||tree.views.species;
    $('.coverage-detail').value=view;
    const grouped=state.featureDetail!=='individual',featureSpecs=grouped?db.trainingFeatures:db.features.map(f=>({...f,group:db.featureGroups.find(g=>g.ids.includes(f.id))?.label||'Genomic features'}));
    $('.coverage-feature-detail').value=grouped?'grouped':'individual';
    const ids=new Set(matching.map(t=>t.id));rowTasks={};cells={};
    for(const [i,meta] of db.tasks.entries()){
      if(!ids.has(meta.id))continue;
      const maps=meta.mappings.filter(m=>(!state.population||state.population==='synthetic'||(m.population&&parentIncludes(m.population,state.population)))&&(!state.region||m.features.includes(state.region)));
      const assigned=new Set(maps.map(m=>m[field]));
      if(assigned.has('synthetic')&&[...assigned].some(r=>!['synthetic','unknown'].includes(r)))assigned.delete('synthetic');
      for(const rid of assigned){
        (rowTasks[rid]??=[]).push(i);
        const mappedFeatures=new Set(maps.filter(m=>m[field]===rid).flatMap(m=>grouped?m.trainingComponents:m.features));
        for(const f of mappedFeatures)if(grouped||!state.region||state.region===f)(cells[rid+'|'+f]??=[]).push(i);
      }
    }
    rows=sourceView.rows.filter(r=>rowTasks[r.id]?.length);
    features=state.region?featureSpecs.filter(f=>grouped?Object.keys(cells).some(k=>k.endsWith('|'+f.id)):f.id===state.region):featureSpecs;
    const active=new Set(rows.flatMap(r=>r.displayPath));
    const divisions=['vertebrates','mammalia','aves','insecta','nematoda','cnidaria','land','angiosperms','monocots','eudicots','poaceae','arecales','ascomycota','basidiomycota','pseudomonadota','bacillota','cyanobacteriota','chlorobiota','duplodnaviria','riboviria','floreoviria','alveolata','stramenopiles','lycophytes','amoebozoa','apicomplexa','schizosaccharomycetes','rhodophyta','thermodesulfobacteriota'];
    const retained=new Set([...divisions,...rows.filter(r=>r.placementStatus).map(r=>r.displayParent),...tree.nodes.filter(n=>n.jump||n.rank==='Domain').map(n=>n.id)]);
    for(const n of tree.nodes)if(rows.filter(r=>r.displayParent===n.id&&!r.placementStatus).length>1)retained.add(n.id);
    const sectionRoots=new Set(tree.sections.map(s=>s.root).filter(Boolean));
    function lineageFor(id){
      const path=[];
      for(let n=nodes[id];n;n=nodes[n.parent])if(retained.has(n.id)||sectionRoots.has(n.id))path.unshift(n.id);
      return path.slice(0,2).join(',');
    }
    function detailsFor(node){
      const lineage=[];let n=node;while(n){if(!tree.sections.some(s=>s.root===n.id))lineage.unshift(n);n=nodes[n.parent];}
      const omitted=parent=>tree.nodes.filter(n=>n.parent===parent&&active.has(n.id)&&!retained.has(n.id)).flatMap(n=>[n,...omitted(n.id)]);
      const items=[...lineage,...omitted(node.id)];
      return `<details class="coverage-taxonomy"><summary>Taxonomy details</summary><ul>${items.map(n=>`<li><strong>${taxonLink(n.sources[0],n.label)}</strong>${n.scientific?' ('+esc(n.scientific)+')':''}${n.parent?' · within '+esc(nodes[n.parent].label):''}${n.note?': '+esc(n.note):''}${n.sources.slice(1).map((u,i)=>' '+link(u,'Reference '+(i+2))).join('')}</li>`).join('')}${tree.context.filter(x=>items.some(n=>n.id===x.parent)).map(x=>`<li><strong>${taxonLink(x.source,nodes[x.parent].label+' — '+x.label)}:</strong> ${esc(x.why)}</li>`).join('')}</ul></details>`;
    }
    function marks(indices,row,f){return indices.map(i=>{const m=db.tasks[i],t=taskLookup[m.id];return `<button type="button" class="coverage-dot mode-${m.mode}${m.protein?' protein':''}${t.status==='source-limited'?' panel':''}${state.open===t.id?' selected':''}" data-coverage-task="${esc(t.id)}" data-row="${row}" data-feature="${f}" data-output="${esc(m.output)}" aria-label="${esc(t.name+'; '+db.modes[m.mode]+'; '+t._outputLabel+'; '+db.sources[m.source].label+'; '+rows.find(r=>r.id===row).label+'; '+features.find(x=>x.id===f).label)}">${shape(db.sources[m.source].shape)}</button>`;}).join('');}
    function dataRow(r,depth,node,displayParent){
      const label=r.placementStatus?r.displayLabel:node&&(!r.kind||r.kind==='clade')?(view==='clade'?'All mapped tasks':'Species not specified'):r.kind==='clade'?nodes[r.displayParent].label:r.label;
      const context=[r.common,r.lineageHint,nodes[r.displayParent].label].filter((s,i,a)=>s&&s.toLowerCase()!==label.toLowerCase()&&a.findIndex(v=>v?.toLowerCase()===s.toLowerCase())===i).join(' · ');
      const sub=[...(r.kind==='species'?[r.common,r.lineageHint]:[]),...(r.displayParent!==displayParent?[nodes[r.displayParent].label]:[])].filter((s,i,a)=>s&&s!==label&&a.indexOf(s)===i).join(' · ');
      const population=r.kind==='species'&&r.populations.length===1?populations[r.populations[0]]:null;
      const source=population?.ncbi_taxid?'https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+population.ncbi_taxid:label===nodes[r.displayParent].label?nodes[r.displayParent].sources[0]:null;
      const name=source?taxonLink(source,label):`<button type="button" class="coverage-row-select" data-select-row="${r.id}">${esc(label)}</button>`;
      return `<tr data-taxon="${r.id}" data-parent-node="${r.displayParent}" data-display-parent="${displayParent||''}" data-lineage="${lineageFor(r.displayParent)}" style="--depth:${depth}"><th class="coverage-taxon ${r.kind==='species'?'species':''}" scope="row"><div class="coverage-row-label" title="${esc(context)}"><span><span class="coverage-row-name">${name}</span>${sub?` <small>· ${esc(sub)}</small>`:''}</span><button type="button" class="coverage-row-count" data-select-row="${r.id}" title="Show matching tasks" aria-label="${esc('Show '+rowTasks[r.id].length+' matching tasks: '+r.displayLineage+'; '+label)}">${rowTasks[r.id].length}</button></div></th>${features.map(f=>{const ii=cells[r.id+'|'+f.id]||[],shade=ii.length?Math.min(.17,.025+Math.log2(ii.length+1)*.022):0;return `<td class="coverage-cell" data-cell-row="${r.id}" data-cell-feature="${f.id}" style="background:rgba(45,72,58,${shade.toFixed(3)})" aria-label="${esc(label+' × '+f.label+': '+ii.length+' task records')}"><div class="coverage-marks">${marks(ii,r.id,f.id)}</div></td>`;}).join('')}</tr>`;
    }
    function visibleBranches(parent,section){
      return tree.nodes.filter(n=>n.parent===parent&&n.section===section&&active.has(n.id)).flatMap(node=>retained.has(node.id)?[{node}]:[
        ...rows.filter(r=>r.displayParent===node.id&&!r.placementStatus).map(row=>({row})),
        ...visibleBranches(node.id,section),
        ...rows.filter(r=>r.displayParent===node.id&&r.placementStatus).map(row=>({row}))]);
    }
    function branch(parent,depth,section,displayParent=parent){
      let out='';
      const order=parent===null?['eukaryota','bacteria','archaea']:parent==='eukaryota'?['animals','plants','fungi']:[];
      const priority=entry=>{const i=order.indexOf(entry.node?.id);return i<0?order.length:i;};
      for(const entry of visibleBranches(parent,section).sort((a,b)=>priority(a)-priority(b))){
        if(entry.row){out+=dataRow(entry.row,depth,null,displayParent);continue;}
        const node=entry.node;
        const direct=rows.filter(r=>r.displayParent===node.id&&!r.placementStatus);
        const n=new Set(rows.filter(r=>r.displayPath.includes(node.id)).flatMap(r=>rowTasks[r.id]||[])).size;
        const level=node.rank==='Domain'?'domain':nodes[displayParent]?.rank==='Domain'||sectionRoots.has(displayParent)?'major':'clade';
        out+=`<tr class="coverage-division coverage-${level}" data-node="${node.id}" data-display-parent="${displayParent||''}" data-lineage="${lineageFor(node.id)}" ${node.jump?`data-group="${node.jump}"`:''} style="--depth:${depth}"><th scope="row">${level==='clade'?'<span class="coverage-branch" aria-hidden="true">↳ </span>':''}${taxonLink(node.sources[0],node.label)}${node.scientific||node.rank?` <small>${esc([node.scientific?.toLowerCase()!==node.label.toLowerCase()?node.scientific:'',node.rank].filter(Boolean).join(' · '))}</small>`:''}</th><td colspan="${features.length}"><span class="coverage-node-count">${n} tasks</span>${esc(node.note)} ${detailsFor(node)}</td></tr>`;
        for(const r of direct)out+=dataRow(r,depth+1,node,node.id);
        out+=branch(node.id,depth+1,section,node.id);
      }
      for(const r of rows.filter(r=>r.displayParent===parent&&r.placementStatus))out+=dataRow(r,depth,null,displayParent);
      return out;
    }
    table.classList.toggle('training-columns',grouped);
    $('.coverage-key').textContent=grouped?'Rows group organisms. Columns group training data by stage; earlier-stage evaluations remain monitored later without repeated columns. Each symbol is one task with a qualifying protocol. Hover or focus for definitions and protocol details; select a cell to list its tasks.':'Rows group organisms; columns describe genomic features. Each symbol is one task and can appear in several cells. Hover or focus for definitions and details; select a cell to list its tasks.';
    table.setAttribute('aria-label',grouped?'Tasks by biological division, training stage and training data':'Tasks by biological division and genomic feature');
    let html='<colgroup><col style="width:300px">'+features.map(()=>'<col style="width:76px">').join('')+'</colgroup>'+coverageHeaderHTML(features,'<th class="coverage-corner" rowspan="__ROWSPAN__" scope="col">Biological division / species<br><small>Unique tasks per row</small><span class="coverage-lineage" role="group" aria-label="Current taxonomy group"></span></th>','coverage')+'<tbody>';
    for(const section of tree.sections){
      if(!rows.some(r=>nodes[r.displayParent].section===section.id))continue;
      if(section.root)html+=`<tr class="coverage-section" data-lineage="${section.root}" data-group="${nodes[section.root].jump}"><th scope="rowgroup" colspan="${features.length+1}">${taxonLink(nodes[section.root].sources[0],section.label)}</th></tr>`;
      html+=branch(section.root,0,section.id);
    }
    table.innerHTML=html+'</tbody>';resizeColumns();
    lineageRows=Array.from(table.tBodies[0].rows);lineageKey='';
    wrap.hidden=!rows.length;
    for(const b of element.querySelectorAll('[data-jump]'))b.hidden=!table.querySelector(`[data-group="${b.dataset.jump}"]`);
    wrap.scrollTop=oldScroll.top;wrap.scrollLeft=oldScroll.left;
    queueLineage();
    const selected=rows.find(r=>r.id===state.cellRow);
    let indices=null;currentCell=null;
    if(selected){const f=features.find(f=>f.id===state.cellFeature);indices=state.cellFeature==='*'?rowTasks[selected.id]:f?(cells[selected.id+'|'+f.id]||[]):[];currentCell={row:selected.id,feature:state.cellFeature};$('.coverage-selection').innerHTML=`<span><strong>${esc(selected.displayLabel)}${f?' × '+esc(f.label):' — all features'}</strong> · ${indices.length} matching tasks. Sources may not release separate data or results for each species and feature.</span><span><button type="button" class="secondary" data-inspect-cell>Inspect tasks</button> <button type="button" class="secondary" data-clear-cell>Clear cell</button></span>`;}
    else{$('.coverage-selection').innerHTML='<span>An empty cell means this catalogue has no task associated with that organism and feature.</span>'+(state.cellRow?'<button type="button" class="secondary" data-clear-cell>Clear cell</button>':'');if(state.cellRow)indices=[];}
    $('.coverage-notes').innerHTML=unfiltered?`<details><summary>Priority coverage questions (${tree.gaps.length})</summary><p>Selected research, production and ecological priorities; no mapped task does not establish absence from every released panel.</p><ul>${tree.gaps.map(g=>`<li><strong>${esc(g.label)} (${esc(g.species)}).</strong> ${esc(g.why)} <strong>${esc(g.status)}.</strong> ${esc(g.coverage||'')} ${link(g.source,'Importance source')}<details><summary>Coverage evidence and limits</summary><p>${esc(g.scope)} ${esc(g.caveat||'')} ${g.coverageSources.map(s=>link('#view=evaluations&task='+s.task,s.name)).join(' · ')} ${(g.contextSources||[]).map(u=>link(u,'Context evidence')).join(' · ')}</p></details></li>`).join('')}</ul></details>`:'';
    const filtered=indices===null?matching:indices.map(i=>taskLookup[db.tasks[i].id]);
    return {tasks:filtered,rows:rows.length,associations:Object.values(cells).reduce((n,a)=>n+a.length,0),cell:currentCell};
  }
  // Plan uses the actual default projection: same rows, grouped features,
  // task IDs and source/mode assignments. It changes only presentation/selection.
  function defaultSnapshot(allTasks){
    render({taxonDetail:'species',featureDetail:'grouped'},allTasks,true);
    return {
      features:features.map(f=>({...f})),
      rows:[...table.querySelectorAll('tr[data-taxon]')].map(tr=>{
        const id=tr.dataset.taxon,r=rows.find(r=>r.id===id);
        return {...r,parent:r.displayParent,name:tr.querySelector('.coverage-row-name').textContent,
          source:tr.querySelector('.coverage-row-name a')?.href,
          count:rowTasks[id].length,cells:features.map(f=>({feature:f.id,tasks:(cells[id+'|'+f.id]||[]).map(i=>db.tasks[i].id)}))};
      })
    };
  }
  return {render,defaultSnapshot,close:()=>expand(false),getCell:()=>currentCell};
};
