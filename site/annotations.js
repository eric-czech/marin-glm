"use strict";

const annotationAtlas = JSON.parse(document.getElementById('annotation-evidence').textContent);
let annotationDistancesReady;
function loadAnnotationDistances(){
  if (!annotationDistancesReady) {
    const local = location.protocol === 'file:' || ['localhost','127.0.0.1','[::1]'].includes(location.hostname);
    annotationDistancesReady = local ? new Promise(resolve => {
      const script = document.createElement('script');
      script.src = 'research/artifacts/annotation-atlas-distances.js';
      script.onload = () => resolve(window.annotationAtlasDistances);
      script.onerror = () => resolve(null);
      document.head.append(script);
    }) : Promise.resolve(null);
  }
  return annotationDistancesReady;
}

async function renderAnnotations(root,{esc}){
  const {features,groups,rows,species} = annotationAtlas;
  const named = groups.filter(g => g.refs.length);
  const empty = groups.filter(g => !g.refs.length);
  const label = g => g.path || g.division.split(' / ').pop();
  const number = v => v.toLocaleString('en-US');
  const age = x => x < 0.1 ? '<0.1' : x.toFixed(1);
  const unit = x => esc(age(x))+' Myr';
  const option = (value,name,sel) => `<option value="${esc(value)}"${sel===value?' selected':''}>${esc(name)}</option>`;
  let group=named[0], who=group.roles[0], feature='CDS', sub='', local=null;
  root.innerHTML = `<section class="atlas"><header class="at-title"><h2>Annotation coverage and species holdouts</h2><span>${named.length} named groups · ${named.reduce((s,g)=>s+g.refs.length,0)} matrix species</span></header>
    <div class="at-frame"><div class="at-matrix-scroll" role="region" aria-label="Annotation coverage by clade" tabindex="0"><table class="at-grid"><thead></thead><tbody></tbody></table></div>
    <div class="at-legend"><span><i class="at-swatch"></i> Species with native feature evidence · superscript + additional species with limited evidence</span><span class="at-key"></span></div>
    <section class="at-inspect" aria-label="Selected group and evidence"><div class="at-picks"></div><div class="at-info" aria-live="polite"></div></section></div>
    <details class="at-scope"><summary>Scope and source notes</summary><div></div></details></section>`;
  const panel=root.querySelector('.atlas'),head=panel.querySelector('thead'),body=panel.querySelector('tbody'),picks=panel.querySelector('.at-picks'),info=panel.querySelector('.at-info');
  const groupIndex=g=>groups.indexOf(g);
  function track(g) {
    if (!g.roles.length) return '<span class="at-open">Open</span>';
    const candidates = g.roles.slice().sort((a,b)=>species[a].role.localeCompare(species[b].role));
    if (!local) return candidates.map(n=>{
      const role = species[n].role;
      const short = n.replace(/^(\w)\w+ /, '$1. ');
      return `<button type="button" class="at-candidate" data-group="${groupIndex(g)}" data-species="${esc(n)}" title="${esc(n)}" aria-label="${role} · ${esc(n)}" aria-pressed="${who===n}"><b class="at-${role.toLowerCase()}">${role}</b> <i>${esc(short)}</i></button>`;
    }).join('');
    return candidates.map(n=>{
      const role=species[n].role, match=local.species[n]?.near[feature];
      if(!match) return `<span class="at-line no-age" title="${esc(n)} · no comparable training labels located">—</span>`;
      const [donor,d]=match,pos=Math.min(100,100*d/25);
      const title=`${role} · ${n} → ${donor}, ${age(d)} Myr · ${match[2]}`;
      return `<span class="at-line" title="${esc(title)}" aria-label="${esc(title)}"><i style="left:${pos}%" class="at-mark at-${role.toLowerCase()}">${role==='ID'?'●':'◆'}</i><small>${esc(age(d))}</small></span>`;
    }).join('');
  }
  function matrix(){
    const comparison = local ? `${esc(feature)} gap · Myr <small>0 <span>25+</span></small>` : 'Proposed holdouts';
    head.innerHTML=`<tr><th scope="col">Clade / group</th><th scope="col" title="Distinct species named in the Evaluations matrix">Refs</th>${features.map(f=>`<th scope="col"><button type="button" data-feature="${f}" aria-pressed="${feature===f}" title="Inspect ${f} evidence">${f}</button></th>`).join('')}<th scope="col" class="at-dist-head">${comparison}</th></tr>`;
    body.innerHTML=named.map(g=>`<tr class="${g===group?'at-active':''}"><th scope="row"><button type="button" data-group="${groupIndex(g)}" aria-pressed="${group===g}">${esc(label(g))}</button></th><td>${g.refs.length}</td>${g.counts.map((c,i)=>`<td><button type="button" class="at-heat ${feature===features[i]?'at-col':''}" data-group="${groupIndex(g)}" data-feature="${features[i]}" style="--shade:${Math.round(8+80*c/g.refs.length)}%" aria-label="${esc(label(g))}, ${features[i]}, ${c} of ${g.refs.length} matrix species with native evidence">${c}${g.secondary[i]?'<sup title="Additional species with fragment or prediction evidence">+'+g.secondary[i]+'</sup>':''}</button></td>`).join('')}<td class="at-track">${track(g)}</td></tr>`).join('');
  }
  function selectable(){
    const focal=sub?rows[sub].roles:group.roles;
    const buffer=focal.flatMap(n=>local?.species[n]?.buffer||[]);
    const leads=group.leads.filter(n=>!sub||species[n].row===sub);
    return [...focal,...(sub?rows[sub].refs:group.refs),...buffer,...leads];
  }
  function resetSpecies(){
    const names=selectable();
    if(!names.includes(who))who=names[0]||'';
  }
  function inspect(){
    const options=selectable();
    const names=[...new Set(options)];
    picks.innerHTML=`<strong>${esc(label(group))}</strong>
      <label>Lineage <select data-pick="lineage">${option('','All matrix rows',sub)}${group.rows.map(r=>option(r,rows[r].name,sub)).join('')}</select></label>
      <label>Species <select data-pick="species" ${names.length?'':'disabled'}>${names.length?names.map(n=>option(n,(species[n].role?species[n].role+' · ':local?.species[n]?.owners?.length?'Buffer · ':'')+n,who)).join(''):'<option>Unidentified</option>'}</select></label>
      <label>Feature <select data-pick="feature">${features.map(f=>option(f,f,feature)).join('')}</select></label>`;
    if(!who){info.innerHTML='<p>This matrix row supplies no identified species for a holdout.</p>';return;}
    const s=species[who],ds=local?.species[who],ev=s.features[feature]||[],links=(s.acc?`<a href="https://www.ncbi.nlm.nih.gov/datasets/genome/${esc(s.acc)}/">${esc(s.acc)}</a> · ${esc(s.level)} assembly`:esc(s.build||''));
    function gap(d,focal){
      if(!d)return 'No comparable donor located';
      const e=species[d[0]]?.features[feature]?.find(x=>x.k===d[2]&&x.s==='native');
      return `${unit(d[1])} · <i>${esc(d[0])}</i>${d[2]?' · '+esc(d[2]):''}${focal&&e?' · <a href="'+esc(e.u)+'">donor evidence</a>':''}`;
    }
    const rowNote=sub&&rows[sub].note?rows[sub].note:group.note;
    const recent=ds?.buffer||[], owner=ds?.owners||[];
    const status=s.role?`${s.role} focal species`:owner.length?'OD buffer species':s.ref?'Matrix reference':'Additional candidate';
    const evo=ds?`<div class="at-neighbors"><div><small>Closest genome</small>${gap(ds.near.genome,false)}</div><div><small>Closest comparable ${esc(feature)} labels</small>${gap(ds.near[feature],true)}</div><div><small>Using matrix donors only</small>${gap(ds.matrix[feature],false)}</div></div>`:'';
    const alt=sub&&local?.species['@'+sub];
    const reasons=sub&&local?.species['?'+sub];
    const heldNames=[...new Set(group.roles.flatMap(n=>[n,...(local?.species[n]?.buffer||[])]))];
    const comparable=heldNames.flatMap(n=>{
      const match=local?.species[n]?.near[feature];
      return match && match[1]<=25 ? [[n,match[1]]] : [];
    }).sort((a,b)=>a[1]-b[1]);
    const reach=local&&heldNames.length?`<details><summary>${esc(feature)} coverage among reserved species</summary><p>${comparable.length} of ${heldNames.length} focal and buffer species have comparable ${esc(feature)} labels within 25 Myr. ${comparable.length?'Observed range '+unit(comparable[0][1])+' to '+unit(comparable.at(-1)[1])+'.':''} Each species supplies one distance to its nearest eligible donor. Select a buffer species to inspect its labels.</p></details>`:'';

    info.innerHTML=`<p class="at-note">${esc(rowNote)}</p><p><b>${esc(status)}</b> · <i>${esc(who)}</i> ${links?' · '+links:''}${s.ref?' · '+s.tasks+' associated catalogue tasks':''}</p>
      ${evo}${local&&!s.role&&!owner.length?'<small>Reference distances show the effect of also holding this species out.</small>':''}
      <details><summary>${esc(feature)} evidence · ${ev.length} source record${ev.length===1?'':'s'}</summary>${ev.length?ev.map(e=>`<p><b>${e.n!=null?number(e.n)+' '+esc(e.unit):'Documented release'}</b> · ${esc(e.m)} ${e.s==='native'?'':' · <em>'+esc(e.s)+'</em>'}${e.t?' · '+number(e.t)+' occupied 2 kb tiles':''}${e.b?' · '+number(e.b)+' occupied 128 kb blocks':''}${e.full!=null?' ('+number(e.full)+' full-length)':''} · <a href="${esc(e.u)}">Source</a></p>`).join(''):'<p>No qualifying release was located in the sources screened.</p>'}
      ${feature==='CDS'&&s.carbon?`<p>Carbon-A includes ${esc(s.carbon)} · predicted coding sequence, possibly partial. <a href="https://huggingface.co/spaces/HuggingFaceBio/carbon-a-database-explorer/blob/main/data/coverage.json">Accession inventory</a></p>`:''}</details>
      ${reach}${recent.length?`<details><summary>${recent.length} additional species reserved within ${ds.radius} Myr</summary><p>${recent.map(esc).join(', ')}</p></details>`:''}
      ${owner.length?`<p>Reserved with ${owner.map(esc).join(', ')}.</p>`:''}
      ${reasons&&Object.keys(reasons).length?`<details><summary>Open split roles in this lineage</summary>${Object.entries(reasons).map(([r,reason])=>`<p>${r} · ${esc(reason)}</p>`).join('')}</details>`:''}
      ${alt&&Object.keys(alt).length?`<details><summary>Other candidates in this matrix row</summary>${Object.entries(alt).map(([role,[n,k,d,c]])=>`<p>${role} · <i>${esc(n)}</i> · coding donor <i>${esc(k)}</i> at ${unit(d)} · ${c} additional exclusions. Independently screened alternative.</p>`).join('')}</details>`:''}`;
  }
  function draw(){matrix();inspect();}
  function chooseCell(e){
    const btn=e.target.closest('button');if(!btn)return;
    if(btn.dataset.group!==undefined){const next=groups[Number(btn.dataset.group)];if(next!==group){group=next;sub='';who=group.roles[0]||group.refs[0];}}
    if(btn.dataset.species){
      who = btn.dataset.species;
      sub = '';
      draw();
      body.querySelector(`[data-species="${CSS.escape(who)}"]`)?.focus({preventScroll:true});
      return;
    }
    if(btn.dataset.feature){
      feature=btn.dataset.feature;
      if(btn.dataset.group!==undefined && !species[who]?.features[feature]?.some(e=>e.s==='native')){
        const eligible=[...group.roles,...group.refs].find(n=>species[n]?.features[feature]?.some(e=>e.s==='native'));
        if(eligible){who=eligible;sub='';}
      }
    }
    const target=btn.dataset;draw();
    const selector=target.group!==undefined?`button[data-group="${target.group}"]${target.feature?'[data-feature="'+target.feature+'"]':':not([data-feature])'}`:`thead button[data-feature="${feature}"]`;
    panel.querySelector(selector)?.focus({preventScroll:true});
  }
  head.onclick=body.onclick=chooseCell;
  picks.onchange=e=>{
    if(e.target.dataset.pick==='lineage'){sub=e.target.value;resetSpecies();}
    if(e.target.dataset.pick==='species')who=e.target.value;
    if(e.target.dataset.pick==='feature')feature=e.target.value;
    const k=e.target.dataset.pick;draw();picks.querySelector(`[data-pick="${k}"]`)?.focus({preventScroll:true});
  };
  function scope(){
    panel.querySelector('.at-key').innerHTML = local
      ? '<b class="at-id">●</b> ID <b class="at-od">◆</b> OD · nearest comparable training labels'
      : '<b class="at-id">ID</b> species only <b class="at-od">OD</b> species and close relatives';
    panel.querySelector('.at-scope div').innerHTML=`<p>Counts cover distinct named matrix species with a native gene model, a mapped experimental assay or a study-defined chromatin candidate. Zero means no qualifying source was found in this inventory. RNA-genome references, short fragments, coordinate remaps and standalone predictions appear in species details. Additional evaluation candidates sit outside the denominators.</p>
    <p>ID reserves a species. OD also reserves screened relatives that diverged less than 10 million years ago. ${local?'A feature gap requires a compatible label source on both species. Points past 25 Myr sit at the right edge with their actual age. The <a href="research/artifacts/annotation-holdout-analysis.md">full local report</a> lists label counts and distance ranges. The <a href="research/artifacts/annotation-reservations.json">reservation manifest</a> gives the species and NCBI taxon IDs.':'TimeTree restricts redistribution. Pairwise divergence estimates are available in the local research copy.'} <a href="https://www.timetree.org/downloads">TimeTree v6</a></p>
    <p>${empty.map(g=>esc(label(g))+' ('+g.rows.map(r=>esc(rows[r].name)).join(', ')+')').join(' · ')}. These matrix groups have no named reference species.</p>${local?`<p>${local.unmapped.length} named references lack an exact dated placement in this screen. ${local.unmapped.map(esc).join(', ')}.</p>`:''}`;
  }
  draw();scope();local=await loadAnnotationDistances();
  if(panel.isConnected){draw();scope();}
}
