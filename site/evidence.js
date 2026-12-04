"use strict";
const evidenceTypes=['T1','T2','T3','T4','Open'];
const tierName=k=>({T12:'T1 + T2',T123:'T1–3',Open:'Unresolved',Outside:'T4 or unresolved'})[k]||k;
function inTier(e,k){
  if(k==='Outside')return e.cat==='Open'||e.cat==='T4';
  if(k==='T12')return e.cat==='T1'||e.cat==='T2';
  if(k==='T123')return inTier(e,'T12')||e.cat==='T3';
  return e.cat===k;
}
function tierDefinitions(esc){
  return `<div class="tier-guide">${annotationAtlas.tiers.map(t=>`<section data-swatch="T${t.id}"><b>T${t.id} · ${esc(t.name)}</b><p>${esc(t.definition)}</p><small>${esc(t.examples)}</small></section>`).join('')}</div>
    <p><b>Unresolved</b> means the available evidence cannot support a tier decision. Withhold these records and T4 from positive labels. A different project covering the same locus never changes the tier.</p>`;
}
function sourceBreakdown(ids,items){
  const counts=new Map();
  for(const tax of new Set(ids)){
    const seen=new Map();
    for(const e of items(tax)){
      for(const key of ['',e.provider]){
        if(!seen.has(key))seen.set(key,new Set());
        seen.get(key).add(e.cat);
      }
    }
    for(const [key,cats] of seen){
      if(!counts.has(key))counts.set(key,{T1:0,T2:0,T3:0,T4:0,Open:0,T12:0,T123:0});
      const row=counts.get(key);
      for(const cat of cats)row[cat]++;
      if(cats.has('T1')||cats.has('T2'))row.T12++;
      if(cats.has('T1')||cats.has('T2')||cats.has('T3'))row.T123++;
    }
  }
  return [...counts].sort(([l,a],[r,b])=>!l?-1:!r?1:b.T123-a.T123||l.localeCompare(r));
}

