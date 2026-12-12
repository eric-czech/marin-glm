"use strict";

const annotationAtlas=atlasData;
const annotationRecords=annotationAtlas.species;
function unpackEvidence(detail,tax){
  for(const items of Object.values(detail.features)){
    for(const e of items)Object.assign(e,detail.releases[e.release],{tax});
  }
  return detail.features;
}
for(const s of Object.values(annotationRecords)){
  if(s.selected){
    s.features=unpackEvidence(s.detail,s.ncbi_taxid);
    delete s.detail;
  }else{
    for(const items of Object.values(s.features))
      for(let i=0;i<items.length;i++)items[i]=annotationAtlas.symbols[items[i]];
  }
}
// Keep only a handful of recently used compressed drilldowns in memory.
const shardCache=new Map(), shardRequests=new Map();
async function unpackJSON(code){
  const binary=atob(code),raw=new Uint8Array(binary.length);
  for(let i=0;i<binary.length;i++)raw[i]=binary.charCodeAt(i);
  const stream=new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Response(stream).json();
}
window.loadEvidenceShard=(id,key,code)=>{
  const poll=shardRequests.get(id);
  if(key===annotationAtlas.shards[id])poll?.resolve(unpackJSON(code));
  else poll?.reject(Error('Data version changed. Reload the page.'));
};
async function loadSpeciesEvidence(t){
  if(annotationRecords[t].selected)return annotationRecords[t].features;
  const id=t%annotationAtlas.shards.length;
  if(!shardCache.has(id)){
    const load=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      shardRequests.set(id,{resolve,reject});
      script.src='data/support/site/evidence/'+id+'.js?v='+annotationAtlas.shards[id];
      script.onload=()=>{script.remove();reject(Error('Invalid provider file.'));};
      script.onerror=()=>{script.remove();reject(Error('Could not load the provider file.'));};
      document.head.append(script);
    }).finally(()=>shardRequests.delete(id));
    shardCache.set(id,load);
  }
  const cached=shardCache.get(id);
  shardCache.delete(id);
  shardCache.set(id,cached);
  for(const k of shardCache.keys()){
    if(shardCache.size<=5)break;
    if(!shardRequests.has(k))shardCache.delete(k);
  }
  try{return unpackEvidence((await cached)[t],t);}
  catch(error){shardCache.delete(id);throw error;}
}
const classRegistry=annotationAtlas.registry;
const classById=Object.fromEntries(classRegistry.classes.map(c=>[c.id,c]));
const className=id=>classById[id].display_name;


const defaultAnnotationTier='T123';
const hasReferenceRelease=annotationAtlas.referenceRelease!=null;
const acceptedEvidence=e=>e.cat!=='T4'&&e.accepted>0;
function referenceFeature(species,feature,tier){
  return species.referenceFeatures?.[feature]?.[tier-1]||[0,0];
}
function bestReferenceTier(species,feature,cutoff=3){
  const bands=species.referenceFeatures?.[feature];
  if(bands)for(let i=0;i<cutoff;i++)if(bands[i][0]>0)return 'T'+(i+1);
}
function referenceStatus(s){
  if(!s.referenceAssembly){
    if(s.referenceOmissionReason)return 'No project reference · '+s.referenceOmissionReason;
    return s.ref&&!s.annotated?'Published evaluations only · No eligible provider coordinates.':'No project reference available.';
  }
  const any=Object.keys(s.referenceFeatures||{}).length>0;
  return 'Project reference · '+s.referenceAssembly+(any?'':' · No T1–3 intervals placed.');
}
function referenceCoverageText([regions,windows]){
  return matrixNumber(regions)+' distinct intervals · '+matrixNumber(windows)+' positive 2-kb windows';
}
const strongestAnnotation=(items,match=e=>inTier(e,defaultAnnotationTier))=>items.find(match);

