"use strict";

const annotationAtlas=JSON.parse(document.getElementById('annotation-evidence').textContent);
for(const species of Object.values(annotationAtlas.species))
  for(const items of Object.values(species.features))for(const e of items)
    Object.assign(e,annotationAtlas.releases[e.release]);
const classRegistry=annotationAtlas.registry;
const classById=Object.fromEntries(classRegistry.classes.map(c=>[c.id,c]));
const className=id=>classById[id].display_name;
const annotationRecords=Object.fromEntries(Object.values(annotationAtlas.species).map(s=>[s.tax,s]));

function featureHeaders(columns,esc){
  const groups=Object.entries(classRegistry.parents).map(([id,label])=>{
    const count=columns.filter(c=>c.parent_id===id).length;
    return count?`<th colspan="${count}" scope="colgroup" data-group="${id}">${esc(label)}</th>`:'';
  }).join('');
  const headers=columns.map(c=>`<th scope="col" data-col="${c.id}" data-group="${c.parent_id}" title="${esc(c.definition)}">${esc(c.display_name)}</th>`).join('');
  return `<thead><tr>${indexCorner().replaceAll('__ROWSPAN__','2')}${groups}</tr><tr>${headers}</tr></thead>`;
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
      script.onload=()=>resolve(window.annotationAges);
      script.onerror=()=>resolve(null);
      document.head.append(script);
    }):Promise.resolve(null);
  }
  return annotationDistancesReady;
}

