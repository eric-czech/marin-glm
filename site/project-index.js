"use strict";
// A view changes membership presentation only. Evidence stays attached to its
// original organism, feature and protocol even when its row is expanded.
const matrixField=view=>({mixed:"projectRow",taxa:"taxonRow",allSpecies:"allSpeciesRow",branches:"branchRow"})[view];
const matrixChildField=field=>field==="branchRow"?"taxonRow":"allSpeciesRow";
const matrixMatch=(m,row,field)=>m[field]===row||m[matrixChildField(field)]===row;
function taxonomyScope(value,definition){
  const raw=value?.startsWith('branch:')?value.slice(7):value;
  return definition.redirects.scopes[raw]||value||'';
}
// Prefixes distinguish, for example, the Bacteria domain and division.
function withinScope(index,branch,scope){
  if(!scope)return true;
  const path=index.paths[branch];
  if(!path)return false;
  return scope===`domain:${path.domain}`||scope===`division:${path.division}`||scope===`branch:${branch}`;
}
function taxonomyOptions(index,definition,esc,visibleBranches=Object.keys(index.paths)){
  const visibleDivisions=new Set(visibleBranches.map(b=>index.paths[b].division));
  const option=(level,id,label)=>`<option value="${level}:${esc(id)}">${esc(label)}</option>`;
  const domains=Object.entries(definition.domains).filter(([domain])=>
    [...visibleDivisions].filter(d=>definition.divisions[d].domain===domain).length>1);
  const divisions=[...visibleDivisions].map(division=>{
    const {label}=definition.divisions[division];
    const branches=visibleBranches.filter(b=>index.paths[b].division===division);
    const options=branches.map(b=>option("branch",b,definition.branches[b].label)).join('');
    return `<optgroup label="${esc(label)}">${option("division",division,"All "+label.toLowerCase())}${options}</optgroup>`;
  });
  return domains.map(([id,{label}])=>option("domain",id,"All "+label.toLowerCase())).join('')+divisions.join('');
}
function syncTaxonomyScope(value){
  const params=new URLSearchParams(location.hash.slice(1));
  if(value)params.set('branch',value);
  else params.delete('branch');
  history.replaceState(null,'','#'+params);
}
function restoreTaxonomyScope(select,value,definition){
  const resolved=taxonomyScope(value,definition);
  const scope=!resolved||resolved.includes(':')?resolved:'branch:'+resolved;
  select.value=scope;
  if(select.selectedIndex<0&&scope.startsWith('domain:')){
    const divisions=Object.entries(definition.divisions).filter(([,d])=>d.domain===scope.slice(7));
    if(divisions.length===1)select.value='division:'+divisions[0][0];
  }
  if(select.selectedIndex<0)select.value='';
}
const readablePath=labels=>labels.filter((label,i)=>i===0||label!==labels[i-1]).join(" › ");
function speciesExamples(index,ids){
  return ids.slice(0,2).map(t=>index.species[t].label).join(" · ")+(ids.length>2?" +"+(ids.length-2):"");
}
function projectBranchRows(index,expanded,visible){
  const byBranch=new Map(),unplaced=[];
  for(const taxon of index.taxa){
    if(taxon.branch==="unplaced"){unplaced.push({...taxon});continue;}
    const ids=taxon.ids.filter(t=>visible.has(t));
    if(!ids.length)continue;
    if(!byBranch.has(taxon.branch))byBranch.set(taxon.branch,[]);
    byBranch.get(taxon.branch).push({...taxon,ids,child:true,common:speciesExamples(index,ids)});
  }
  const rows=[...byBranch].flatMap(([branch,taxa])=>{
    const trail=index.paths[branch].labels,id="branch-"+branch;
    const ids=taxa.flatMap(c=>c.ids),open=expanded.has(id);
    const group={id,branch,trail,ids,label:trail.at(-1),kind:"branch",canExpand:true,expanded:open,
      common:matrixQuantity(taxa.length,"taxa")+" · "+matrixQuantity(ids.length,"species")};
    return open?[group,...taxa]:[group];
  });
  return rows.concat(unplaced);
}
function projectOrganismRows(index,view,expanded,visible){
  const rows=[], taxa=new Map(index.taxa.map(c=>[c.taxon_id,c]));
  for(const base of view==="mixed"?index.rows:index.taxa){
    const ids=base.ids.filter(t=>visible.has(t));
    if(!ids.length && base.branch!=="unplaced")continue;
    const parent=taxa.get(base.taxon_id);
    const group={...base,ids,expanded:expanded.has(base.id)};
    if(base.breakouts?.length && !base.breakouts.some(t=>visible.has(t))){
      group.label=parent.label;group.trail=parent.trail;
    }
    const leaf=(t,child)=>{
      const s=index.species[t];
      return {...group,kind:"species",ids:[t],id:s.id,label:s.label,common:s.label!==s.name?s.name:"NCBI TaxID "+t,
        child,trail:[...parent.trail,s.label],source:"https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id="+t};
    };
    if(view==="allSpecies" && ids.length){
      ids.forEach(t=>rows.push(leaf(t,false)));
      continue;
    }
    if(group.kind==="species"){
      rows.push({...leaf(ids[0],false),id:base.id});
      continue;
    }
    group.common=speciesExamples(index,ids);
    group.canExpand=ids.length>1;
    if(ids.length===1)group.source=leaf(ids[0],false).source;
    rows.push(group);
    if(group.expanded&&group.canExpand)ids.forEach(t=>rows.push(leaf(t,true)));
  }
  return rows;
}
function projectRows(index,view,expanded,visible){
  const grouped=view===branchLayout.id;
  const rows=grouped?projectBranchRows(index,expanded,visible):projectOrganismRows(index,view,expanded,visible);
  for(const row of rows){
    const path=index.paths[row.branch];
    const [domain,division,branch]=path?.labels||["",row.lane,""];
    row.displayLabel=readablePath(row.trail);
    row.displayLineage=row.displayLabel;
    row.indexDivision=[{id:path?.division||row.lane,label:division}];
    row.indexPath=!grouped&&path?[{id:row.branch,label:branch}]:[];
    row.displayParent=row.branch;
    row.domain=domain;
    row.displayPath=path?[path.domain,path.division,row.branch]:["unplaced"];
    row.domainNode=path?'domain:'+path.domain:null;
    row.taxonomyNode=row.kind==='branch'?'branch:'+row.branch:
      row.kind==='species'?'species:'+row.ids[0]:row.taxon_id?'taxon:'+row.taxon_id:null;
  }
  return rows;
}
const indexRailWidth=18,indexTagWidth=14;
const indexWidths=(n,view,tagRail)=>[indexRailWidth,...(tagRail?[indexTagWidth]:[]),...(view===branchLayout.id?[n>740?104:78,1,n>740?195:148]:
  n>1060?[88,117,251]:n>740?[81,103,208]:[79,98,181])];