function featureGroupHeaders(columns,esc){
  return Object.entries(classRegistry.parents).map(([id,label])=>{
    const count=columns.filter(c=>c.parent_id===id).length;
    return count?`<th colspan="${count}" scope="colgroup" data-group="${id}">${esc(label)}</th>`:'';
  }).join('');
}
function featureLeafHeaders(columns,esc){
  return columns.map(c=>`<th scope="col" data-col="${c.id}" data-group="${c.parent_id}" title="${esc(c.definition)}">${esc(c.display_name)}</th>`).join('');
}
function featureHeaders(columns,esc,view){
  const groups=featureGroupHeaders(columns,esc),headers=featureLeafHeaders(columns,esc);
  return `<thead><tr>${indexCorner(view).replaceAll('__ROWSPAN__','2')}${groups}</tr><tr>${headers}</tr></thead>`;
}
function sourceCounts(e){
  const num=n=>n.toLocaleString('en-US');
  const prefix=e.bound?'≥':'';
  return [e.records!=null?num(e.records)+' placements':null,
          e.reported!=null?num(e.reported)+' '+e.unit:null,
          e.n!=null?num(e.n)+' distinct intervals':null,
          e.t!=null?prefix+num(e.t)+' positive 2-kb windows':null,
          e.full!=null?prefix+num(e.full)+' full 131-kb contexts':null].filter(Boolean).join(' · ');
}

let annotationDistancesReady;
function loadAnnotationDistances(){
  if(!annotationDistancesReady){
    const local=location.protocol==='file:'||['localhost','127.0.0.1','[::1]'].includes(location.hostname);
    annotationDistancesReady=local?new Promise(resolve=>{
      const script=document.createElement('script');
      script.src='data/support/local/timetree/annotation-ages.js';
      script.onload=()=>resolve(window.annotationAgeKey===annotationAtlas.ageKey?window.annotationAges:null);
      script.onerror=()=>resolve(null);
      document.head.append(script);
    }):Promise.resolve(null);
  }
  return annotationDistancesReady;
}