function renderAnnotations(root,{db,esc}){
  const a=annotationAtlas,index=db.coverage.projectIndex,units=Object.fromEntries(index.units.map(u=>[u.id,u]));
  const records=annotationRecords;
  const all=index.rows.flatMap(r=>r.ids),expanded=new Set(),params=new URLSearchParams(location.hash.slice(1));
  const focal=t=>records[t].owner===t;
  const cases=all.filter(focal),active=cases.filter(t=>records[t].role==='OD'&&records[t].active);
  const fields=a.features,meta=t=>index.species[t],name=t=>meta(t).label;
  const evidence=(t,f)=>records[t].features[f]||[];
  const focus={provider:'',cat:'T123'};
  let pickOther=false,reachMode='T1',evalMode='T12',menuRows=[];
  const includes=inTier;
  const matches=e=>(!focus.provider||e.provider===focus.provider)&&includes(e,focus.cat);
  const has=(t,f,mode)=>evidence(t,f).some(e=>includes(e,mode));
  const relevant=(t,f)=>evidence(t,f).some(matches);
  const sourceTitle=()=>[focus.provider||'All providers',tierName(focus.cat)].join(' · ');
  const links=(t,f)=>records[t].near?.[f]||[];
  const num=n=>n.toLocaleString('en-US',{maximumFractionDigits:2});
  const count=(xs,p)=>xs.filter(p).length;
  const option=(v,l)=>`<option value="${esc(v)}">${esc(l)}</option>`;
  const external=(u,l)=>`<a target="_blank" rel="noopener" href="${esc(u)}">${esc(l)}</a>`;
  const jump=t=>`<button class="at-link" data-pick="${t}">${esc(name(t))}</button>`;
  const unit=t=>units['unit-'+meta(t).unit]||units[meta(t).unit];
  const status=t=>{
    const s=records[t];
    if(!s.role)return s.genome?'Retained candidate':s.placed?'Outside genome pool':'Unplaced';
    return s.role+(focal(t)?s.role==='OD'&&!s.active?' · distance only':' · focal':' · relative');
  };
  const supported=(t,f,x)=>evidence(t,f).some(e=>inTier(e,evalMode)&&e.through?.[1]>=100&&e.through?.[2]>=10);
  const requested=(params.get('element')||'cds').toLowerCase();
  let t=Number(params.get('species'))||10090,f=fields.includes(requested)?requested:requested==='utr'?'5utr':requested==='ncrna'?'lncrna':'cds';
  if(!records[t])t=10090;
  let ages=null,rows=[],choices=[t],current='';
  root.innerHTML=`<section class="atlas">
    <header class="at-title"><h2>Species &amp; annotation coverage</h2><span>${num(all.length)} reviewed · ${num(a.screen)} genome species screened</span></header>
    <div class="at-controls">
      <label>Row layout<select class="at-view counted" aria-describedby="at-row-note">${matrixViews.map(v=>option(v.id,v.label)).join('')}</select></label>
      <div class="scope-control"><label for="scope-native">Species included</label><select id="scope-native" class="at-filter counted" aria-describedby="species-note">${speciesScopes.map(v=>option(v.id,v.label)).join('')}</select></div>
      <label>Branch<select class="at-branch">${option('','All branches')+Object.entries(index.branches).map(([id,path])=>option(id,path.slice(path[0]==='Eukaryotes'?1:0).join(' › '))).join('')+option('viruses','Viruses')}</select></label>
      <label>Find<input type="search" class="at-search" placeholder="Species, taxon or ID"></label><button class="secondary at-reset">Reset</button>
    </div>
    <div class="matrix-notes" aria-live="polite"></div>
    <div class="source-strip">
      <button type="button" class="source-open" aria-haspopup="dialog"></button>
      <button type="button" class="source-clear" hidden>Clear</button>
      <div class="source-legend">${a.tiers.map(v=>`<span data-swatch="T${v.id}" title="${esc(v.definition)}">T${v.id} · ${esc(v.name)}</span>`).join('')}<span data-swatch="Open">? · Unresolved</span></div>
    </div>
    <div class="at-scope" aria-live="polite"></div>
    <details class="tier-help"><summary>Tier definitions &amp; examples</summary>${tierDefinitions(esc)}<a href="#view=sources&sourceView=providers">Browse provider rules &amp; releases ↗</a></details>
    <dialog class="source-picker" aria-label="Highlight annotation sources">
      <header><b>Highlight a source</b><button class="source-close" type="button" aria-label="Close">×</button></header>
      <p>Choose a count to highlight that provider and tier. 1+2 and 1–3 include multiple tiers. ? means unresolved. Each number counts distinct species in the current filters across all features. Columns and providers overlap.</p>
      <input type="search" placeholder="Find a provider" aria-label="Find a provider">
      <div class="source-options"></div>
    </dialog>
    <div class="at-layout"><div class="at-main"><div class="project-trail"></div>
      <div class="at-scroll" tabindex="0" role="region" aria-label="Annotation matrix"><table class="at-matrix feature-grid"></table></div>
      <div class="at-caption" role="status"></div></div>
      <aside class="at-info" aria-label="Species and feature details"></aside>
    </div>
    <details class="at-reach"><summary>Holdout coverage &amp; distance matching <span>${cases.length/2} ID · ${active.length} buffered OD · ${cases.length/2-active.length} distance-only OD</span></summary><div></div></details>
    <details class="at-policy"><summary>Selection rules &amp; sources</summary>
    <p>Each of ${cases.length/2} exclusive units has a development species (ID) and a final-only species (OD). Exclude both and their reserved relatives from gLM and annotation-head training. Keep OD relatives sealed too. OD normally excludes splits younger than 10 million years. Three units use 5. Distance-only cases have no extra genome inside the radius. ID buffers improve the match where affordable.</p>
    <p>Reserve ${num(count(all,q=>records[q].owner))} species in total. Distances are <a href="https://timetree.org/">TimeTree 5</a> common-ancestor ages. The pool contains ${num(a.dated)} dated genome candidates before exclusions. The genome comparison approximates pretraining exposure. Feature gaps use the ${num(a.labelPool)} retained, dated genomes in the detailed inventory and compare the same class, under independent evaluation and head-training thresholds. Training candidates in feature comparisons need a named reference and at least one counted positive window. A reported study can establish coverage without meeting that requirement. Unplaced genomes require separate clearance. A region is a distinct interval, including strand where supplied. Each complete window counts once per class if any base overlaps. ≥ marks a lower bound when sequence lengths are unavailable. One species may have evidence in several categories. Cross-species transfers are flagged only when documented. A missing flag leaves provenance unknown. Missing labels give no evidence of neutrality.</p>
    <p><a href="data/support/site/species-reservations.tsv" download>Reserved species (TSV)</a> · <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/annotation-policy.md">Selection and evidence notes</a> · <a href="#view=plan">ID/OD planning</a> · <a href="taxonomy/">Taxonomy explorer</a></p></details>
  </section>`;
  const panel=root.querySelector('.atlas'),$=s=>panel.querySelector(s);
  const updatePicker=speciesPicker($('.scope-control'));
  const table=$('.at-matrix'),wrap=$('.at-scroll'),info=$('.at-info');
  const age=(id,field,x,n=0)=>ages?.[id]?.[field]?.[x.k]?.[n];
  const date=n=>n==null?'':` · ${num(n)} Myr`;
  const badge=(ids,role)=>{
    const picks=ids.filter(q=>focal(q)&&records[q].role===role);
    if(!picks.length)return '';
    const natural=count(picks,q=>role==='OD'&&!records[q].active);
    return `<button class="at-badge ${role}" data-role="${role}" title="${esc(picks.map(q=>name(q)+' · '+status(q)).join(', '))}">${role}${picks.length>1?' '+picks.length:''}${natural?'*':''}</button>`;
  };
  table.style.setProperty('--rail-width',indexRailWidth+'px');
  function mark(){
    table.querySelectorAll('.at-selected').forEach(b=>b.classList.remove('at-selected'));
    table.querySelector(`[data-at-row="${CSS.escape(current)}"] [data-feature="${f}"]`)?.classList.add('at-selected');
  }
  function render(){
    const filter=$('.at-filter').value,b=$('.at-branch').value,txt=$('.at-search').value.trim().toLowerCase();
    const scope=all.filter(q=>{
      const v=meta(q);
      return (!b||unit(q).branch===b)&&(!txt||[q,v.key,v.label,v.name,v.alias,unit(q).trail.join(' ')].join(' ').toLowerCase().includes(txt));
    }).map(q=>records[q]);
    const sets=Object.fromEntries(speciesScopes.map(o=>[o.id,scope.filter(o.match)]));
    const speciesNote=updatePicker(sets);
    const ids=sets[filter].map(s=>s.tax),visible=new Set(ids),view=$('.at-view').value;
    const counts={};
    for(const {id} of matrixViews){
      if(id==='allSpecies'&&view!==id){counts[id]=ids.length;continue;}
      const projected=projectRows(index,id,expanded,visible).filter(r=>r.ids.length);
      counts[id]=projected.length;
      if(id===view)rows=projected;
    }
    countOptions($('.at-view'),matrixViews,counts,'rows');
    matrixNotes($('.matrix-notes'),[
      ['Rows',rowNote(view,rows),'at-row-note'],['Species',speciesNote,'species-note'],
      ['Columns',fields.length+' functional classes.']
    ]);
    menuRows=sourceBreakdown(ids,q=>Object.values(records[q].features).flat());
    const focused=!!focus.provider||focus.cat!=='T123';
    const total=menuRows.find(([p])=>p===focus.provider)?.[1][focus.cat]||0;
    $('.source-open').textContent=(focused?sourceTitle():'All providers · T1–3')+' · '+num(total)+' species ▾';
    $('.source-clear').hidden=!focused;
    $('.at-scope').innerHTML='<b>Each number counts distinct species</b> '+(focused?'matching the highlight. The denominator counts the same tiers across all providers.':'with T1–3 evidence.')+' The strip shows each species once at its strongest matching tier. The corner dot opens T4 and unresolved reasons.';
    const entries=coverageIndexLayout(rows);
    table.innerHTML=`<colgroup><col style="width:var(--rail-width)"><col style="width:96px"><col style="width:88px"><col style="width:204px">${fields.map(()=>'<col>').join('')}</colgroup>
      ${featureHeaders(fields.map(x=>classById[x]),esc)}
      <tbody>${entries.map(entry=>{
        const r=entry.row,ids=r.ids;
        const tags=badge(ids,'ID')+badge(ids,'OD');
        return `<tr data-at-row="${esc(r.id)}">${matrixIndex(entry,{esc,count:tags?'<span class="at-tags">'+tags+'</span>':''})}${fields.map(x=>{
          const bins={T1:0,T2:0,T3:0,T4:0,Open:0};
          let other=0,total=0,n=0;
          for(const q of ids){
            const entries=evidence(q,x);
            if(entries.some(e=>inTier(e,focus.cat)))total++;
            const best=entries.find(matches);
            if(best){bins[best.cat]++;n++;}
            if(entries.some(e=>inTier(e,'Outside')&&(!focus.provider||focus.provider===e.provider)))other++;
          }
          const excluded=['T4','Open'].includes(focus.cat);
          const label=r.label+' · '+className(x);
          const parts=Object.entries(bins).filter(v=>v[1]);
          const desc=label+' · '+sourceTitle()+' · '+n+' of '+ids.length+' species · strongest matching tier '+parts.map(([k,v])=>tierName(k)+' '+v).join(', ');
          const why=label+' · '+other+' species with T4 or unresolved evidence. Show reasons.';
          const bar=n?'<span class="source-bar" aria-hidden="true">'+parts.map(([k,v])=>'<span data-swatch="'+k+'" style="flex:'+v+'"></span>').join('')+'</span>':'';
          return `<td data-group="${classById[x].parent_id}"><button class="at-value" data-feature="${x}" title="${esc(desc)}" aria-label="${esc(desc)}" style="--tint:${n?0.06+0.19*n/ids.length:0}">${n||(focused&&total?0:'–')}${focused&&total?'<small>/'+total+'</small>':''}${bar}</button>${other&&!excluded?`<button class="at-other" data-excluded="${x}" aria-label="${esc(why)}" title="${esc(why)}"></button>`:''}</td>`;
        }).join('')}</tr>`;
      }).join('')}</tbody>`;
    bindMatrixPaths(table,$('.project-trail'));
    $('.at-caption').textContent=`${num(ids.length)} species shown · Tint shows the fraction of species counted in the row. A dash means no matching label. * Includes distance-only OD.`;
    if(!ids.length){info.textContent='No matching species. Change the filter or reset.';return;}
    if(!ids.includes(t))t=ids[0];
    const row=rows.find(r=>r.id===current&&r.ids.includes(t))||rows.find(r=>r.ids.includes(t));
    choices=row.ids;current=row.id;
    inspect();
  }
  function comparison(x,field){
    const donor=(id,n)=>id?jump(id)+date(age(t,field,x,n)):'None documented';
    const label=field==='Genome'?'Nearest retained genome':'Nearest '+tierName(x.k)+' training label';
    if(field!=='Genome')x={...x,...x.peers?.[evalMode]};
    const before=x.before&&records[records[t].owner].radius;
    const dev=x.id&&links(x.id,field).find(v=>v.k===x.k);
    const match=dev?(x.matched?(field==='Genome'?'similar gap':x.genomeMatched?'both gaps similar':'feature gap similar, genome gap differs'):'gap differs'):'';
    return `<div class="at-pair"><b>${label}</b><div>${donor(x.donor,0)}${x.widened?' <em>gap widened by buffer</em>':''}${x.closer?' <em>closer with T2</em>':''}</div>
      ${records[t].role==='OD'?(dev?`<small>ID ${jump(x.id)}${date(age(x.id,field,dev))} · ${match}${unit(t)!==unit(x.id)?' · different unit':''}</small>`:'<small>No ID comparison for this gap</small>'):''}
      <details><summary>Alternative training pools</summary>
        ${before?`<small>Restore this buffer · ${donor(x.before,1)}</small>`:''}
        <small>Retained evaluation species only · ${donor(x.reference,2)}</small></details></div>`;
  }
  function inspect(){
    const s=records[t],d=a.decisions[s.unit],own=records[s.owner],sources=evidence(t,f);
    const n=meta(t),at=unit(t),role=s.role;
    const which=role?focal(t)?(s.radius?`${s.radius} Myr radius · ${s.buffer.length} relatives${s.buffer.length?`<details><summary>Reserved with this species</summary>${s.buffer.map(jump).join(' · ')}</details>`:''}`:'Species only'):'Reserved with '+jump(s.owner)+' · '+own.radius+' Myr radius':s.placed?'Outside the reserved set':'No comparable TimeTree placement';
    const breakdown=sourceBreakdown(choices,q=>evidence(q,f));
    const totals=breakdown[0]?.[1];
    const problem=pickOther||['T4','Open'].includes(focus.cat);
    const filtered=e=>!focus.provider||focus.provider===e.provider;
    const reasonCounts=new Map();
    if(problem)for(const q of choices){
      const reasons=new Set(evidence(q,f).filter(e=>inTier(e,'Outside')&&filtered(e)).flatMap(e=>Object.keys(e.why)));
      for(const key of reasons){
        if(!reasonCounts.has(key))reasonCounts.set(key,[]);
        reasonCounts.get(key).push(q);
      }
    }
    const excluded=sources.filter(e=>inTier(e,'Outside'));
    const visible=sources.filter(e=>inTier(e,'T123'));
    const cards=items=>items.sort((a,b)=>Number(filtered(b)&&includes(b,problem&&pickOther?'Outside':focus.cat))-Number(filtered(a)&&includes(a,problem&&pickOther?'Outside':focus.cat))).map(e=>evidenceCard(e,esc)).join('');
    const other=excluded.length?`<details class="excluded-list" ${problem||!visible.length?'open':''}><summary>T4 &amp; unresolved · ${excluded.length} assessments</summary>${cards(excluded)}</details>`:'';
    const group=rows.find(row=>row.id===current);
    info.innerHTML=`<div class="source-detail">
      <section class="group-sources"><h3>${esc(group?.label||name(t))} · ${className(f)}</h3>
        ${totals?`<p><b>${num(totals.T123)} of ${num(choices.length)}</b> species with T1–3 evidence · ${num(totals.T4)} with exclusions · ${num(totals.Open)} unresolved.</p>
        ${problem&&reasonCounts.size?`<div class="source-problems"><b>Why these records are withheld</b>${[...reasonCounts].map(([reason,qs])=>`<details><summary>${a.rules[reason][2]?'T4':'Unresolved'} · ${num(qs.length)} species · ${esc(a.rules[reason][0])}</summary>${qs.map(jump).join(' · ')}</details>`).join('')}</div>`:''}
        ${sourceTable(breakdown,esc,focus)}<small>Select a count to highlight its source. Species can appear in several columns or providers. 1–3 and 1+2 are unions. ? means unresolved.</small>`:'<p>No evidence in this row.</p>'}
      </section>
      <section class="species-sources"><div class="at-pick"><select aria-label="Species in selected row" class="at-species">${choices.map(q=>option(q,name(q)+(records[q].role?' · '+status(q):'')+(relevant(q,f)?' ✓':''))).join('')}</select><select aria-label="Feature" class="at-feature">${fields.map(x=>option(x,className(x))).join('')}</select></div>
      <small>${esc(at.trail.join(' › '))}</small>
      <h3>${esc(n.name)} <a href="#view=annotations&species=${t}&element=${f}" aria-label="Link to this species and feature">↗</a></h3>
      <small>${external('https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+t,'NCBI '+t)}${s.tasks?' · '+num(s.tasks)+' published tasks':''}</small>
      <p><b>${status(t)}</b> · ${which}</p>
      ${role?links(t,'Genome').map(x=>comparison(x,'Genome')).join(''):''}
      <h4>${className(f)} evidence</h4><small>${esc(classById[f].definition)}</small>
      <small>${role?'Held out of both training stages.':!s.genome?'Outside the screened DNA pool.':sources.some(e=>e.cat==='T1'&&e.t>0&&e.assembly)?'Candidate for DNA sampling and T1 head labels.':'DNA sampling candidate. No counted T1 windows for this feature.'} Training membership is undecided.</small>
      ${(s.cross?.[f]||[]).map(v=>`<details><summary>Combined windows · ${esc(v.assembly)}</summary>
        <small>${v.releases.map(id=>esc(a.releases[id].provider)).join(', ')} · exact reference and lengths. Shared windows count once. Tiers stay unchanged.</small>
        ${Object.entries(v.through).map(([n,x])=>`<small>Through T${n} · ${num(x[1])} windows</small>`).join('')}</details>`).join('')}
      ${problem?other:''}
      ${visible.length?cards(visible):'<p>No usable labels recorded.</p>'}
      ${problem?'':other}
      <small>Releases and reasons can overlap. Window counts stay on one reference. Transfer is shown only when documented.</small>
      ${links(t,f).length?'<h4>Nearest training candidates</h4><small>ID comparisons use '+tierName(evalMode)+' evaluation labels.</small>'+links(t,f).filter(v=>v.k!=='T123').map(x=>comparison(x,f)).join(''):''}
      <details class="at-context"><summary>Reference &amp; unit choices</summary>
      ${s.acc?`<p>${esc(s.acc)} · ${esc(s.level||'')} · ${esc(s.annotation||s.build||'')}</p>`:''}
      ${s.catalogues?'<p>Also indexed by '+[s.catalogues.includes('E')?'Ensembl':'',s.catalogues.includes('P')?'Phytozome':''].filter(Boolean).join(' and ')+'.</p>':''}
      ${d?`<p>ID ${jump(d.ID)} · OD ${jump(d.OD)}</p><p>${num(d.screen)} screened genome species · ${num(d.dated)} dated candidates · ${num(d.coding)} retained with coding evidence in this unit.</p>`:'<p>Viral references are outside the cellular species policy.</p>'}</details>
      <small>${ages?'Distances in millions of years (Myr).':'Exact ages are available in the local edition under TimeTree’s reuse terms.'}</small></section></div>`;
    $('.at-species').value=t;$('.at-feature').value=f;
    mark();
  }
  function reach(){
    const cells=[cases.filter(t=>records[t].role==='ID'),active,cases.filter(t=>records[t].role==='OD'&&!records[t].active),all.filter(q=>records[q].role&&!focal(q))];
    const counts=fields.map(x=>{
      const pairs=q=>links(q,x).filter(v=>v.donor&&v.k===reachMode&&has(q,x,evalMode)).map(v=>({...v,...v.peers?.[evalMode]}));
      const stats=cells.map(ids=>{
        const support=ids.filter(q=>pairs(q).some(v=>supported(q,x,v)));
        const xs=support.flatMap(q=>pairs(q).filter(v=>supported(q,x,v)).map(v=>age(q,x,v))).filter(y=>y!=null);
        return `<td>${count(ids,q=>has(q,x,evalMode))} / ${count(ids,q=>pairs(q).length)} / ${support.length}${xs.length?'<small>'+num(Math.min(...xs))+'–'+num(Math.max(...xs))+' Myr</small>':''}</td>`;
      });
      const ready=count(active,q=>pairs(q).some(v=>v.matched&&v.genomeMatched&&supported(q,x,v)&&supported(v.id,x,v)));
      const same=count(active,q=>pairs(q).some(v=>v.matched&&v.genomeMatched&&unit(q)===unit(v.id)));
      const both=count(active,q=>pairs(q).some(v=>v.matched&&v.genomeMatched));
      const covered=cases.filter(q=>evidence(q,x).some(e=>inTier(e,evalMode)&&e.t>0));
      const closer=covered.filter(q=>links(q,x).some(v=>v.closer)).length;
      const gained=covered.filter(q=>!links(q,x).find(v=>v.k==='T1')?.donor&&links(q,x).find(v=>v.k==='T12')?.donor).length;
      return `<tr><th>${className(x)}</th>${stats.join('')}<td>${closer} closer · ${gained} new <small>of ${covered.length} focal</small></td><td>${both} <small>${same} same unit · ${ready} both supported</small></td></tr>`;
    });
    const selector=(label,cls,k)=>`<label>${label} <select class="${cls}">${['T1','T12'].map(m=>`<option value="${m}" ${k===m?'selected':''}>${tierName(m)}</option>`).join('')}</select></label>`;
    $('.at-reach>div').innerHTML=`<div class="tier-policies">${selector('Evaluation','eval-mode',evalMode)}${selector('Head training','reach-mode',reachMode)}</div><p>Whole panel, independent of filters. Each triplet counts species with matching evidence / a retained training candidate with counted labels / a candidate and spatial support in the held species. Support requires ≥100 complete positive 2,048 bp windows and ≥10 complete 131,072 bp blocks in one release at the evaluation threshold. Unknown spread does not qualify. These counts measure coverage. Accuracy and independent test size are unknown.</p>
      <div class="at-overflow"><table><thead><tr><th>Feature</th>${['ID','Buffered OD','Distance only','Relatives'].map((l,i)=>'<th>'+l+' ('+cells[i].length+')</th>').join('')}<th>Adding T2 to training</th><th>Both gaps similar</th></tr></thead><tbody>${counts.join('')}</tbody></table></div>
      <p>Adding T2 compares the two training pools for focal species with counted evaluation labels. “New” means no T1 donor existed. The last column counts buffered OD species with an ID control in the same broad lineage with counted evaluation labels. Both genome and feature gaps must differ by ≤5 Myr or a factor of ≤1.5. Same unit and spatial support on both sides are independent subsets. Controls can recur. ${ages?'Ranges span the supported subset.':'Numeric ranges and the distance plot are local only under the <a href="https://timetree.org/faqs">TimeTree reuse terms</a>.'}</p><div class="at-chart"></div>`;
    if(ages)chart();
  }
  function chart(){
    const stage=q=>records[q].role==='ID'?0:records[q].active?1:2;
    const pos=n=>125+630*Math.log1p(n)/Math.log1p(5000);
    const ticks=[0,5,10,25,50,100,250,500,1000,4000];
    $('.at-chart').innerHTML=`<p>Focal species by nearest training candidate with counted labels · logarithmic scale (Myr + 1). Each dot represents one focal species and feature. Hover for the species or select to inspect.</p>
      <div class="at-overflow"><svg viewBox="0 0 795 ${25+60*fields.length}" aria-label="TimeTree training distances by genomic feature">
      ${ticks.map(z=>`<text x="${pos(z)}" y="14" text-anchor="middle">${num(z)}</text><path d="M${pos(z)} 20v${60*fields.length}" stroke="#d9e2db"/>`).join('')}
      ${fields.map((x,i)=>{
        const y=34+60*i;
        return `<text x="5" y="${y+17}">${className(x)}</text>`+['ID','OD','OD*'].map((l,j)=>`<text x="81" y="${y+16*j+4}">${l}</text>`).join('')+
          cases.flatMap(q=>links(q,x).filter(v=>v.donor&&v.k===reachMode&&has(q,x,evalMode)).map(v=>`<circle data-pick="${q}" data-plot="${x}" cx="${pos(age(q,x,v))}" cy="${y+16*stage(q)+q%7-3}" r="3" fill="${['#167465','#b45022','#7253a6'][stage(q)]}"><title>${esc(name(q)+' · '+v.k+' → '+name(v.donor))}${date(age(q,x,v))}</title></circle>`)).join('');
      }).join('')}</svg></div>`;
  }
  const picker=$('.source-picker');
  function options(){
    const query=picker.querySelector('input').value.trim().toLowerCase();
    const list=menuRows.filter(([p])=>!p||p.toLowerCase().includes(query));
    $('.source-options').innerHTML=list.length?sourceTable(list,esc,focus)+(list.length===1&&query?'<p>No matching providers.</p>':''):'<p>No evidence for these species.</p>';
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
  function clearFocus(){focus.provider='';focus.cat='T123';pickOther=false;}
  $('.source-clear').onclick=()=>{clearFocus();render();};
  function resetFilters(){
    clearFocus();
    $('.at-filter').value='all';$('.at-branch').value='';$('.at-search').value='';
  }
  function locate(){
    const el=table.querySelector('.at-selected');
    if(el)wrap.scrollTop=Math.max(0,el.offsetTop-wrap.clientHeight/2);
  }
  panel.addEventListener('click',e=>{
    const b=e.target.closest('button,[data-pick]');
    if(!b)return;
    if(b.matches('.at-reset')){resetFilters();expanded.clear();$('.at-view').value='clade';render();wrap.scrollTop=0;return;}
    if(b.dataset.lens){
      focus.provider=b.closest('tr').dataset.provider;
      focus.cat=b.dataset.lens;
      pickOther=false;
      if(!relevant(t,f))t=choices.find(q=>relevant(q,f))||t;
      if(picker.open)picker.close();
      render();return;
    }
    if(b.dataset.expandOrganisms){toggleRow(expanded,b.dataset.expandOrganisms);render();table.querySelector(`[data-expand-organisms="${CSS.escape(b.dataset.expandOrganisms)}"]`)?.focus({preventScroll:true});return;}
    if(b.dataset.pick){
      t=+b.dataset.pick;f=b.dataset.plot||f;
      if(!rows.some(r=>r.ids.includes(t)))resetFilters();
      current='';render();locate();
    }else if(b.dataset.feature||b.dataset.excluded||b.dataset.role){
      current=b.closest('tr').dataset.atRow;choices=rows.find(r=>r.id===current).ids;
      f=b.dataset.feature||b.dataset.excluded||f;
      pickOther=!!b.dataset.excluded;
      const selected=q=>pickOther?evidence(q,f).some(e=>inTier(e,'Outside')&&(!focus.provider||e.provider===focus.provider)):relevant(q,f);
      const match=choices.filter(q=>b.dataset.role?focal(q)&&records[q].role===b.dataset.role:selected(q));
      t=match.includes(t)?t:match[0]||choices.find(q=>evidence(q,f).length)||choices[0];
      inspect();
    }else return;
    info.scrollTop=0;
    if(b.dataset.plot||info.getBoundingClientRect().top>innerHeight-110)info.scrollIntoView({block:'nearest'});
  });
  panel.addEventListener('change',e=>{
    if(e.target.matches('.eval-mode')){evalMode=e.target.value;reach();if(rows.length)inspect();}
    if(e.target.matches('.reach-mode')){reachMode=e.target.value;reach();}
    if(e.target.matches('.at-species,.at-feature')){t=+$('.at-species').value;f=$('.at-feature').value;inspect();}
    if(e.target.matches('.at-controls select')){render();wrap.scrollTop=0;}
  });
  $('.at-search').oninput=()=>{render();wrap.scrollTop=0;};
  render();reach();if(params.has('species'))locate();
  loadAnnotationDistances().then(d=>{if(d&&panel.isConnected){ages=d;reach();if(rows.length)inspect();}});
}
