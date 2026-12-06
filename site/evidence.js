"use strict";
const evidenceTypes=['T1','T2','T3','T4'];
const tierName=k=>({T12:'T1 + T2',T123:'T1–3'})[k]||k;
function inTier(e,k){

  if(k==='T12')return e.cat==='T1'||e.cat==='T2';
  if(k==='T123')return inTier(e,'T12')||e.cat==='T3';
  return e.cat===k;
}
function tierDefinitions(esc){
  return `<div class="tier-guide">${annotationAtlas.tiers.map(t=>`<section data-swatch="T${t.id}"><b>T${t.id} · ${esc(t.name)}</b><p>${esc(t.definition)}</p><small>${esc(t.examples)}</small></section>`).join('')}</div>
    <p>All positive labels require usable coordinates on an identified reference. Exclusions and their reasons are recorded at T4. A different project covering the same locus never changes the tier.</p>`;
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
      if(!counts.has(key))counts.set(key,{T1:0,T2:0,T3:0,T4:0,T12:0,T123:0});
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
  const head=k=>({T123:'1–3',T12:'1+2'})[k]||k;
  return `<div class="sources-scroll"><table class="source-counts"><thead><tr><th>Provider</th>${heads.map(cat=>'<th title="'+tierName(cat)+'">'+head(cat)+'</th>').join('')}</tr></thead>
    <tbody>${rows.map(([name,r])=>`<tr data-provider="${esc(name)}"><th scope="row">${esc(name||'All providers')}</th>${heads.map(cat=>{
      const n=r[cat],active=focus.provider===name&&focus.cat===cat;
      return `<td>${n||active||!name?`<button type="button" data-lens="${cat}" aria-pressed="${active}" aria-label="${esc(name||'All providers')} · ${tierName(cat)} · ${n} species">${matrixNumber(n)}</button>`:'–'}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const evidenceLink=(esc,u,name)=>!/^https?:\/\//i.test(u)?esc(name):`<a target="_blank" rel="noopener" href="${esc(u)}">${esc(name)}</a>`;
function provenance(e,esc){
  const p=e.provenance;
  const link=(u,n)=>evidenceLink(esc,u,n);
  const inputs=[...new Set(Object.values(p.suppliers||{}).flat())];
  const studies=[...new Set([p.project_url,p.method_url,p.study_url,p.paper,p.article].filter(u=>typeof u==='string'))];
  const sizes=p.reference_sizes||p.sequence_sizes;
  const refs=[
    (p.provider_reference||p.assembly_alias)&&esc('Provider reference · '+(p.provider_reference||p.assembly_alias)),
    p.mirror&&esc(p.mirror),
    p.species_label&&esc('Source organism · '+p.species_label),
    inputs.length&&esc('Suppliers across this release · '+inputs.join(', ')),
    p.interpro?.url&&link(p.interpro.url,'Ensembl protein signatures')+
      ' · '+matrixNumber(p.interpro.translations)+' translations matched in this release'+
      (p.interpro.example?' · '+esc(p.interpro.example):''),
    typeof sizes==='string'&&link(sizes,'Sequence lengths'),
    p.reference_table&&link(p.reference_table,'Reference table'),
    p.division&&esc('Benchmark division · '+p.division.replaceAll('_',' ')+' · nuclear code '+p.genetic_code),
    p.identity&&esc(p.identity),
    (p.input_taxid||p.original_taxid)&&esc('Source TaxID · '+(p.original_taxid||p.input_taxid)+(p.original_name?' · '+p.original_name:'')),
    (p.identity_url||p.taxon_reference)&&link(p.identity_url||p.taxon_reference,'Species identity'),
    ...studies.map((u,i)=>link(u,i?'Supporting study':'Project methods')),
    p.bioproject&&link((p.bioproject.startsWith('PRJCA')?'https://ngdc.cncb.ac.cn/bioproject/browse/':'https://www.ncbi.nlm.nih.gov/bioproject/')+p.bioproject,p.bioproject),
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
    <strong><a href="#view=sources&sourceView=providers&provider=${encodeURIComponent(e.provider)}&species=${e.tax}&release=${e.release}">${esc(e.provider)}</a> · ${tierName(e.cat)}${e.cat==='T4'?' · Excluded':''}</strong>
    <div>${evidenceLink(esc,e.u,e.m)}</div>
    <div class="source-values">${esc(sourceCounts(e)||'No interval or window count')}${e.method==='documented'?' · reported only':''}</div>
    ${total&&e.cat!=='T1'?`<small>Through ${e.cat} in this release · ${matrixNumber(total[0])} distinct intervals · ${lower+matrixNumber(total[1])} windows · ${lower+matrixNumber(total[2])} contexts</small>`:''}
    ${why.map(([id,n])=>{
      const [reason,url,, ,version]=annotationAtlas.rules[id];
      return `<small>${n!=null?'<b>'+matrixNumber(n)+'</b> '+(e.records!=null?'placements':esc(e.unit||'intervals'))+' · ':''}${esc(reason)}${url?' '+evidenceLink(esc,url,'Basis ↗'):''}
        <span class="method-id">${esc(id)} v${version}${e.examples?.[id]?' · e.g. '+esc(e.examples[id]):''}</span></small>`;
    }).join('')}
    ${e.transfer?e.transfer.map(([tax,name,scope,reference])=>`<small><b>Donor species · ${esc(name||'unnamed donor')}${tax?' ('+tax+')':''}</b> · ${esc(scope)} ${reference&&reference.startsWith("https://")?`<a href="${esc(reference)}" target="_blank" rel="noopener">Source</a>`:""}</small>`).join(''):''}
    ${e.note?'<small>'+esc(e.note)+'</small>':''}${provenance(e,esc)}
  </div>`;
}

// Compare the coverage available at this threshold without adding overlapping releases.
function labelOptions(items,threshold){
  const byRelease=new Map(),strong=new Set((items||[]).filter(e=>e.cat==='T1'&&e.t>0).map(e=>e.release));
  for(const e of items||[]){
    if(!inTier(e,threshold))continue;
    const last=byRelease.get(e.release);
    if(last&&last.cat>=e.cat)continue;
    const [n,t,full]=e.through||[e.n,e.t,e.full];
    byRelease.set(e.release,{...e,records:undefined,n,t,full});
  }
  return [...byRelease.values()].sort((a,b)=>
    (b.t??-1)-(a.t??-1)||Number(strong.has(b.release))-Number(strong.has(a.release))||
    a.cat.localeCompare(b.cat)||(b.n??-1)-(a.n??-1)||a.release.localeCompare(b.release));
}

function renderProviders(root,esc){
  const a=annotationAtlas,entries=Object.values(a.providers);
  const total=entries.reduce((n,p)=>n+p.releases,0),species=a.index.species;
  const count=sourceBreakdown(Object.keys(annotationRecords),t=>Object.values(annotationRecords[t].features).flat());
  root.innerHTML=`<div class="provider-index"><p>${entries.length} providers · ${matrixNumber(total)} releases for species in Annotations. Each tier reflects evidence from that provider, including projects it adopted.</p>
    ${tierDefinitions(esc)}
    <h3>Provider rules and originating projects</h3><label>Find a provider <input type="search" placeholder="Database or project name"></label>
    <p>Counts show distinct species at each tier. Tiers can overlap. Open a provider for its rules and examples, or highlight all of its species in Annotations.</p><div class="provider-list"></div></div>`;
  const box=root.querySelector('.provider-index'),find=box.querySelector('input'),list=box.querySelector('.provider-list');
  const params=new URLSearchParams(location.hash.slice(1));
  function show(){
    const q=find.value.trim().toLowerCase();
    list.innerHTML=count.filter(([n])=>n&&(!q||[n,a.providers[n].name].join(" ").toLowerCase().includes(q))).map(([n,c])=>{
      const d=a.providers[n];
      return `<details class="provider-row" data-provider="${esc(n)}"><summary><b>${esc(n)}</b><span>${matrixNumber(d.releases)} releases · ${matrixNumber(c.T123)} species at T1–3</span>${evidenceTypes.map(k=>`<small data-swatch="${k}">${k} · ${matrixNumber(c[k])}</small>`).join('')}</summary></details>`;
    }).join('')||'<p>No matching providers.</p>';
  }
  list.addEventListener('toggle',async({target:el})=>{
    if(!el.matches('.provider-row')||!el.open||el.childElementCount>1)return;
    const n=el.dataset.provider,d=a.providers[n];
    const link=(t,f)=>'#view=annotations&subset=all&provider='+encodeURIComponent(n)+(t?'&species='+t+'&element='+f:'');
    const rules=Object.entries(d.examples).sort(([l],[r])=>a.rules[l][2]-a.rules[r][2]||l.localeCompare(r));
    el.insertAdjacentHTML('beforeend',`<div class="provider-body">
      <p>${esc(d.notes)} ${d.reference?evidenceLink(esc,d.reference,'Provider methods ↗'):''}</p>
      <p><a href="${link()}">Highlight ${esc(n)} in Annotations ↗</a></p>
      <div class="provider-release"></div>
      <h4>Tier assignments · select a class to see an example</h4>${rules.map(([key,examples])=>{
        const [reason,url,tier,,version]=a.rules[key];
        return `<div class="provider-rule"><b>T${tier}</b><div>${esc(reason)} ${url?evidenceLink(esc,url,'Method ↗'):''}
          <small>${esc(key)} v${version} · ${Object.entries(examples).map(([f,t])=>`<a href="${link(t,f)}" title="${esc(species[t].name)}">${className(f)}</a>`).join(' · ')}</small></div></div>`;
      }).join('')}</div>`);
    const t=Number(params.get('species')),rid=params.get('release');
    if(!species[t]||!rid||n!==params.get('provider'))return;
    const slot=el.querySelector('.provider-release');
    try{
      const items=await loadSpeciesEvidence(t);
      for(const [f,records] of Object.entries(items)){
        const e=records.find(r=>r.release===rid&&r.provider===n);
        if(e){slot.innerHTML=evidenceLink(esc,e.u,e.m)+' · <a href="'+link(t,f)+'">'+esc(species[t].name)+'</a>'+provenance(e,esc);return;}
      }
    }catch(err){slot.textContent=err.message;}
  },true);
  find.oninput=show;
  find.value=new URLSearchParams(location.hash.slice(1)).get('provider')||'';
  show();
  if(find.value){
    const direct=[...list.children].find(e=>e.dataset.provider===find.value)||list.querySelector('details');
    if(direct)direct.open=true;
  }
}