function renderAnnotations(root,{db,esc,state}){
  const a=annotationAtlas,index=db.coverage.projectIndex,taxa=Object.fromEntries(index.taxa.map(c=>[c.taxon_id,c]));
  const layouts=matrixViews;
  const records=annotationRecords;
  const all=index.rows.flatMap(r=>r.ids),expanded=new Set(),params=new URLSearchParams(location.hash.slice(1));
  const focal=t=>records[t].owner===t;
  const cases=all.filter(focal),selectionCount=all.filter(t=>records[t].selected).length;
  const fields=a.features,meta=t=>index.species[t],name=t=>meta(t).label;
  const evidence=(t,f)=>records[t].features[f]||[];
  const focus={provider:'',cat:defaultAnnotationTier};
  let menuRows=[],page=0,request=0;
  const includes=inTier;
  const matches=e=>(!focus.provider||e.provider===focus.provider)&&includes(e,focus.cat);
  // Cumulative coverage comes from the physical union. A named provider or an individual
  // tier uses the placement of that provider's own assertions, including overlapping ones.
  const available=(t,f)=>hasReferenceRelease?evidence(t,f).filter(acceptedEvidence):evidence(t,f);
  function best(t,f,cat,provider=''){
    const cutoff={T1:1,T12:2,T123:3}[cat];
    if(hasReferenceRelease&&cutoff&&!provider)return bestReferenceTier(records[t],f,cutoff);
    return strongestAnnotation(available(t,f),e=>includes(e,cat)&&(!provider||e.provider===provider))?.cat;
  }
  const relevant=(t,f)=>best(t,f,focus.cat,focus.provider);
  const sourceTitle=()=>[annotationSourceText(focus.provider)||'All providers',tierName(focus.cat)].join(' · ');

  const num=n=>n.toLocaleString('en-US',{maximumFractionDigits:2});
  const count=(xs,p)=>xs.filter(p).length;
  const option=(v,l)=>`<option value="${esc(v)}">${esc(l)}</option>`;
  const external=(u,l)=>`<a target="_blank" rel="noopener" href="${esc(u)}">${esc(l)}</a>`;
  const jump=t=>`<button class="at-link" data-pick="${t}">${esc(name(t))}</button>`;
  const taxon=t=>taxa[meta(t).taxon_id];
  const status=t=>speciesStatus(records[t]);
  const requested=(params.get('element')||'cds').toLowerCase();
  let t=Number(params.get('species'))||10090,f=fields.includes(requested)?requested:requested==='utr'?'5utr':requested==='ncrna'?'lncrna':'cds';
  if(!records[t])t=10090;
  let ages=null,rows=[],choices=[t],current='';
  root.innerHTML=`<section class="atlas">
    <header class="at-title"><h2>Species &amp; annotation coverage</h2><span>${num(all.length)} species · ${num(selectionCount)} selected</span></header>
    <div class="at-controls">
      <label>Row layout<select class="at-view counted" aria-describedby="at-row-note">${layouts.map(v=>option(v.id,v.label)).join('')}</select></label>
      <div class="scope-control"><label for="scope-native">Species included</label><select id="scope-native" class="at-filter counted" aria-describedby="species-note">${speciesScopes.map(v=>option(v.id,v.label)).join('')}</select></div>
      <label>Taxonomy<select class="at-branch"><option value="">All taxa</option>${taxonomyOptions(index,a.taxonomy,esc)}</select></label>
      <label>Find<input type="search" class="at-search" placeholder="Species, taxon or ID"></label><button class="secondary at-reset">Reset</button>
    </div>
    <div class="matrix-notes" aria-live="polite"></div>
    <div class="source-strip">
      <button type="button" class="source-open" aria-haspopup="dialog"></button>
      <button type="button" class="source-clear" hidden>Clear</button>
      <div class="source-legend">${a.tiers.slice(0,3).map(v=>`<span data-swatch="T${v.id}" title="${esc(v.definition)}">T${v.id} · ${esc(v.name)}</span>`).join('')}</div>
    </div>
    <div class="at-scope" aria-live="polite"></div>
    <details class="tier-help"><summary>Tier definitions &amp; examples</summary>${tierDefinitions(esc)}</details>
    <dialog class="source-picker" aria-label="Highlight annotation sources">
      <header><b>Highlight a source</b><button class="source-close" type="button" aria-label="Close">×</button></header>
      <p>Choose a count to highlight that provider and tier. 1+2 and 1–3 include multiple tiers. ${hasReferenceRelease?'Counts include only providers with accepted annotations on the project reference.':'T4 shows excluded evidence only.'} Each number counts distinct species in the current filters across all features. Columns and providers overlap.</p>
      <input type="search" placeholder="Find a provider" aria-label="Find a provider">
      <div class="source-options"></div>
    </dialog>
    <div class="at-layout"><div class="at-main">
      <div class="at-pages" hidden><button data-step="-1" type="button">Previous</button><span></span><button data-step="1" type="button">Next</button></div>
      <div class="project-trail"></div>
      <div class="at-scroll" tabindex="0" role="region" aria-label="Annotation matrix"><table class="at-matrix feature-grid"></table></div>
      <div class="at-caption" role="status"></div></div>
      <aside class="at-info" aria-label="Species and feature details"></aside>
    </div>
    <details class="at-policy"><summary>ID &amp; OD selections · ${cases.length/2} taxon pairs</summary>
    <p>${hasReferenceRelease?'The ID and OD selections used the original provider annotations. Reference placement does not change those assignments.':'Development (ID) and final evaluation (OD) species share counted T1 or T2 labels.'} We favor T1, similar distances to the nearest dated, annotated species that is not reserved, and useful published evaluations. A relative can join the same side if it adds evidence without reserving more species.</p>
    <p>We reserve whole species by holding them out of gLM pretraining and supervised head training. A 10 million year radius also reserves relatives whose split from the selected species was less than 10 million years ago. OD uses 10 or 5 million years. ID can also reserve the selected species alone. We cannot check a radius without a verified TimeTree date. Training membership is undecided.</p>
    <p>${a.comparison.matched} of ${cases.length/2} primary pairs have similar nearest distances (within 5 million years or a factor of 1.5). ${hasReferenceRelease?cases.filter(id=>records[id].role==='ID'&&fields.some(f=>referenceFeature(records[id],f,1)[1]>0&&referenceFeature(records[records[id].peer],f,1)[1]>0)).length:a.comparison.T1} pairs share at least one class with positive T1 windows on both sides. <span data-local-distance>Individual TimeTree ages are available locally.</span></p>
    <p><a href="#view=evaluations&amp;evalView=derived">Derived Evaluations</a> · <a href="#view=taxonomy">Explore the tree</a> · <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/annotation-policy.md">Selection method</a> · <a href="data/support/site/species-reservations.tsv" download>Reserved species (TSV)</a></p></details>
  </section>`;
  const panel=root.querySelector('.atlas'),$=s=>panel.querySelector(s);
  const updatePicker=speciesPicker($('.scope-control'));
  const table=$('.at-matrix'),wrap=$('.at-scroll'),info=$('.at-info');
  const layout=$('.at-view');
  const date=n=>n==null?'':' · '+num(n)+' Myr';
  const badge=(ids,role)=>{
    const picks=ids.filter(q=>records[q].selected&&records[q].role===role);
    if(!picks.length)return '';
    return `<button class="at-badge ${role}" data-role="${role}" title="${esc(picks.map(name).join(', '))}">${role}${picks.length>1?' '+picks.length:''}</button>`;
  };
  table.style.setProperty('--rail-width',indexRailWidth+'px');
  function mark(){
    table.querySelectorAll('.at-selected').forEach(b=>b.classList.remove('at-selected'));
    table.querySelector(`[data-at-row="${CSS.escape(current)}"] [data-feature="${f}"]`)?.classList.add('at-selected');
  }
  function render(target=0){
    const filter=$('.at-filter').value,b=$('.at-branch').value,txt=$('.at-search').value.trim().toLowerCase();
    syncScope(filter);
    const scope=all.filter(q=>{
      const v=meta(q);
      if(records[txt]?.ncbi_taxid)return String(q)===txt&&withinScope(index,taxon(q).branch,b);
      return withinScope(index,taxon(q).branch,b)&&(!txt||[q,v.key,v.label,v.name,v.alias,taxon(q).trail.join(' ')].join(' ').toLowerCase().includes(txt));
    }).map(q=>records[q]);
    const sets=Object.fromEntries(speciesScopes.map(o=>[o.id,scope.filter(o.match)]));
    const speciesNote=updatePicker(sets);
    const ids=sets[filter].map(s=>s.ncbi_taxid),visible=new Set(ids),view=layout.value;
    const counts={};
    for(const {id} of layouts){
      if(id==='allSpecies'&&view!==id){counts[id]=ids.length;continue;}
      const projected=projectRows(index,id,expanded,visible).filter(r=>r.ids.length);
      counts[id]=projected.length;
      if(id===view)rows=projected;
    }
    countOptions(layout,layouts,counts,'rows');
    matrixNotes($('.matrix-notes'),[
      ['Rows',rowNote(view,rows),'at-row-note'],['Species',speciesNote,'species-note'],
      ['Columns',fields.length+' functional classes.']
    ]);
    menuRows=sourceBreakdown(ids,q=>Object.values(records[q].features).flat().filter(e=>!hasReferenceRelease||acceptedEvidence(e)));
    const focused=!!focus.provider||focus.cat!==defaultAnnotationTier;
    const total=menuRows.find(([p])=>p===focus.provider)?.[1][focus.cat]||0;
    $('.source-open').textContent=(focused?sourceTitle():'All providers · T1–3')+' · '+num(total)+' species ▾';
    $('.source-clear').hidden=!focused;
    $('.at-scope').innerHTML='<b>Each number counts distinct species</b> '+(focused?'matching the highlight. The denominator counts the same tiers across all providers.':(hasReferenceRelease?'with T1–3 annotations placed on their project reference.':'with T1–3 evidence.'))+' The strip shows each species once at its strongest matching tier. Select a cell for providers, assemblies and T4 exclusions.';
    const limit=200,pages=$('.at-pages');
    if(target)page=Math.max(0,Math.floor(rows.findIndex(r=>r.ids.includes(target))/limit));
    page=Math.max(0,Math.min(page,Math.ceil(rows.length/limit)-1));
    const start=page*limit,shown=rows.slice(start,start+limit);
    pages.hidden=rows.length<=limit;
    pages.querySelector("span").textContent='Rows '+num(start+1)+'–'+num(start+shown.length)+' of '+num(rows.length);
    pages.firstElementChild.disabled=page===0;
    pages.lastElementChild.disabled=start+limit>=rows.length;
    const entries=coverageIndexLayout(shown,a.taxonomy.metadata);
    table.innerHTML=`<colgroup>${indexRailColumn}<col class="matrix-division-col" style="width:96px"><col class="matrix-group-col" style="width:88px"><col class="matrix-organism-col" style="width:204px">${fields.map(()=>'<col>').join('')}</colgroup>
      ${featureHeaders(fields.map(x=>classById[x]),esc,view)}
      <tbody>${entries.map(entry=>{
        const r=entry.row,ids=r.ids;
        const tags=badge(ids,'ID')+badge(ids,'OD');
        return `<tr data-at-row="${esc(r.id)}">${matrixIndex(entry,{esc,count:tags?'<span class="at-tags">'+tags+'</span>':''})}${fields.map(x=>{
          const bins={T1:0,T2:0,T3:0,T4:0};
          let total=0,n=0;
          for(const q of ids){
            if(best(q,x,focus.cat))total++;
            const tier=best(q,x,focus.cat,focus.provider);
            if(tier){bins[tier]++;n++;}
          }
          const label=r.label+' · '+className(x);
          const parts=Object.entries(bins).filter(v=>v[1]);
          const desc=label+' · '+sourceTitle()+' · '+n+' of '+ids.length+' species · strongest matching tier '+parts.map(([k,v])=>tierName(k)+' '+v).join(', ');
          const bar=n?'<span class="source-bar" aria-hidden="true">'+parts.map(([k,v])=>'<span data-swatch="'+k+'" style="flex:'+v+'"></span>').join('')+'</span>':'';
          return `<td data-group="${classById[x].parent_id}"><button class="at-value" data-feature="${x}" title="${esc(desc)}" aria-label="${esc(desc)}" style="--tint:${n?0.06+0.19*n/ids.length:0}">${n||(focused&&total?0:'–')}${focused&&total?'<small>/'+total+'</small>':''}${bar}</button></td>`;
        }).join('')}</tr>`;
      }).join('')}</tbody>`;
    bindMatrixPaths(table,$('.project-trail'),view===branchLayout.id?'Point to a row for its lineage.':undefined);
    $('.at-caption').textContent=`${num(ids.length)} species shown · Tint shows the fraction of species counted in the row. A dash means no matching label.`;
    if(!ids.length){request++;info.textContent='No matching species. Change the filter or reset.';return;}
    if(!shown.some(r=>r.ids.includes(t)))t=shown[0].ids[0];
    const row=shown.find(r=>r.id===current&&r.ids.includes(t))||shown.find(r=>r.ids.includes(t));
    choices=row.ids;current=row.id;
    inspect();
  }
  async function inspect(){
    const nonce=++request;
    const s=records[t],d=a.decisions[s.taxon_id],own=records[s.owner];
    const n=meta(t),at=taxon(t);
    const which=focal(t)?(s.radius?s.radius+' Myr radius · '+matrixQuantity(s.buffer?.length||0,'relatives'):'Species only'):
      own?'Within '+own.radius+' Myr of '+jump(s.owner):'';
    const breakdown=sourceBreakdown(choices,q=>available(q,f));
    const totals=breakdown[0]?.[1];
    const group=rows.find(row=>row.id===current);
    const taxonomy=`#view=taxonomy&taxid=${t}&subset=${speciesScope}`;
    const permalink=withRowLayout(new URLSearchParams({view:'annotations',species:t,element:f,subset:speciesScope}),layout.value,'mixed');
    info.innerHTML=`<div class="source-detail">
      <section class="group-sources"><h3>${esc(group?.label||name(t))} · ${className(f)}</h3>
        ${totals?`<p><b>${num(totals.T123)} of ${num(choices.length)}</b> ${hasReferenceRelease?'species with T1–3 annotations on the project reference.':'species with T1–3 evidence · '+num(totals.T4)+' with T4 records.'}</p>
        ${sourceTable(breakdown,esc,focus)}<small>Select a count to highlight its source. Species can appear under multiple tiers and providers. 1–3 and 1+2 count each species once.</small>`:(hasReferenceRelease?'<p>No annotations placed on the project reference for this feature.</p>':'<p>No evidence for this feature.</p>')}
      </section>
      <section class="species-sources"><div class="at-pick"><select aria-label="Species in selected row" class="at-species">${choices.map(q=>option(q,name(q)+(records[q].role?' · '+status(q):'')+(relevant(q,f)?' ✓':''))).join('')}</select><select aria-label="Feature" class="at-feature">${fields.map(x=>option(x,className(x))).join('')}</select></div>
      <small>${esc(at.trail.slice(0,-1).join(' › '))} · <a href="${taxonomy}">${esc(at.label)} ↗</a></small>
      <h3>${esc(n.name)} <a href="#${esc(permalink)}" aria-label="Link to this species and feature">↗</a></h3>
      <small>${external('https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+t,'NCBI TaxID '+t)}${s.tasks?' · '+matrixQuantity(s.tasks,'published tasks'):''}</small>
      <p><b>${status(t)}</b>${which?' · '+which:''}${!s.placed?' · Cannot check the reservation radius.':''}</p>
      ${hasReferenceRelease?'<p>'+esc(referenceStatus(s))+'</p>':!s.annotated?'<p>Included through published evaluations. No usable T1–3 annotation.</p>':''}
      ${s.buffer?.length?`<details><summary>Reserved relatives inside this radius</summary>${s.buffer.map(jump).join(' · ')}</details>`:''}
      ${s.selected?`<div class="at-pair">Nearest dated species with ${hasReferenceRelease?'original provider labels':'annotations'} outside all reservations · ${jump(s.nearest)}${date(ages?.[t])}
        <small>${s.similar?'Similar distance to':'Distance differs from'} the ${records[s.peer].role} comparison · ${jump(s.peer)}${date(ages?.[s.peer])}</small></div>`:''}
      <small>${d.reason?esc(d.reason):'Taxon selections · ID '+jump(d.ID)+' · OD '+jump(d.OD)}</small>
      <h4>${className(f)} evidence</h4>${hasReferenceRelease&&s.referenceAssembly?'<p><b>Project reference · T1–3</b><br>'+referenceCoverageText(referenceFeature(s,f,3))+'</p>':''}<small>${esc(classById[f].definition)}</small>
      <div class="at-evidence" aria-live="polite">Loading provider records…</div>
      <small>${hasReferenceRelease?'The project total counts overlapping providers once. Provider counts refer to each source’s original assembly.':'Window counts use one reference at a time. Releases can overlap.'} Transfers are shown when documented.</small>
      </section></div>`;
    $('.at-species').value=t;$('.at-feature').value=f;
    mark();
    try{
      const features=await loadSpeciesEvidence(t);
      if(nonce!==request||!panel.isConnected)return;
      const items=features[f]||[],excluded=items.filter(e=>e.cat==='T4'),usable=items.filter(e=>e.cat!=='T4');
      const cards=items=>items.sort((l,r)=>Number(matches(r))-Number(matches(l))).map(e=>evidenceCard(e,esc,f)).join('');
      if(hasReferenceRelease){
        const accepted=usable.filter(acceptedEvidence),providerOnly=usable.filter(e=>!acceptedEvidence(e));
        const extra=(rows,label)=>rows.length?`<details class="excluded-list" ${!accepted.length?'open':''}><summary>${label} · ${rows.length}</summary>${cards(rows)}</details>`:'';
        $('.at-evidence').innerHTML=cards(accepted)+extra(providerOnly,'Provider only')+extra(excluded,'T4 · Excluded')||
          '<p>No provider records for this feature.</p>';
        return;
      }
      const problem=focus.cat==='T4';
      const other=excluded.length?`<details class="excluded-list" ${problem||!usable.length?'open':''}><summary>T4 · ${matrixQuantity(excluded.length,'excluded assessments')}</summary>${cards(excluded)}</details>`:'';
      const ok=usable.length?cards(usable):'<p>No usable annotations for this feature.</p>';
      $('.at-evidence').innerHTML=problem?other+ok:ok+other;
    }catch(err){
      if(nonce===request&&panel.isConnected){
        $('.at-evidence').innerHTML=esc(err.message)+' <button type="button">Retry</button>';
        $('.at-evidence button').onclick=inspect;
      }
    }
  }
  const picker=$('.source-picker');
  function options(){
    const query=picker.querySelector('input').value.trim().toLowerCase();
    const list=menuRows.filter(([p])=>!p||[p,annotationSourceText(p)].join(' ').toLowerCase().includes(query));
    $('.source-options').innerHTML=list.length?sourceTable(list,esc,focus)+(list.length===1&&query?'<p>No matching providers.</p>':''):(hasReferenceRelease?'<p>No matching providers with annotations on the project reference.</p>':'<p>No evidence for these species.</p>');
  }
  $('.source-open').onclick=()=>{
    picker.querySelector('input').value='';options();picker.showModal();picker.querySelector('input').focus();
  };
  $('.source-close').onclick=()=>picker.close();
  picker.onclick=e=>{if(e.target===picker&&e.clientX!==0){
    const r=picker.getBoundingClientRect();
    if(e.clientX<r.left||e.clientY<r.top||e.clientX>r.right||e.clientY>r.bottom)picker.close();
  }};
  picker.querySelector('input').oninput=options;
  function clearFocus(){focus.provider='';focus.cat=defaultAnnotationTier;}
  $('.source-clear').onclick=()=>{clearFocus();render();};
  function resetFilters(){
    clearFocus();
    $('.at-filter').value=annotationSpecies.id;$('.at-branch').value='';$('.at-search').value='';syncTaxonomyScope('');
  }
  function locate(){
    const el=table.querySelector('.at-selected');
    if(el)wrap.scrollTop=Math.max(0,el.offsetTop-wrap.clientHeight/2);
  }
  panel.addEventListener('click',e=>{
    const b=e.target.closest('button,[data-pick]');
    if(!b)return;
    if(b.dataset.step){page+=Number(b.dataset.step);render();wrap.scrollTop=0;return;}
    if(b.matches('.at-reset')){page=0;resetFilters();expanded.clear();layout.value='mixed';syncRowLayout(layout.value,'mixed');render();wrap.scrollTop=0;return;}
    if(b.dataset.lens){
      focus.provider=b.closest('tr').dataset.provider;
      focus.cat=b.dataset.lens;
      if(!relevant(t,f))t=choices.find(q=>relevant(q,f))||t;
      if(picker.open)picker.close();
      render();return;
    }
    if(b.dataset.expandOrganisms){toggleRow(expanded,b.dataset.expandOrganisms);render();table.querySelector(`[data-expand-organisms="${CSS.escape(b.dataset.expandOrganisms)}"]`)?.focus({preventScroll:true});return;}
    if(b.dataset.pick){
      t=+b.dataset.pick;f=b.dataset.plot||f;
      if(!rows.some(r=>r.ids.includes(t))){resetFilters();}
      current='';render(t);locate();
    }else if(b.dataset.feature||b.dataset.role){
      current=b.closest('tr').dataset.atRow;choices=rows.find(r=>r.id===current).ids;
      f=b.dataset.feature||f;
      const match=choices.filter(q=>b.dataset.role?records[q].selected&&records[q].role===b.dataset.role:relevant(q,f));
      t=match.includes(t)?t:match[0]||choices.find(q=>evidence(q,f).length)||choices[0];
      inspect();
    }else return;
    info.scrollTop=0;
    if(b.dataset.plot||info.getBoundingClientRect().top>innerHeight-110)info.scrollIntoView({block:'nearest'});
  });
  panel.addEventListener('change',e=>{
    if(e.target.matches('.at-species,.at-feature')){t=+$('.at-species').value;f=$('.at-feature').value;inspect();}
    if(e.target===layout)syncRowLayout(layout.value,'mixed');
    if(e.target.matches('.at-branch'))syncTaxonomyScope(e.target.value);
    if(e.target.matches('.at-controls select')){page=0;render();wrap.scrollTop=0;}
  });
  let delay;
  $('.at-search').oninput=()=>{clearTimeout(delay);delay=setTimeout(()=>{page=0;render();wrap.scrollTop=0;},120);};
  layout.value=state.taxonDetail;
  $('.at-filter').value=initialScope(params,params.has('species')?records[t]:null);
  restoreTaxonomyScope($('.at-branch'),params.get('branch')||'',a.taxonomy);
  if(params.has('provider')&&a.providers[params.get('provider')])focus.provider=params.get('provider');
  render(params.has('species')?t:0);if(params.has('species'))locate();
  loadAnnotationDistances().then(d=>{if(d&&panel.isConnected){ages=d;
    $('[data-local-distance]').innerHTML='<a href="data/support/local/timetree/annotation-holdouts.html">Coverage by divergence ↗</a>';
    if(rows.length)inspect();}});
}