function sourceTable(rows,esc,focus){
  const heads=['T123','T12',...evidenceTypes];
  const head=k=>({T123:'1–3',T12:'1+2',Open:'?'})[k]||k;
  return `<div class="sources-scroll"><table class="source-counts"><thead><tr><th>Provider</th>${heads.map(cat=>'<th title="'+tierName(cat)+'">'+head(cat)+'</th>').join('')}</tr></thead>
    <tbody>${rows.map(([name,r])=>`<tr data-provider="${esc(name)}"><th scope="row">${esc(name||'All providers')}</th>${heads.map(cat=>{
      const n=r[cat],active=focus.provider===name&&focus.cat===cat;
      return `<td>${n||active||!name?`<button type="button" data-lens="${cat}" aria-pressed="${active}" aria-label="${esc(name||'All providers')} · ${tierName(cat)} · ${n} species">${matrixNumber(n)}</button>`:'–'}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const evidenceLink=(esc,u,name)=>`<a target="_blank" rel="noopener" href="${esc(u)}">${esc(name)}</a>`;
function provenance(e,esc){
  const p=annotationAtlas.provenance[e.release];
  const link=(u,n)=>evidenceLink(esc,u,n);
  const refs=[
    p.division&&esc('Benchmark division · '+p.division.replaceAll('_',' ')+' · nuclear code '+p.genetic_code),
    p.project_url&&link(p.project_url,'Project methods'),
    p.accession&&link('https://www.ncbi.nlm.nih.gov/nuccore/'+p.accession,p.accession),
    ...(p.projects||[]).map(x=>link('https://www.ncbi.nlm.nih.gov/bioproject/'+x,x)),
    ...(p.pubmed||[]).map(x=>link('https://pubmed.ncbi.nlm.nih.gov/'+x,'Accession reference '+x)),
    ...Object.keys(p.inputs||{}).map(u=>link(u,u.split('/').at(-1).slice(0,78)||'Supporting file'))
  ].filter(Boolean);
  return `<small>Reference · ${esc(e.assembly||'Build unspecified')}${e.producer&&e.producer!==e.provider?' · '+esc(e.producer):''}
    ${e.version&&!e.m.includes(e.version)?' · '+esc(e.version):''}${e.origin?' · shared origin '+esc(e.origin):''}</small>
    ${p.method?'<small>'+esc(p.method)+'</small>':''}
    <details><summary>Provenance · ${esc(p.basis)}</summary><small>Release ${esc(e.release)}${p.basis==='selected intervals'?' · original record multiplicity unavailable':''}</small>
    ${refs.map(s=>'<small>'+s+'</small>').join('')}</details>`;
}

function evidenceCard(e,esc){
  const why=Object.entries(e.why).sort((l,r)=>r[1]-l[1]);
  const total=e.through, lower=e.bound?'≥':'';
  return `<div class="source-card" data-evidence="${e.cat}">
    <strong><a href="#view=sources&sourceView=providers&provider=${encodeURIComponent(e.provider)}&release=${e.release}">${esc(e.provider)}</a> · ${tierName(e.cat)}${e.cat==='T4'?' · Excluded':''}</strong>
    <div>${evidenceLink(esc,e.u,e.m)}</div>
    <div class="source-values">${esc(sourceCounts(e)||'No interval or window count')}${e.method==='documented'?' · reported only':''}</div>
    ${total&&e.cat!=='T1'?`<small>Through ${e.cat} in this release · ${matrixNumber(total[0])} distinct intervals · ${lower+matrixNumber(total[1])} windows · ${lower+matrixNumber(total[2])} contexts</small>`:''}
    ${why.map(([id,n])=>{
      const [reason,url,, ,version]=annotationAtlas.rules[id];
      return `<small>${n!=null?'<b>'+matrixNumber(n)+'</b> '+(e.records!=null?'placements':esc(e.unit||'intervals'))+' · ':''}${esc(reason)}${url?' '+evidenceLink(esc,url,'Basis ↗'):''}
        <span class="method-id">${esc(id)} v${version}${e.examples?.[id]?' · e.g. '+esc(e.examples[id]):''}</span></small>`;
    }).join('')}
    ${e.transfer?e.transfer.map(([tax,name,scope])=>`<small><b>Transferred from ${esc(name||'unnamed donor')}${tax?' ('+tax+')':''}</b> · ${esc(scope)}</small>`).join(''):''}
    ${e.note?'<small>'+esc(e.note)+'</small>':''}${provenance(e,esc)}
  </div>`;
}

// Cumulative counts are exact within a release. Prefer strong evidence, then the largest available
// single-release window count at each threshold. Never sum competing builds.
function labelOptions(items,threshold){
  const byRelease=new Map(),strong=new Set((items||[]).filter(e=>e.cat==='T1'&&e.t>0).map(e=>e.release));
  for(const e of items||[]){
    if(!inTier(e,threshold))continue;
    const last=byRelease.get(e.release);
    if(last&&last.cat>=e.cat)continue;
    const [n,t,full]=e.through||[];
    byRelease.set(e.release,{...e,records:undefined,n,t,full});
  }
  const rank=e=>e.t>0 ? strong.has(e.release)?0:['Carbon-A','TOGA'].includes(e.provider)?2:1 : 3;
  return [...byRelease.values()].sort((a,b)=>rank(a)-rank(b)||(b.t??-1)-(a.t??-1)||a.cat.localeCompare(b.cat)||a.release.localeCompare(b.release));
}

function renderProviders(root,esc){
  const a=annotationAtlas,data=new Map();
  for(const [species,s] of Object.entries(a.species))for(const [feature,items] of Object.entries(s.features))for(const e of items){
    if(!data.has(e.provider))data.set(e.provider,{releases:new Map(),rules:new Map(),species:new Set(),examples:{}});
    const d=data.get(e.provider);
    d.species.add(s.ncbi_taxid);
    if(!d.releases.has(e.release)){
      d.releases.set(e.release,{species,t:s.ncbi_taxid,e,feature});
      for(const [k,row] of Object.entries(a.provenance[e.release].examples||{}))d.examples[k]=[s.ncbi_taxid,...row];
    }
    for(const k of Object.keys(e.why)){
      if(!d.rules.has(k))d.rules.set(k,new Set());
      d.rules.get(k).add(feature);
    }
  }
  const counts=new Map(sourceBreakdown(Object.keys(annotationRecords),id=>Object.values(annotationRecords[id].features).flat()));
  root.innerHTML=`<div class="provider-index"><p>${data.size} providers · ${matrixNumber(Object.keys(a.releases).length)} releases. We assign a tier to each feature using the provider’s own evidence, including originating projects it adopted. A provider can appear at several tiers.</p>
    ${tierDefinitions(esc)}
    <h3>Provider rules and originating projects</h3><label>Find a provider <input type="search" placeholder="Provider, producer or assembly"></label>
    <p>Counts show distinct species with evidence at each tier across features. Columns overlap. Select a provider for rules, examples and release files.</p><div class="provider-list"></div></div>`;
  const box=root.querySelector('.provider-index'),find=box.querySelector('input'),list=box.querySelector('.provider-list');
  const names=[...data.keys()].sort((l,r)=>data.get(r).species.size-data.get(l).species.size||l.localeCompare(r));
  const params=new URLSearchParams(location.hash.slice(1));
  const matchRelease=r=>[r.e.producer,r.e.assembly,r.species].join(' ').toLowerCase().includes(find.value.trim().toLowerCase());
  function show(){
    list.innerHTML=names.filter(n=>n.toLowerCase().includes(find.value.trim().toLowerCase())||[...data.get(n).releases.values()].some(matchRelease)).map(n=>{
      const d=data.get(n),c=counts.get(n);
      return `<details class="provider-row" data-provider="${esc(n)}"><summary><b>${esc(n)}</b><span>${matrixNumber(d.releases.size)} releases · ${matrixNumber(d.species.size)} species</span>${evidenceTypes.map(k=>`<small data-swatch="${k}">${k==='Open'?'?':k} · ${matrixNumber(c[k])}</small>`).join('')}</summary></details>`;
    }).join('')||'<p>No matching providers.</p>';
  }
  list.addEventListener('toggle',({target:el})=>{
    if(!el.matches('.provider-row')||!el.open||el.childElementCount>1)return;
    const d=data.get(el.dataset.provider),link=(t,f)=>'#view=annotations&species='+t+'&element='+f;
    const provider=a.providers[el.dataset.provider];
    const rules=[...d.rules].sort(([l],[r])=>(a.rules[l][2]||5)-(a.rules[r][2]||5)||l.localeCompare(r));
    el.insertAdjacentHTML('beforeend',`<div class="provider-body">
      <p>${esc(provider.notes)} ${provider.reference?evidenceLink(esc,provider.reference,'Provider methods ↗'):''}</p>
      <label>Release <select>${[...d.releases].sort((a,b)=>a[1].species.localeCompare(b[1].species)).map(([id,v])=>`<option value="${id}">${esc(v.species+' · '+(v.e.assembly||v.e.m)+' · '+v.e.m)}</option>`).join('')}</select></label>
      <div class="provider-release"></div>
      <h4>Decisions across this provider</h4>${rules.map(([key,features])=>{
        const [reason,url,tier,,version]=a.rules[key],example=d.examples[key];
        return `<div class="provider-rule"><b>${tier?'T'+tier:'Unresolved'}</b><div>${esc(reason)} ${url?evidenceLink(esc,url,'Method ↗'):''}
          <small>${esc(key)} v${version} · ${[...features].map(className).join(', ')}</small>
          ${example?`<small><a href="${link(example[0],example[2])}">${esc(example[1]||'Example placement')}</a> · ${esc(example[3].replaceAll('%25','%').replaceAll('%2C',',').replaceAll('%3B',' / ').replace(/^;| · ;/g,' · '))}</small>`:''}</div></div>`;
      }).join('')}</div>`);
    const select=el.querySelector('select');
    if(d.releases.has(params.get('release'))&&find.value===params.get('provider'))select.value=params.get('release');
    else if(find.value){
      const found=[...d.releases].find(([,r])=>matchRelease(r));
      if(found)select.value=found[0];
    }
    select.onchange=()=>{
      const {t,e,feature}=d.releases.get(select.value);
      el.querySelector('.provider-release').innerHTML=`${evidenceLink(esc,e.u,e.m)} · <a href="${link(t,feature)}">Species coverage ↗</a>${provenance(e,esc)}`;
    };
    select.onchange();
  },true);
  find.oninput=show;
  find.value=new URLSearchParams(location.hash.slice(1)).get('provider')||'';
  show();
  if(find.value){
    const direct=[...list.children].find(e=>e.dataset.provider===find.value)||list.querySelector('details');
    if(direct)direct.open=true;
  }
}
