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
window.coverageCellAssignments=function(meta,row,component,field='projectRow'){
  const found=meta.mappings.filter(m=>matrixMatch(m,row,field)).flatMap(m=>(m.trainingAssignments||[]).filter(a=>a.component===component).map(a=>({...a,organismRow:m.allSpeciesRow,taxid:m.speciesId,mappedPopulation:m.population,organism:m.name})));
  return found.filter((a,i)=>found.findIndex(b=>b.protocol===a.protocol&&b.component===a.component&&b.population===a.population&&b.organismRow===a.organismRow)===i);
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
  table.style.setProperty('--rail-width',fixedWidths[0]+'px');
  table.style.setProperty('--division-width',(fixedWidths[0]+fixedWidths[1])+'px');
  table.style.setProperty('--group-width',fixedWidths[2]+'px');
};
function assignedRows(maps,field,expanded){
  const assigned=new Set();
  const childField=matrixChildField(field);
  for(const m of maps){
    assigned.add(m[field]);
    if(expanded.has(m[field]))assigned.add(m[childField]);
  }
  return assigned;
}
// The task table and both column layouts apply the same organism, feature and collection filters.
function evaluationMappings(task, populations, groups, state) {
  return task.mappings.filter(m=>m.evaluated &&
    (!state.population || state.population==='synthetic' || coveragePopulationIds(m.population,populations,groups).includes(state.population)) &&
    (!state.region || m.features.includes(state.region)) &&
    (!state.suite || m.collections.includes(state.suite)));
}

// Genomic class assignments are compiled before filtering or rolling up rows.
const genomicColumns = (mapping, sourceFeature) => Object.keys(mapping.genomic).filter(
  feature => !sourceFeature || mapping.genomic[feature].includes(sourceFeature));
