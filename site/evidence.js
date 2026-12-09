"use strict";
const evidenceTypes=['T1','T2','T3','T4'];
const tierName=k=>({T12:'T1 + T2',T123:'T1–3'})[k]||k;
const annotationSourceNames={
  'Bacterial TSS atlas':'Bacterial TSS compendium',
  'Pig repressor atlas':'Pig repressor predictions',
  'Plasmodium 5′ cap atlas':'Plasmodium 5′ cap profiles',
  'Pol III atlas':'Pol III binding profiles',
  'Villar liver atlas':'Villar liver regulatory profiles',
};
function annotationSourceText(value){
  return String(value??'').replace(
    /Bacterial TSS atlas|Pig repressor atlas|Plasmodium 5′ cap atlas|Pol III atlas|Villar liver atlas|\batlas\b/gi,
    name=>annotationSourceNames[name]||(name[0]==='A'?'Dataset':'dataset'));
}
function inTier(e,k){

  if(k==='T12')return e.cat==='T1'||e.cat==='T2';
  if(k==='T123')return inTier(e,'T12')||e.cat==='T3';
  return e.cat===k;
}
function ruleFeatures(provider,rule,render=className){
  const examples=annotationAtlas.providers[provider].examples[rule];
  return classRegistry.classes.filter(c=>Object.hasOwn(examples,c.id))
    .map(c=>render(c.id,examples[c.id])).join(' · ');
}
function tierDefinitions(esc,counts){
  const cards=annotationAtlas.tiers.map(t=>{
    const ex=t.examples[0],k='T'+t.id;
    const body=`<b>${k} · ${esc(t.name)}</b><span>${esc(t.definition)}</span>`;
    return counts
      ? `<button type="button" data-swatch="${k}" data-tier="${t.id}" aria-controls="tier-cases" aria-pressed="false">${body}<small>${matrixNumber(counts[k])} species · Examples ↓</small></button>`
      : `<section data-swatch="${k}">${body}<small><strong>${esc(annotationSourceText(ex.provider))} · ${esc(ruleFeatures(ex.provider,ex.rule))}</strong><br>${esc(annotationSourceText(ex.description))} (${matrixNumber(ex.count)} species)</small></section>`;
  }).join('');
  return `<div class="tier-guide">${cards}</div>
    ${counts?'':'<a href="#view=sources&sourceView=providers">More examples and species counts ↗</a>'}
    <p>Positive labels require usable coordinates on an identified reference. T4 excludes the affected records. Evidence from a different provider never changes the tier.</p>`;
}
function evidenceRule(provider,key){
  const [reason,url,tier,scope,version]=annotationAtlas.rules[key];
  if(provider==='Carbon-A'&&key==='exclude.partial'){
    const ex=annotationAtlas.tiers.find(t=>t.id===tier).examples.find(e=>e.rule===key&&e.provider===provider);
    return [ex.description,'https://huggingface.co/HuggingFaceBio/Carbon-A-1.2B/blob/ee6359990109eef6adccfd19aba8ca64b48ae514/annotation_pipeline/src/utils.py#L492',tier,scope,version];
  }
  return [annotationSourceText(reason),url,tier,scope,version];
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
  const heads=['T123','T12',...(hasReferenceRelease?evidenceTypes.slice(0,3):evidenceTypes)];
  const head=k=>({T123:'1–3',T12:'1+2'})[k]||k;
  return `<div class="sources-scroll"><table class="source-counts"><thead><tr><th>Provider</th>${heads.map(cat=>'<th title="'+tierName(cat)+'">'+head(cat)+'</th>').join('')}</tr></thead>
    <tbody>${rows.map(([name,r])=>`<tr data-provider="${esc(name)}"><th scope="row">${esc(annotationSourceText(name)||'All providers')}</th>${heads.map(cat=>{
      const n=r[cat],active=focus.provider===name&&focus.cat===cat;
      return `<td>${n||active||!name?`<button type="button" data-lens="${cat}" aria-pressed="${active}" aria-label="${esc(annotationSourceText(name)||'All providers')} · ${tierName(cat)} · ${n} species">${matrixNumber(n)}</button>`:'–'}</td>`;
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
    inputs.length&&esc('Suppliers across this release · '+inputs.map(annotationSourceText).join(', ')),
    p.interpro?.url&&link(p.interpro.url,'Ensembl protein signatures')+
      ' · '+matrixNumber(p.interpro.translations)+' translations matched in this release'+
      (p.interpro.example?' · '+esc(p.interpro.example):''),
    typeof sizes==='string'&&link(sizes,'Sequence lengths'),
    p.reference_table&&link(p.reference_table,'Reference table'),
    p.division&&esc('Carbon-A group · '+({vertebrate_mammalian:'Mammals',vertebrate_other:'Other vertebrates',invertebrate:'Invertebrates',plant:'Plants',fungi:'Fungi',protozoa:'Protozoa'}[p.division]||p.division)+' · genetic code '+p.genetic_code),
    p.genetic_code_confidence_warning!=null&&esc('Genetic-code confidence warning · '+(p.genetic_code_confidence_warning?'Yes · complete predictions stay at T3':'No')),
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
  return `<small>${hasReferenceRelease?'Provider assembly':'Reference'} · ${esc(e.assembly||'Build unspecified')}${e.producer&&e.producer!==e.provider?' · '+esc(annotationSourceText(e.producer)):''}
    ${e.version&&!e.m.includes(e.version)?' · '+esc(annotationSourceText(e.version)):''}${e.origin?' · shared origin '+esc(e.origin):''}</small>
    ${p.method?'<small>'+esc(annotationSourceText(p.method))+'</small>':''}
    <details><summary>Provenance · ${esc(p.basis)}</summary><small>Release ${esc(e.release)}${p.basis==='selected intervals'?' · original record multiplicity unavailable':''}</small>
    ${refs.map(s=>'<small>'+s+'</small>').join('')}</details>`;
}

function placementSummary(e,esc){
  if(e.cat==='T4')return '<div>Excluded by the source evidence rule before placement.</div>';
  if(e.accepted==null)return '<div><b>Provider only · no reference placement available</b></div>';
  const losses=Object.entries(e.dropped||{}).sort((a,b)=>b[1]-a[1]);
  const omitted=losses.reduce((n,[,v])=>n+v,0);
  const headline=e.accepted?matrixNumber(e.accepted)+' accepted source assertion'+(e.accepted===1?'':'s')+' on the project reference':'Provider only · 0 assertions placed on the project reference';
  return '<div><b>'+headline+'</b></div>'+(omitted?'<small>'+matrixNumber(e.accepted+omitted)+' eligible source assertion'+(e.accepted+omitted===1?'':'s')+' · '+matrixNumber(omitted)+' omitted ('+
    losses.map(([reason,n])=>esc(reason)+' · '+matrixNumber(n)).join(', ')+')</small>':'');
}
function evidenceCard(e,esc,feature){
  const why=Object.entries(e.why).sort((l,r)=>r[1]-l[1]);
  const total=e.through, lower=e.bound?'≥':'';
  return `<div class="source-card" data-evidence="${e.cat}">
    <strong><a href="#view=sources&sourceView=providers&provider=${encodeURIComponent(e.provider)}&species=${e.tax}&release=${encodeURIComponent(e.release)}${feature?'&element='+encodeURIComponent(feature):''}">${esc(annotationSourceText(e.provider))}</a> · ${tierName(e.cat)}${e.cat==='T4'?' · Excluded':''}</strong>
    <div>${evidenceLink(esc,e.u,annotationSourceText(e.m))}</div>
     ${hasReferenceRelease?placementSummary(e,esc):''}
    <div class="source-values">${hasReferenceRelease?'Original provider counts · ':''}${esc(sourceCounts(e)||'No interval or window count')}${e.method==='documented'?' · reported only':''}</div>
    ${total&&e.cat!=='T1'?`<small>${hasReferenceRelease?'Provider totals through ':'Through '}${e.cat} in this release · ${matrixNumber(total[0])} distinct intervals · ${lower+matrixNumber(total[1])} windows · ${lower+matrixNumber(total[2])} contexts</small>`:''}
    ${why.map(([id,n])=>{
      const [reason,url,, ,version]=evidenceRule(e.provider,id);
      return `<small>${n!=null?'<b>'+matrixNumber(n)+'</b> '+(e.records!=null?'placements':esc(e.unit||'intervals'))+' · ':''}${esc(reason)}${url?' '+evidenceLink(esc,url,'Basis ↗'):''}
        <span class="method-id">${esc(id)} v${version}${e.examples?.[id]?' · e.g. '+esc(e.examples[id]):''}</span></small>`;
    }).join('')}
    ${e.transfer?e.transfer.map(([tax,name,scope,reference])=>`<small><b>Donor species · ${esc(name||'unnamed donor')}${tax?' ('+tax+')':''}</b> · ${esc(scope)} ${reference&&reference.startsWith("https://")?`<a href="${esc(reference)}" target="_blank" rel="noopener">Source</a>`:""}</small>`).join(''):''}
    ${e.note?'<small>'+esc(annotationSourceText(e.note))+'</small>':''}${provenance(e,esc)}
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
  const totals=count[0][1],num=matrixNumber;
  root.innerHTML=`<div class="provider-index">
    <h3>Evidence tiers</h3><p>${hasReferenceRelease?'These counts describe original provider evidence. Annotations shows which records were placed on the project reference. ':''}Choose a tier to see common reasons for assigning it. Each provider is assessed on its own evidence, including work it adopted.</p>
    ${tierDefinitions(esc,totals)}
    <div id="tier-cases" class="tier-cases" aria-live="polite" data-outline="Tier examples"></div>
    <h3>${hasReferenceRelease?'Original provider coverage':'Providers by coverage'}</h3>
    <p>${hasReferenceRelease?'Counts here include eligible provider coordinates even when none were placed on the project reference. ':''}${entries.length} providers · ${num(total)} releases. Groups reflect the species and clades in this project, including T4 exclusions. Within each group, providers with more T1–3 species come first. Each tier counts distinct species. A species may appear at multiple tiers.</p>
    <label>Find a provider <input type="search" placeholder="Name or scope shown below"></label>
    <div class="provider-list"></div></div>`;
  const box=root.querySelector('.provider-index'),find=box.querySelector('input'),list=box.querySelector('.provider-list');
  const params=new URLSearchParams(location.hash.slice(1));
  const cards=[...box.querySelectorAll('.tier-guide button')],panel=box.querySelector('#tier-cases');
  function showTier(t){
    const k='T'+t.id,n=totals[k];
    panel.dataset.swatch=k;
    cards.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tier==t.id)));
    panel.innerHTML=`<div role="heading" aria-level="4">${k} examples · ${num(n)} species with ${t.id===4?'excluded records':'evidence at this tier'}</div>
      <div class="case-definition">${esc(t.definition)}</div>
      <p>Bold labels name the features graded by each rule. One transcript can receive different tiers for its introns, coding sequence and untranslated regions. Examples are ranked by species count. Percentages use all ${k} species. Each species counts once per rule across features and assemblies, and can appear under several rules or tiers.</p>
      ${t.examples.map(e=>{
        const share=e.count*100/n;
        return `<div class="tier-case">
          <a href="#view=sources&amp;sourceView=providers&amp;provider=${encodeURIComponent(e.provider)}" data-rule-link="${esc(e.rule)}" data-source="${esc(annotationSourceText(e.provider))}">${esc(annotationSourceText(e.provider))}</a>
          <span><strong class="case-features">${esc(ruleFeatures(e.provider,e.rule))}</strong><br>${esc(annotationSourceText(e.description))}</span>
          <div class="case-count"><b>${num(e.count)}</b> · ${share<0.1?'&lt;0.1':share.toFixed(1)}%<i aria-hidden="true" style="--share:${share}%"></i></div>
        </div>`;
      }).join('')}`;
  }
  cards.forEach((b,i)=>b.onclick=()=>showTier(a.tiers[i]));
  showTier(a.tiers[0]);
  const headings=['Broad coverage','Several clades','Single clade','Single species'];
  const ranges=['50 or more clades','2–49 clades','Multiple species','One species'];
  function scope(n,d){
    if(d.single)return [3,species[d.single].name];
    const cs=d.clades.map(k=>a.taxonomy.clades[k]),total=cs.length;
    if(total===1)return [2,cs[0].label];
    const paths=cs.map(c=>a.taxonomy.branches[c.branch].path);
    const common=paths[0].filter((name,i)=>paths.every(p=>p[i]===name)).at(-1);
    const prefix=n==='Phytozome'?'Plants & algae':common;
    return [total>=50?0:1,(prefix?prefix+' · ':'')+num(total)+' clades'];
  }
  function show(){
    const q=find.value.trim().toLowerCase(),groups=headings.map(()=>[]);
    for(const [n,c] of count){
      if(!n)continue;
      const d=a.providers[n],[i,label]=scope(n,d);
      if(q&&![n,d.name,label,annotationSourceText(n)].join(' ').toLowerCase().includes(q))continue;
      groups[i].push(`<details class="provider-row" data-provider="${esc(n)}"><summary>
        <b>${esc(annotationSourceText(n))}<span>${esc(label)}</span></b>
        <span>${num(c.T123)} species at T1–3 · ${num(d.releases)} ${d.releases===1?'release':'releases'}</span>
        ${evidenceTypes.map(k=>`<small data-swatch="${k}">${k} · ${num(c[k])}</small>`).join('')}</summary></details>`);
    }
    list.innerHTML=groups.map((rows,i)=>rows.length?`<details class="provider-group" ${!i||q?'open':''}><summary>${headings[i]} <small>${ranges[i]} · ${rows.length} ${rows.length===1?'provider':'providers'}</small></summary>${rows.join('')}</details>`:'').join('')||'<p>No matching providers.</p>';
  }
  panel.onclick=event=>{
    const link=event.target.closest('[data-rule-link]');
    if(!link||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    event.preventDefault();
    find.value='';show();
    const row=list.querySelector(`[data-provider="${CSS.escape(link.dataset.source)}"]`);
    row.parentElement.open=true;
    row.addEventListener('toggle',()=>{
      const rule=row.querySelector(`[data-rule="${CSS.escape(link.dataset.ruleLink)}"]`);
      rule.focus({preventScroll:true});
      rule.scrollIntoView({block:'center'});
    },{once:true});
    row.open=true;
  };
  list.addEventListener('toggle',async({target:el})=>{
    if(!el.matches('.provider-row')||!el.open||el.childElementCount>1)return;
    const n=el.dataset.provider,d=a.providers[n];
    const link=(t,f)=>'#view=annotations&subset=all&provider='+encodeURIComponent(n)+(t?'&species='+t+'&element='+f:'');
    const rules=Object.entries(d.examples).sort(([l],[r])=>a.rules[l][2]-a.rules[r][2]||d.ruleCounts[r]-d.ruleCounts[l]||l.localeCompare(r));
    el.insertAdjacentHTML('beforeend',`<div class="provider-body">
      <div class="provider-notes">${d.notes.split('\n\n').map(line=>'<p>'+esc(annotationSourceText(line))+'</p>').join('')}${d.reference?evidenceLink(esc,d.reference,'Provider methods ↗'):''}
      ${n==='Ensembl'?evidenceLink(esc,'https://jun2026.archive.ensembl.org/info/genome/genebuild/2019_09_macaca_mulatta_gene_annotation.pdf#page=6','Human → macaque methods ↗'):''}
      ${n==='tRNADB-CE'?evidenceLink(esc,'https://academic.oup.com/nar/article/37/suppl_1/D163/1005613','Original review procedure ↗')+' '+evidenceLink(esc,'https://trna.ie.niigata-u.ac.jp/cgi-bin/trnadb/whole_download_alldata_file.cgi?FTYPE=TAB&DTYPE=CMP_ARC&VTYPE=0','Reviewer fields (archaea, ZIP) ↗'):''}
      ${n==='RefSeq'?evidenceLink(esc,'https://www.ncbi.nlm.nih.gov/refseq/annotation_euk/gnomon/','How Gnomon uses alignments ↗')+' '+evidenceLink(esc,'https://www.ncbi.nlm.nih.gov/genome/annotation_prok/evidence/','Protein family evidence ↗')+' '+evidenceLink(esc,'https://www.ncbi.nlm.nih.gov/nuccore/XM_002041480.2','Chimpanzee transcript ↗'):''}</div>
      <p><a href="${link()}">Highlight ${esc(annotationSourceText(n))} in Annotations ↗</a></p>
      <div class="provider-release"></div>
      ${n==='Carbon-A'?`<p><b>Three predictions in Arabidopsis thaliana</b> · <a href="${link(3702,'cds')}">Assembly GCA_000001735.2 ↗</a>. Gene 125 is complete and scores 0.955547 (T2). Gene 128 is complete and scores 0.022215 (T3). Gene 126 has no stop codon and its length is not divisible by three. Carbon-A marks it incomplete and leaves its score blank (T4). <a href="https://huggingface.co/HuggingFaceBio/Carbon-A-1.2B/blob/ee6359990109eef6adccfd19aba8ca64b48ae514/annotation_pipeline/README.md">How Carbon-A scores complete genes ↗</a></p>`:''}
      <h4>Why we assign each tier · select a feature for an example</h4>${rules.map(([key])=>{
        const [reason,url,tier,,version]=evidenceRule(n,key);
        return `<div class="provider-rule" data-swatch="T${tier}" data-rule="${esc(key)}" tabindex="-1"><b>T${tier}<small>${num(d.ruleCounts[key])} species</small></b><div><strong>${ruleFeatures(n,key,(f,t)=>`<a href="${link(t,f)}" title="${esc(species[t].name)}">${esc(className(f))}</a>`)}</strong><br>${esc(reason)} ${url?evidenceLink(esc,url,'Method ↗'):''}
          <small>${esc(key)} v${version}</small></div></div>`;
      }).join('')}</div>`);
    const t=Number(params.get('species')),rid=params.get('release'),feature=params.get('element');
    if(!species[t]||!rid||n!==params.get('provider'))return;
    const slot=el.querySelector('.provider-release');
    try{
      const items=await loadSpeciesEvidence(t);
      for(const [f,records] of Object.entries(items)){
        if(feature&&feature!==f)continue;
        const e=records.find(r=>r.release===rid&&r.provider===n);
        if(e){slot.innerHTML=evidenceLink(esc,e.u,annotationSourceText(e.m))+' · <a href="'+link(t,f)+'">'+esc(species[t].name)+' · '+esc(className(f))+'</a>'+provenance(e,esc);return;}
      }
    }catch(err){slot.textContent=err.message;}
  },true);
  find.oninput=show;
  const provider=params.get('provider')||'';
  find.value=annotationSourceText(provider);
  show();
  if(find.value){
    const direct=[...list.querySelectorAll('.provider-row')].find(e=>e.dataset.provider===provider)||list.querySelector('.provider-row');
    if(direct){direct.open=true;requestAnimationFrame(()=>direct.querySelector('summary').scrollIntoView({block:'center'}));}
  }
}
