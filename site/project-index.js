"use strict";
// A view changes membership presentation only. Evidence stays attached to its
// original organism, feature and protocol even when its row is expanded.
const matrixField=view=>({mixed:"projectRow",clades:"cladeRow",allSpecies:"allSpeciesRow",branches:"branchRow"})[view];
const matrixChildField=field=>field==="branchRow"?"cladeRow":"allSpeciesRow";
const matrixMatch=(m,row,field)=>m[field]===row||m[matrixChildField(field)]===row;
const withinBranch=(index,branch,ancestor)=>!ancestor||branch===ancestor||index.ancestors[branch]?.includes(ancestor);
function speciesExamples(index,ids){
  return ids.slice(0,2).map(t=>index.species[t].label).join(" · ")+(ids.length>2?" +"+(ids.length-2):"");
}
function projectBranchRows(index,expanded,visible){
  // Clade memberships are disjoint. Use the assigned branch so nested
  // branches never count the same species again.
  const byBranch=new Map(),unplaced=[];
  for(const clade of index.clades){
    if(clade.branch==="unplaced"){unplaced.push({...clade});continue;}
    const ids=clade.ids.filter(t=>visible.has(t));
    if(!ids.length)continue;
    if(!byBranch.has(clade.branch))byBranch.set(clade.branch,[]);
    byBranch.get(clade.branch).push({...clade,ids,child:true,common:speciesExamples(index,ids)});
  }
  const rows=[...byBranch].flatMap(([branch,clades])=>{
    const trail=index.branches[branch],id="branch-"+branch;
    const ids=clades.flatMap(c=>c.ids),open=expanded.has(id);
    const group={id,branch,trail,ids,label:trail.at(-1),kind:"branch",canExpand:true,expanded:open,
      common:matrixQuantity(clades.length,"clades")+" · "+matrixQuantity(ids.length,"species")};
    return open?[group,...clades]:[group];
  });
  return rows.concat(unplaced);
}
function projectOrganismRows(index,view,expanded,visible){
  const rows=[], clades=new Map(index.clades.map(c=>[c.clade_id,c]));
  for(const base of view==="mixed"?index.rows:index.clades){
    const ids=base.ids.filter(t=>visible.has(t));
    if(!ids.length && base.branch!=="unplaced")continue;
    const parent=clades.get(base.clade_id);
    const group={...base,ids,expanded:expanded.has(base.id)};
    if(base.breakouts?.length && !base.breakouts.some(t=>visible.has(t))){
      group.label=parent.label;group.trail=parent.trail;group.sub="";
    }
    const leaf=(t,child)=>{
      const s=index.species[t];
      const path=parent.trail;
      const trail=path.at(-1)===s.label?path:[...path,s.label];
      const sub=child?group.sub:parent.label;
      return {...group,kind:"species",ids:[t],id:s.id,label:s.label,common:s.label!==s.name?s.name:"NCBI TaxID "+t,
        child,sub,trail,source:"https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id="+t};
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
    row.displayLabel=row.trail.join(" › ");
    row.displayLineage=row.displayLabel;
    row.indexDivision=grouped?[]:[{id:row.branch==="unplaced"?row.lane:row.branch,label:row.lane}];
    row.indexPath=row.sub?[{id:row.clade_id,label:row.sub}]:[];
    row.displayParent=row.branch;
    const path=index.branches[row.branch]||[];
    row.domain=path[0] || (row.branch==="viruses"?"Viruses":"");
    row.displayPath=[row.branch];
    if(path[0]==="Eukaryotes"){
      row.displayPath.push("eukaryota",({"Green plants":"plants",Animals:"animals",Fungi:"fungi"})[path[1]]||"other-euk");
    }else if(path[0]==="Bacteria")row.displayPath.push("bacteria");
  }
  return rows;
}
const indexRailWidth=18;
const indexWidths=(n,view)=>[indexRailWidth,...(view===branchLayout.id?[1,1,n>740?249:148]:
  n>1060?[108,107,251]:n>740?[98,92,208]:[96,88,181])];
// The rail and organism stay frozen on narrow screens. Only the two branch lanes scroll away.
function indexCorner(view,extra=""){
  const grouped=view===branchLayout.id;
  return '<th class="matrix-rail-head" rowspan="__ROWSPAN__" scope="col" aria-label="Domain"></th>'+
    (grouped?'':'<th class="matrix-division" colspan="2" rowspan="__ROWSPAN__" scope="col">Branch</th>')+
    `<th class="matrix-organism${grouped?' branch-index':''}"${grouped?' colspan="3"':''} rowspan="__ROWSPAN__" scope="col">`+
    matrixView(view).label+(extra?'<small>'+extra+'</small>':'')+'</th>';
}
function matrixIndex(entry,{esc,count=""}){
  const r=entry.row, hint=r.hint&&r.hint!==r.domain?'<small>'+esc(r.hint)+'</small>':'';
  const lane=(cls,n,label)=>n?'<th class="matrix-'+cls+'" scope="rowgroup" rowspan="'+n+'"><div class="matrix-index-sticky">'+label+'</div></th>':'';
  const common=r.common?'<small>'+esc(r.common)+'</small>':'';
  const title=esc(r.label);
  let content=r.source&&r.kind==='species'?'<a title="View in NCBI Taxonomy" target="_blank" rel="noopener" href="'+esc(r.source)+'">'+title+'</a>':title;
  if(r.canExpand)content='<button type="button" class="project-toggle" data-expand-organisms="'+esc(r.id)+'" aria-expanded="'+!!r.expanded+'" aria-label="'+esc(r.label)+' · '+r.ids.length+' species">'+title+'</button>';
  const examples=r.source&&r.kind!=='species'?'<a title="View in NCBI Taxonomy" target="_blank" rel="noopener" href="'+esc(r.source)+'">'+common+'</a>':common;
  // One continuous rail spans the visible rows. Short sections use horizontal
  // labels so filtering down to one species never stretches the row.
  const domain=esc(r.domain), attr=' data-domain="'+domain+'"';
  const vertical=domain && r.lane!==r.domain && entry.domainSpan>=4;
  const rail=entry.domainSpan?'<th class="matrix-domain"'+attr+' scope="rowgroup" rowspan="'+entry.domainSpan+
    '" title="'+(domain||'No shared lineage')+'" aria-label="'+(domain||'No shared lineage')+'">'+
    (vertical?'<span>'+domain+'</span>':'')+'</th>':'';
  const label=domain===esc(r.lane)?'<b class="domain-name"'+attr+'>'+domain+'</b>':
    (domain && entry.domainSpan && !vertical?'<small class="domain-name"'+attr+'>'+domain+'</small>':'')+hint+esc(r.lane);
  const grouped=!r.indexDivision.length;
  const lanes=grouped?'':lane("division",entry.divisionSpan,label)+(r.sub?lane("group",entry.groupSpan,esc(r.sub)):'');
  return rail+lanes+
    '<th class="matrix-organism '+(grouped?'branch-index ':!r.sub?'wide ':'')+(r.child?'child ':'')+(r.kind==='species'?'species':'')+
    '" scope="row" colspan="'+(grouped?3:r.sub?1:2)+'" title="'+esc(r.displayLabel)+'"><div class="matrix-row-label"><span class="project-name">'+content+examples+'</span>'+count+'</div></th>';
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