window.coverageProjection=function(db,taskList,populations,state={}){
  const view=state.taxonDetail||'mixed',field=matrixField(view);
  const visible=new Set(), expanded=new Set((state.expandedRows||'').split(','));
  const usedMaps=new Map();
  const grouped=state.featureDetail!=='individual',rowTasks={},cells={},ids=new Set(taskList.map(t=>t.id));
  const specs=grouped?db.trainingFeatures:db.genomicFeatures;
  for(const [i,t] of db.tasks.entries()){
    if(!ids.has(t.id))continue;
    const maps=evaluationMappings(t,populations,db.populationGroups,state);
    usedMaps.set(t.id,maps);
    for(const m of maps)if(m.speciesId)visible.add(m.speciesId);
    const assigned=assignedRows(maps,field,expanded);
    for(const row of assigned){
      (rowTasks[row]??=[]).push(i);
      for(const f of new Set(maps.filter(m=>matrixMatch(m,row,field)).flatMap(m=>grouped?m.trainingComponents:genomicColumns(m,state.region))))
        (cells[row+'|'+f]??=[]).push(i);
    }
  }
  const rows=projectRows(db.projectIndex,view,expanded,visible).filter(r=>rowTasks[r.id]?.length);
  const features=state.region?specs.filter(f=>Object.keys(cells).some(k=>k.endsWith('|'+f.id))):specs;
  return {view,field,grouped,rows,features,rowTasks,cells,usedMaps,visible,expanded};
};
// Reuse the filtered mappings to count alternate layouts without rebuilding task cells.
function evaluationLayoutCounts(db,p,state){
  const rowCounts={};
  for(const {id} of matrixViews){
    if(id===p.view){rowCounts[id]=p.rows.length;continue;}
    const ids=new Set();
    for(const maps of p.usedMaps.values())for(const row of assignedRows(maps,matrixField(id),p.expanded))ids.add(row);
    rowCounts[id]=projectRows(db.projectIndex,id,p.expanded,p.visible).filter(r=>ids.has(r.id)).length;
  }
  const columnCounts={grouped:db.trainingFeatures.length,individual:db.genomicFeatures.length};
  if(state.region){
    columnCounts.individual=new Set([...p.usedMaps.values()].flat().flatMap(m=>genomicColumns(m,state.region))).size;
    if(p.grouped)columnCounts.grouped=p.features.length;
    else{
      const components=new Set();
      for(const maps of p.usedMaps.values()){
        const ids=assignedRows(maps,p.field,p.expanded);
        for(const m of maps)if(ids.has(m[p.field]))for(const c of m.trainingComponents)components.add(c);
      }
      columnCounts.grouped=db.trainingFeatures.filter(f=>components.has(f.id)).length;
    }
  }
  return {rowCounts,columnCounts};
}
window.coverageIndexLayout=function(rows){
  const out=rows.map(row=>({row,division:row.indexDivision,path:row.indexPath,domainSpan:0,divisionSpan:0,groupSpan:0}));
  let domainStart=0,divisionStart=0,groupStart=0,previousDivision='',previousGroup='';
  out.forEach((e,i)=>{
    if(i===0||e.row.domain!==rows[i-1].domain)domainStart=i;
    out[domainStart].domainSpan++;
    const division=e.row.domain+'|'+e.division.map(n=>n.id).join('|'),group=division+'|'+e.path.map(n=>n.id).join('|');
    if(i===0||division!==previousDivision)divisionStart=i;
    if(i===0||group!==previousGroup)groupStart=i;
    out[divisionStart].divisionSpan++;out[groupStart].groupSpan++;
    previousDivision=division;previousGroup=group;
  });
  return out;
};
// Coverage is a presentation of canonical task IDs, not a second catalogue.
window.createCoverageMatrix=function(element,db,taskLookup,populations,onSelect){
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const link=(url,label,html=false)=>`<a href="${esc(url)}" target="_blank" rel="noopener">${html?label:esc(label)}</a>`;
  const taxonLink=(url,label)=>url?`<a class="coverage-taxon-link" href="${esc(url)}" target="_blank" rel="noopener" title="${esc(label+' — taxonomy source')}">${esc(label)}</a>`:esc(label);
  const tree=db.presentation;
  const shape=coverageSymbolSVG;
  let state={},matching=[],rowTasks={},cells={},rows=[],features=[],currentCell=null;
  let usedMaps;
  element.innerHTML=`<div class="coverage-pane"><div class="coverage-tools"><div class="coverage-nav" aria-label="Jump to a biological division"></div><div class="coverage-controls"><label>Row layout<select class="counted coverage-detail" aria-describedby="ev-row-note">${matrixViews.map(v=>`<option value="${v.id}">${esc(v.label)}</option>`).join('')}</select></label><label>Column layout<select class="counted coverage-feature-detail" aria-describedby="ev-col-note">${matrixColumns.map(v=>`<option value="${v.id}">${esc(v.label)}</option>`).join('')}</select></label><button type="button" class="secondary coverage-expand" aria-pressed="false">Expand matrix</button></div></div><div class="matrix-notes" aria-live="polite"></div><div class="coverage-legends"></div><p class="coverage-key">Each symbol is one task. Select a cell to list its tasks.</p><div class="project-trail"></div><div class="coverage-scroll" role="region" aria-label="Scrollable organism by genomic feature matrix"><table class="coverage-matrix" aria-label="Task associations by biological division and genomic feature"></table></div><div class="coverage-selection" role="status" aria-live="polite"></div></div><div class="coverage-notes"></div><div class="coverage-tooltip" role="tooltip" hidden></div>`;
  const $=selector=>element.querySelector(selector),wrap=$('.coverage-scroll'),table=$('.coverage-matrix');
  function resizeColumns(){
    if(!features.length)return;
    coverageSizeColumns(table,wrap.clientWidth,indexWidths(wrap.clientWidth,state.taxonDetail),state.featureDetail==='individual'?58:66);
    const headerRows=table.tHead?.rows;
    if(headerRows?.length===3){table.style.setProperty('--stage-header-height',headerRows[0].getBoundingClientRect().height+'px');table.style.setProperty('--leaf-header-offset',(headerRows[0].getBoundingClientRect().height+headerRows[1].getBoundingClientRect().height)+'px');}
    if(table.tHead)table.style.setProperty('--matrix-header-height',table.tHead.getBoundingClientRect().height+'px');

  }
  if(window.ResizeObserver)new ResizeObserver(resizeColumns).observe(wrap);
  else window.addEventListener('resize',resizeColumns);
  $('.coverage-legends').innerHTML=`<div><strong>Task type</strong> ${db.modes.map((m,i)=>`<span class="coverage-legend mode-${i}"><span class="coverage-swatch"></span>${esc(m)}</span>`).join('')}</div><div><strong>Source</strong> ${db.sources.map(s=>`<span class="coverage-legend">${shape(s.shape,'neutral')}${esc(s.label)}</span>`).join('')} <details class="coverage-symbol-notes"><summary>Symbol notes</summary><p>Outlined symbols use protein inputs rather than DNA. Faded symbols mark evaluations whose sources omit target, cohort or protocol details; the task records identify those omissions.</p></details></div>`;
  $('.coverage-nav').innerHTML=[['eukaryota','Eukaryotes'],['animals','Animals'],['plants','Green plants'],['fungi','Fungi'],['other-euk','Other eukaryotes'],['bacteria','Bacteria'],['archaea','Archaea'],['viruses','Viruses'],['unplaced','Other records']].map(([id,label])=>`<button type="button" data-jump="${id}">${esc(label)}</button>`).join('');
  function expand(on){$('.coverage-pane').classList.toggle('expanded',on);document.body.classList.toggle('matrix-expanded',on);$('.coverage-expand').setAttribute('aria-pressed',String(on));$('.coverage-expand').textContent=on?'Restore view':'Expand matrix';$('.coverage-tooltip').hidden=true;}
  $('.coverage-expand').addEventListener('click',()=>expand(!$('.coverage-pane').classList.contains('expanded')));
  document.addEventListener('keydown',e=>{if(e.key==='Escape')expand(false);});
  $('.coverage-detail').addEventListener('change',()=>onSelect({taxonDetail:$('.coverage-detail').value,cellRow:'',cellFeature:'',page:''}));
  $('.coverage-feature-detail').addEventListener('change',()=>onSelect({featureDetail:$('.coverage-feature-detail').value,cellRow:'',cellFeature:'',open:'',page:''}));
  $('.coverage-nav').addEventListener('click',e=>{const b=e.target.closest('[data-jump]');if(!b)return;const target=table.querySelector(`[data-groups~="${b.dataset.jump}"]`);if(target)wrap.scrollTop+=target.getBoundingClientRect().top-wrap.getBoundingClientRect().top-table.tHead.getBoundingClientRect().height;});
  function choose(row,feature,task){onSelect({cellRow:row,cellFeature:feature||'*',open:task||'',page:''});}
  table.addEventListener('click',e=>{
    const heading=e.target.closest('[data-coverage-feature]');if(heading){const r=heading.getBoundingClientRect();showFeatureTooltip(heading,r.right,r.bottom);return;}
    const dot=e.target.closest('[data-coverage-task]');if(dot){choose(dot.dataset.row,dot.dataset.feature,dot.dataset.coverageTask);return;}
    const expandOrganisms=e.target.closest('[data-expand-organisms]');
    if(expandOrganisms){
      const expanded=new Set((state.expandedRows||'').split(',').filter(Boolean)),id=expandOrganisms.dataset.expandOrganisms;
      toggleRow(expanded,id);
      onSelect({expandedRows:[...expanded].join(','),cellRow:'',cellFeature:'',page:''});
      table.querySelector('[data-expand-organisms="'+id+'"]')?.focus({preventScroll:true});
      return;
    }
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
    const viewField=matrixField(state.taxonDetail||'mixed');
    const scope=contributing(meta,dot.dataset.row,dot.dataset.feature);
    const pops=new Set(scope.map(m=>m.population));
    const genomic=state.featureDetail==='individual';
    const sourceFeatures=genomic?[...new Set(scope.flatMap(m=>m.genomic[dot.dataset.feature]))]:[];
    const context=sourceFeatures.includes('context-retrieval')?(meta.contextProtocols??[]).filter(c=>!c.population||pops.has(c.population)):[];
    const organisms=[...new Set(scope.map(m=>m.name))];
    const training=coverageCellAssignments({mappings:scope},dot.dataset.row,dot.dataset.feature,viewField);
    const qualified=genomic?scope.flatMap(m=>m.trainingAssignments):training;
    const scopedSources=coverageProtocolSources(t,qualified);
    const describedProtocols=context.length?context:qualified;
    const featureNotes=sourceFeatures.map(id=>db.features.find(f=>f.id===id)?.label).filter(Boolean);
    const contextNames=[...new Set(describedProtocols.map(c=>t._protocols.find(p=>p.id===c.protocol)?.name).filter(Boolean))];
    placeTooltip(dot,`<strong>${esc(t.name)}</strong><br>${esc(db.modes[meta.mode])} · ${esc(t._outputLabel)}<dl><dt>Evaluation</dt><dd>${concise(scopedSources.collections.length?scopedSources.collections:['Project not specified'])}</dd><dt>Paper</dt><dd>${concise(scopedSources.papers.length?scopedSources.papers:t._paperNames)||'Source in task details'}</dd><dt>Models</dt><dd>${concise(scopedSources.models.length?scopedSources.models:t._modelNames)|| (t._collectionModelNames.length?concise(t._collectionModelNames)+' (collection participants; assay runs not specified)':'Dataset source; no task-specific model run cited')}</dd><dt>Organisms</dt><dd>${concise(organisms)}</dd>${contextNames.length?`<dt>Protocol</dt><dd>${concise(contextNames)}</dd>`:''}</dl><span>${esc(rows.find(r=>r.id===dot.dataset.row)?.label)} × ${esc(features.find(f=>f.id===dot.dataset.feature)?.label)}</span>${featureNotes.length?`<p><strong>Source features</strong> · ${esc(featureNotes.join(' · '))}</p>`:''}${describedProtocols.length?`<p>${esc(describedProtocols[0].rationale)}</p>`:''}${note||limits?`<p>${esc([note,limits].filter(Boolean).join(' '))}</p>`:''}`,x,y);
  }
  tooltip.id='coverage-task-tooltip';
  function describe(target,x,y){if(target.hasAttribute('data-coverage-feature'))showFeatureTooltip(target,x,y);else showTooltip(target,x,y);}
  table.addEventListener('pointermove',e=>{const target=e.target.closest('[data-coverage-task],[data-coverage-feature]');if(!target){tooltip.hidden=true;return;}describe(target,e.clientX,e.clientY);});
  table.addEventListener('focusin',e=>{const target=e.target.closest('[data-coverage-task],[data-coverage-feature]');if(target)requestAnimationFrame(()=>requestAnimationFrame(()=>{if(document.activeElement===target){const r=target.getBoundingClientRect();describe(target,r.right,r.bottom);}}));});
  table.addEventListener('focusout',()=>tooltip.hidden=true);
  table.addEventListener('pointerleave',()=>tooltip.hidden=true);
  wrap.addEventListener('scroll',()=>{tooltip.hidden=true;},{passive:true});
  function contributing(meta,row,feature){
    return usedMaps.get(meta.id).filter(m=>matrixMatch(m,row,matrixField(state.taxonDetail||'mixed')) &&
      (feature==='*'||(state.featureDetail==='individual'?genomicColumns(m,state.region):m.trainingComponents).includes(feature)));
  }
  function render(next,matched,unfiltered){
    const oldScroll={top:wrap.scrollTop,left:wrap.scrollLeft};state=next;matching=matched;
    const projection=coverageProjection(db,matched,populations,state);
    const {view,field,grouped}=projection;({rowTasks,cells,rows,features,usedMaps}=projection);
    $('.coverage-detail').value=view;
    $('.coverage-feature-detail').value=grouped?'grouped':'individual';
    const counts=evaluationLayoutCounts(db,projection,state);
    countOptions($('.coverage-detail'),matrixViews,counts.rowCounts,'rows');
    const cols=countOptions($('.coverage-feature-detail'),matrixColumns,counts.columnCounts,'columns');
    matrixNotes($('.matrix-notes'),[['Rows',rowNote(view,rows),'ev-row-note'],['Columns',cols,'ev-col-note']]);
    const entries=coverageIndexLayout(rows);
    function marks(indices,row,f){return indices.map(i=>{const m=db.tasks[i],t=taskLookup[m.id];return `<button type="button" class="coverage-dot mode-${m.mode}${m.protein?' protein':''}${t.status==='source-limited'?' panel':''}${state.open===t.id?' selected':''}" data-coverage-task="${esc(t.id)}" data-row="${esc(row)}" data-feature="${esc(f)}" data-output="${esc(m.output)}" aria-label="${esc(t.name+'; '+db.modes[m.mode]+'; '+t._outputLabel+'; '+db.sources[m.source].label+'; '+rows.find(r=>r.id===row).label+'; '+features.find(x=>x.id===f).label)}">${shape(db.sources[m.source].shape)}</button>`;}).join('');}
    table.classList.toggle('training-columns',grouped);
    table.setAttribute('aria-label',grouped?'Tasks by biological division, training stage and training data':'Tasks by biological division and genomic feature');
    const corner=indexCorner(view,'Unique tasks per row');
    table.innerHTML='<colgroup><col><col><col><col>'+features.map(()=>'<col>').join('')+'</colgroup>'+coverageHeaderHTML(features,corner,'coverage')+'<tbody>'+entries.map((entry,index)=>{
      const r=entry.row,groups=r.displayPath.join(' ');
      const count=`<button type="button" class="coverage-row-count" data-select-row="${esc(r.id)}" title="Show matching tasks" aria-label="${esc('Show '+rowTasks[r.id].length+' matching tasks: '+r.displayLineage+'; '+r.label)}">${rowTasks[r.id].length}</button>`;
      return `<tr data-taxon="${esc(r.id)}" data-organism-group="${esc(r.clade_id||r.id)}" data-groups="${esc(groups)}" data-parent-node="${esc(r.displayParent)}" data-lineage="${esc(r.indexDivision.map(n=>n.id).join(','))}" class="${entry.divisionSpan?'matrix-division-start':''}">${matrixIndex(entry,{esc,count})}${features.map((f,j)=>{const ii=cells[r.id+'|'+f.id]||[],shade=ii.length?Math.min(.17,.025+Math.log2(ii.length+1)*.022):0;return `<td class="coverage-cell ${!j||f.group!==features[j-1].group?'group-start':''} ${!j||f.stage!==features[j-1].stage?'stage-start':''}" data-cell-row="${esc(r.id)}" data-cell-feature="${esc(f.id)}" style="background:rgba(45,72,58,${shade.toFixed(3)})" aria-label="${esc(r.label+' × '+f.label+': '+ii.length+' task records')}"><div class="coverage-marks">${marks(ii,r.id,f.id)}</div></td>`;}).join('')}</tr>`;
    }).join('')+'</tbody>';
    resizeColumns();bindMatrixPaths(table,$('.project-trail'),view===branchLayout.id?'Point to a row for its lineage.':undefined);
    wrap.hidden=!rows.length;
    for(const b of element.querySelectorAll('[data-jump]'))b.hidden=!table.querySelector(`[data-groups~="${b.dataset.jump}"]`);
    wrap.scrollTop=oldScroll.top;wrap.scrollLeft=oldScroll.left;
    const selected=rows.find(r=>r.id===state.cellRow);
    let indices=null;currentCell=null;
    if(selected){const f=features.find(f=>f.id===state.cellFeature);indices=state.cellFeature==='*'?rowTasks[selected.id]:f?(cells[selected.id+'|'+f.id]||[]):[];currentCell={organism:selected,row:selected.id,feature:state.cellFeature};$('.coverage-selection').innerHTML=`<span><strong>${esc(selected.displayLabel)}${f?' × '+esc(f.label):' — all features'}</strong> · ${indices.length} matching tasks. Sources may not release separate data or results for each species and feature.</span><span><button type="button" class="secondary" data-inspect-cell>Inspect tasks</button> <button type="button" class="secondary" data-clear-cell>Clear cell</button></span>`;}
    else{$('.coverage-selection').innerHTML='<span>An empty cell means this catalogue has no task associated with that organism and feature.</span>'+(state.cellRow?'<button type="button" class="secondary" data-clear-cell>Clear cell</button>':'');if(state.cellRow)indices=[];}
    if(selected && indices?.length){
      const names=new Set(indices.flatMap(i=>contributing(db.tasks[i],selected.id,state.cellFeature).map(m=>m.name)));
      $('.coverage-selection').insertAdjacentHTML('beforeend','<details><summary>Contributing organisms ('+names.size+')</summary>'+[...names].map(esc).join(' · ')+'</details>');
    }
    $('.coverage-notes').innerHTML=unfiltered?`<details><summary>Priority coverage questions (${tree.gaps.length})</summary><p>Selected research, production and ecological priorities; no mapped task does not establish absence from every released panel.</p><ul>${tree.gaps.map(g=>`<li><strong>${esc(g.label)} (${esc(g.species)}).</strong> ${esc(g.why)} <strong>${esc(g.status)}.</strong> ${esc(g.coverage||'')} ${link(g.source,'Importance source')}<details><summary>Coverage evidence and limits</summary><p>${esc(g.scope)} ${esc(g.caveat||'')} ${g.coverageSources.map(s=>link('#view=evaluations&task='+s.task,s.name)).join(' · ')} ${(g.contextSources||[]).map(u=>link(u,'Context evidence')).join(' · ')}</p></details></li>`).join('')}</ul></details>`:'';
    const filtered=indices===null?matching:indices.map(i=>taskLookup[db.tasks[i].id]);
    return {tasks:filtered,rows:rows.length,associations:Object.values(cells).reduce((n,a)=>n+a.length,0),cell:currentCell};
  }
  // Snapshot the Evaluations projection independently of the selected holdouts.
  function snapshot(allTasks,options={}){
    const p=coverageProjection(db,allTasks,populations,options);
    return {view:p.view,field:p.field,features:p.features.map(f=>({...f})),rows:p.rows.map(r=>{
      return {...r,parent:r.displayParent,name:r.label,
        count:p.rowTasks[r.id].length,cells:p.features.map(f=>({feature:f.id,tasks:(p.cells[r.id+'|'+f.id]||[]).map(i=>db.tasks[i].id)}))};
    })};
  }
  return {render,snapshot,defaultSnapshot:allTasks=>snapshot(allTasks),close:()=>expand(false),getCell:()=>currentCell};
};
