"use strict";
const evidenceTypes=['Curated','Predicted','Other'];
const evidenceDescriptions={
  Curated:'Expert review or direct experimental support for this feature.',
  Predicted:'Inferred from models, indirect measurements or another species.',
  Other:'Excluded from both training and evaluation. Select the corner mark to see why.'
};
function sourceBreakdown(ids,items){
  const counts=new Map();
  for(const tax of ids){
    const seen=new Map();
    for(const e of items(tax)){
      for(const key of ['',e.provider]){
        if(!seen.has(key))seen.set(key,new Set());
        seen.get(key).add(e.cat);
      }
    }
    for(const [key,cats] of seen){
      if(!counts.has(key))counts.set(key,{Curated:0,Predicted:0,Other:0,Usable:0,Both:0});
      const row=counts.get(key);
      for(const cat of cats)row[cat]++;
      if(cats.has('Curated')||cats.has('Predicted'))row.Usable++;
      if(cats.has('Curated')&&cats.has('Predicted'))row.Both++;
    }
  }
  return [...counts].sort(([l,a],[r,b])=>!l?-1:!r?1:b.Usable-a.Usable||b.Other-a.Other||l.localeCompare(r));
}

function sourceTable(rows,esc,focus){
  const heads=['Usable',...evidenceTypes];
  return `<div class="sources-scroll"><table class="source-counts"><thead><tr><th>Provider</th>${heads.map(cat=>'<th>'+cat+'</th>').join('')}</tr></thead>
    <tbody>${rows.map(([name,r])=>`<tr data-provider="${esc(name)}"><th scope="row">${esc(name||'All providers')}</th>${heads.map(cat=>{
      const n=r[cat],active=focus.provider===name&&focus.cat===cat;
      return `<td>${n||active||!name?`<button type="button" data-lens="${cat}" aria-pressed="${active}" aria-label="${esc(name||'All providers')} · ${cat} · ${n} species">${matrixNumber(n)}</button>`:'–'}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function evidenceCard(e,esc){
  const external=(u,name)=>`<a target="_blank" rel="noopener" href="${esc(u)}">${esc(name)}</a>`;
  const why=Object.entries(e.why).sort((l,r)=>r[1]-l[1]);
  const tiles=e.mix?.map(matrixNumber);
  const mix=tiles&&e.mix[0]+e.mix[1]&&e.mix[2]+e.mix[1];
  return `<div class="source-card" data-evidence="${e.cat}">
    <strong>${esc(e.provider)} · ${e.cat==='Other'?'Other (excluded)':e.cat}</strong>
    <div>${external(e.u,e.m)}</div>
    <small>Reference · ${esc(e.assembly||'Build unspecified')}${e.producer&&e.producer!==e.provider?' · '+esc(e.producer):''}
      ${e.version&&!e.m.includes(e.version)?' · '+esc(e.version):''}${e.origin?' · shared origin '+esc(e.origin):''}</small>
    ${e.transfer?e.transfer.map(([tax,name,scope])=>`<small><b>Transferred from ${esc(name||'unnamed donor')}${tax?' ('+tax+')':''}</b> · ${esc(scope)}</small>`).join(''):''}
    <div class="source-values">${esc(sourceCounts(e)||'No interval or window count')}${e.method==='documented'?' · reported only':e.method==='prior count'?' · prior tally':''}</div>
    ${mix?`<small>2-kb windows in this release · ${tiles[0]} Curated only · ${tiles[1]} both · ${tiles[2]} Predicted only</small>`:''}
    ${why.map(([id,n])=>{
      const [text,url]=annotationAtlas.rules[id];
      return `<small>${why.length>1&&n!=null?'<b>'+matrixNumber(n)+'</b> · ':''}${esc(text)}${url?' '+external(url,'Basis ↗'):''}</small>`;
    }).join('')}
    ${e.note?'<small>'+esc(e.note)+'</small>':''}
  </div>`;
}
