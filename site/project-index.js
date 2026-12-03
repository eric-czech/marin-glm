"use strict";
// A view changes membership presentation only. Evidence stays attached to its
// original organism, feature and protocol even when its row is expanded.
const matrixViews=[{id:"clade",label:"Species & groups"},{id:"units",label:"Taxonomy groups"},{id:"allSpecies",label:"Identified organisms"}];
const matrixField=view=>({clade:"projectRow",units:"unitRow",allSpecies:"allSpeciesRow"})[view];
const matrixMatch=(m,row,field)=>m[field]===row||m.allSpeciesRow===row;
function projectRows(index,view,expanded,visible){
  const rows=[], units=new Map(index.units.map(u=>[u.id,u]));
  for(const base of view==="units"?index.units:index.rows){
    const ids=base.ids.filter(t=>visible.has(t));
    if(!ids.length && base.branch!=="unplaced")continue;
    const group={...base,ids,clade:base.id,expanded:expanded.has(base.id)};
    const leaf=(t,child)=>{
      const s=index.species[t],parent=units.get("unit-"+s.unit);
      const path=base.id.startsWith("pool-")&&parent?parent.trail:base.trail;
      const trail=path.at(-1)===s.label?path:[...path,s.label];
      const sub=child||base.kind==="species"?base.sub:(base.sub||base.label);
      return {...group,kind:"species",ids:[t],id:s.id,label:s.label,common:s.label!==s.name?s.name:"NCBI "+t,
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
    group.common=ids.slice(0,2).map(t=>index.species[t].label).join(" · ")+(ids.length>2?" +"+(ids.length-2):"");
    group.canExpand=ids.length>1;
    if(ids.length===1)group.source=leaf(ids[0],false).source;
    rows.push(group);
    if(group.expanded&&group.canExpand)ids.forEach(t=>rows.push(leaf(t,true)));
  }
  for(const row of rows){
    row.displayLabel=row.trail.join(" › ");
    row.displayLineage=row.displayLabel;
    row.indexDivision=[{id:row.hint+"|"+row.lane,label:row.lane}];
    row.indexPath=row.sub?[{id:row.sub,label:row.sub}]:[];
    row.displayParent=row.branch;
    const path=index.branches[row.branch]||[];
    row.displayPath=[row.branch];
    if(path[0]==="Eukaryotes"){
      row.displayPath.push("eukaryota",({"Green plants":"plants",Animals:"animals",Fungi:"fungi"})[path[1]]||"other-euk");
    }else if(path[0]==="Bacteria")row.displayPath.push("bacteria");
  }
  return rows;
}
const indexWidths=n=>n>1060?[118,107,251]:n>740?[104,92,208]:[96,88,181];
const indexCorner=(extra="")=>'<th class="matrix-division" rowspan="__ROWSPAN__" scope="col">Branch</th><th class="matrix-organism wide" colspan="2" rowspan="__ROWSPAN__" scope="col">Species or group'+(extra?'<small>'+extra+'</small>':'')+'</th>';
function matrixIndex(entry,{esc,count=""}){
  const r=entry.row, hint=r.hint?'<small>'+esc(r.hint)+'</small>':'';
  const lane=(cls,n,label)=>n?'<th class="matrix-'+cls+'" scope="rowgroup" rowspan="'+n+'"><div class="matrix-index-sticky">'+label+'</div></th>':'';
  const common=r.common?'<small>'+esc(r.common)+'</small>':'';
  const title=esc(r.label);
  let content=r.source&&r.kind==='species'?'<a target="_blank" rel="noopener" href="'+esc(r.source)+'">'+title+'</a>':title;
  if(r.canExpand)content='<button type="button" class="project-toggle" data-expand-organisms="'+esc(r.id)+'" aria-expanded="'+!!r.expanded+'" aria-label="'+esc(r.label)+' · '+r.ids.length+' species">'+title+'</button>';
  const examples=r.source&&r.kind!=='species'?'<a target="_blank" rel="noopener" href="'+esc(r.source)+'">'+common+'</a>':common;
  return lane("division",entry.divisionSpan,hint+esc(r.lane))+(r.sub?lane("group",entry.groupSpan,esc(r.sub)):'')+
    '<th class="matrix-organism '+(!r.sub?'wide ':'')+(r.child?'child ':'')+(r.kind==='species'?'species':'')+
    '" scope="row" colspan="'+(r.sub?1:2)+'" title="'+esc(r.displayLabel)+'"><div class="matrix-row-label"><span class="project-name">'+content+examples+'</span>'+count+'</div></th>';
}
function toggleRow(expanded,id){
  if(expanded.has(id))expanded.delete(id);
  else expanded.add(id);
}
function bindMatrixPaths(table,holder){
  const hint="Point to a row for its lineage. Expand a group for individual species.";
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