const indexRailColumns=tagRail=>'<col class="matrix-domain-col">'+(tagRail?'<col class="matrix-tag-col">':'');
const indexRailHead=tagRail=>'<th class="matrix-rail-head" rowspan="__ROWSPAN__" scope="col" aria-label="Domain"></th>'+
  (tagRail?'<th class="matrix-tag-head" rowspan="__ROWSPAN__" scope="col" aria-label="Animal lineage"></th>':'');
const setIndexRail=(table,tagRail)=>table.style.setProperty('--rail-width',(indexRailWidth+(tagRail?indexTagWidth:0))+'px');
// The rail and organism stay frozen on narrow screens. Division and Branch scroll away.
function indexCorner(view,extra="",tagRail=false){
  const grouped=view===branchLayout.id;
  return indexRailHead(tagRail)+
    '<th class="matrix-division" rowspan="__ROWSPAN__" scope="col">Division</th>'+
    (grouped?'':'<th class="matrix-group" rowspan="__ROWSPAN__" scope="col">Branch</th>')+
    `<th class="matrix-organism${grouped?' wide':''}"${grouped?' colspan="2"':''} rowspan="__ROWSPAN__" scope="col">`+
    matrixView(view).label+(extra?'<small>'+extra+'</small>':'')+'</th>';
}
window.coverageIndexLayout=function(rows,metadata){
  const out=rows.map(row=>{
    const id=metadata.nodes['branch:'+row.branch]?.tags.find(id=>id==='vertebrates'||id==='invertebrates');
    return {row,division:row.indexDivision,path:row.indexPath,domainSpan:0,divisionSpan:0,groupSpan:0,
      lineage:id?{id,label:metadata.tags[id].label}:null,lineageSpan:0,metadata};
  });
  let domainStart=0,divisionStart=0,groupStart=0,lineageStart=0,previousDivision='',previousGroup='';
  out.forEach((e,i)=>{
    if(i===0||e.row.domain!==rows[i-1].domain)domainStart=i;
    out[domainStart].domainSpan++;
    const division=e.row.domain+'|'+e.division.map(n=>n.id).join('|'),group=division+'|'+e.path.map(n=>n.id).join('|');
    if(i===0||division!==previousDivision)divisionStart=i;
    if(i===0||group!==previousGroup)groupStart=i;
    if(i===0||division!==previousDivision||e.lineage?.id!==out[i-1].lineage?.id)lineageStart=i;
    out[divisionStart].divisionSpan++;out[groupStart].groupSpan++;
    out[lineageStart].lineageSpan++;
    previousDivision=division;previousGroup=group;
  });
  return {entries:out,tagRail:out.some(e=>e.lineage)};
};
function matrixIndex(entry,{esc,count="",tagRail=false}){
  const r=entry.row, division=esc(r.indexDivision[0].label), branch=r.indexPath[0];
  const cue=ref=>taxonomyScopeCue(entry.metadata,ref,esc);
  const lane=(cls,n,label)=>n?'<th class="matrix-'+cls+'" scope="rowgroup" rowspan="'+n+'"><div class="matrix-index-sticky">'+label+'</div></th>':'';
  const common=r.common?'<small>'+esc(r.common)+'</small>':'';
  const title=esc(r.label);
  let content=r.source&&r.kind==='species'?'<a title="View in NCBI Taxonomy" target="_blank" rel="noopener" href="'+esc(r.source)+'">'+title+'</a>':title;
  if(r.canExpand)content='<button type="button" class="project-toggle" data-expand-organisms="'+esc(r.id)+'" aria-expanded="'+!!r.expanded+'" aria-label="'+esc(r.label)+' · '+r.ids.length+' species">'+title+'</button>';
  const examples=r.source&&r.kind!=='species'?'<a title="View in NCBI Taxonomy" target="_blank" rel="noopener" href="'+esc(r.source)+'">'+common+'</a>':common;
  // One continuous rail spans the visible rows. Short sections use horizontal
  // labels so filtering down to one species never stretches the row.
  const domain=esc(r.domain), attr=' data-domain="'+domain+'"';
  const vertical=domain && division!==domain && entry.domainSpan>=4;
  const rail=entry.domainSpan?'<th class="matrix-domain"'+attr+' scope="rowgroup" rowspan="'+entry.domainSpan+
    '" title="'+(domain||'No shared lineage')+'" aria-label="'+(domain||'No shared lineage')+'">'+
    (vertical?'<span>'+domain+cue(r.domainNode)+'</span>':'')+'</th>':'';
  const tag=entry.lineage;
  const lineage=tagRail&&entry.lineageSpan?
    '<th class="matrix-tag" rowspan="'+entry.lineageSpan+'"'+(tag?' scope="rowgroup" data-lineage-tag="'+esc(tag.id)+
      '" aria-label="'+esc(tag.label)+'" title="'+esc(tag.label)+'"':' aria-hidden="true"')+'>'+
      (tag&&entry.lineageSpan>=4?'<span>'+esc(tag.label)+'</span>':'')+'</th>':'';
  const divisionCue=cue('division:'+r.indexDivision[0].id);
  const label=domain===division?'<b class="domain-name"'+attr+'>'+domain+cue(r.domainNode)+divisionCue+'</b>':
    (domain && entry.domainSpan && !vertical?'<small class="domain-name"'+attr+'>'+domain+cue(r.domainNode)+'</small>':'')+division+divisionCue;
  const lanes=lane("division",entry.divisionSpan,label)+(branch?lane("group",entry.groupSpan,esc(branch.label)+cue('branch:'+branch.id)):'');
  return rail+lineage+lanes+
    '<th class="matrix-organism '+(!branch?'wide ':'')+(r.child?'child ':'')+(r.kind==='species'?'species':'')+
    '" scope="row" colspan="'+(branch?1:2)+'" title="'+esc(r.displayLabel)+'"><div class="matrix-row-label"><span class="project-name">'+content+cue(r.taxonomyNode)+examples+'</span>'+count+'</div></th>';
}
function toggleRow(expanded,id){
  if(expanded.has(id))expanded.delete(id);
  else expanded.add(id);
}
function bindMatrixPaths(table,holder,hint="Point to a row for its lineage. Expand a group for individual species."){
  const update=target=>{
    const row=target?.closest?.("tr");
    const text=row?.querySelector("th.matrix-organism")?.title||hint;
    holder.textContent=text;holder.title=text;
  };
  table.onpointerover=e=>update(e.target);
  table.onpointerleave=()=>update(document.activeElement);
  table.onfocusin=e=>update(e.target);
  table.onfocusout=e=>update(e.relatedTarget);
  update();
}
