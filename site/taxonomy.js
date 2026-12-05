"use strict";

// The tree projects project branches into seven groups. A kingdom is a rail, never another node.
let taxonomySearch;
function renderTaxonomy(root,{db,esc,state}) {
  const atlas=annotationAtlas, def=atlas.taxonomy, fields=atlas.features;
  const idx=db.coverage.projectIndex, records=annotationRecords, num=matrixNumber;
  const branches=def.branches, folds=new Set(), expanded=new Set();
  const species=t=>idx.species[t], label=t=>species(t).label;
  const focal=t=>records[t].owner===t;
  const groupName=k=>k==='other-eukaryotes'?'Other eukaryotes':branches[k].label;
  const lookup=new Map();
  const clades=idx.clades.filter(c=>c.clade_id).map(c=>{
    const k=c.clade_id, path=branches[c.branch], ancestry=[...path.ancestors,c.branch];
    const kingdom=ancestry[0], group=kingdom==='eukaryotes'?ancestry[1]:kingdom;
    const node={...c,k,group,kingdom,ancestry,decision:atlas.decisions[k]};
    lookup.set(k,node);
    return node;
  });
  const best=(t,f)=>records[t]?.features[f]?.find(e=>inTier(e,'T123'))?.cat;
  const ncbi=(id,title)=>`<a href="https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=${id}" target="_blank" rel="noopener">${esc(title||'NCBI TaxID '+id)} ↗</a>`;
  const annot=(t,f='cds')=>'#view=annotations&species='+t+'&element='+f;
  const percent=(x,n)=>!n?'—':x&&100*x/n<0.1?'<0.1%':(100*x/n).toLocaleString('en-US',{maximumFractionDigits:1})+'%';
  const pools={
    reviewed:'Reviewed genomes',dated:'All dated genomes',head:'With T1 windows',headPlus:'With T1 or T2 windows'
  };
  const tips={
    reviewed:'Reviewed species in the dated genome pool before exclusions.',
    dated:'All dated genome candidates before exclusions, including those without an annotation review.',
    head:'Reviewed genome candidates with counted T1 windows on a named assembly for at least one class.',
    headPlus:'Reviewed genome candidates with counted T1 or T2 windows on a named assembly for at least one class.'
  };
  // Temporarily clear ownership to apply the exact Annotations head criteria *before* reservation.
  const qualifies=(s,p)=>s.genome&&(p==='dated'||(!s.screenOnly&&
    (p==='reviewed'||speciesScopes.find(o=>o.id===p).match({...s,owner:null}))));
  function tally(nodes,p){
    const counts=[0,0,0,0,0]; // scopePart order: ID focal / relatives, OD focal / relatives, retained
    const ids=nodes.flatMap(c=>c.ids);
    for(const t of ids)if(qualifies(records[t],p))counts[scopePart(records[t])]++;
    const held=counts.slice(0,4).reduce((a,b)=>a+b,0);
    if(p==='dated')counts[4]=nodes.reduce((n,c)=>n+(c.decision?.dated||0),0)-held;
    return {counts,held,total:held+counts[4]};
  }
  const summary=({held,total,counts})=>total?
    `${num(held)} of ${num(total)} held out · ID ${num(counts[0]+counts[1])} · OD ${num(counts[2]+counts[3])} · ${num(counts[4])} retained`:'No species in this pool';
  const breakdown=({counts:a})=>'ID '+num(a[0])+' focal + '+num(a[1])+' relatives · OD '+num(a[2])+' focal + '+num(a[3])+' relatives';
  const gap=v=>`<span class="tx-gap" role="img" aria-label="${esc(summary(v))}" title="${esc(summary(v)+' · '+breakdown(v))}">${v.counts.map((n,i)=>n?
    `<i class="tx-part-${i}" style="width:${100*n/v.total}%"></i>`:'').join('')}</span>`;
  const heat=t=>fields.map(f=>{
    const cat=best(t,f),desc=className(f)+' · '+(cat||'No T1–3 evidence');
    return `<a href="${annot(t,f)}" data-class="${f}" data-swatch="${cat||''}" title="${esc(desc)}" aria-label="${esc(label(t)+' · '+desc)}"></a>`;
  }).join('');
  function status(t){
    const s=records[t];
    if(s.supplement)return s.role+'+ · selected relative';
    if(focal(t))return s.role+(s.role==='OD'&&!s.active?' · distance only':' · focal');
    if(s.role)return s.role+' · relative';
    return s.genome?'Retained':s.placed?'Outside pool':'Unplaced';
  }
  const role=s=>s.role+(s.supplement?'+':s.role==='OD'&&focal(s.ncbi_taxid)&&!s.active?'*':'');
  const branchOptions=Object.entries(branches).map(([b,path])=>`<option value="${b}">${esc(path.path.join(' › '))}</option>`).join('');
  root.innerHTML=`<section class="tx">
    <div class="tx-controls">
      <label>Measure gaps among<select class="tx-pool">${Object.entries(pools).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
      <label>Branch<select class="tx-branch"><option value="">All branches</option>${branchOptions}</select></label>
      <label>Clade order<select class="tx-sort"><option>Taxonomy</option><option>Largest gap in group</option></select></label>
      <div class="tx-search"><label>Find in taxonomy<input type="search" placeholder="Clade, species or NCBI ID" autocomplete="off"></label><div class="tx-results" hidden></div></div>
    </div>
    <div class="tx-overview" aria-live="polite"></div>
    <div class="tx-legend">
      <span><i class="tx-part-4"></i> Retained</span><span><i class="tx-part-0"></i> ID · development</span><span><i class="tx-part-2"></i> OD · final</span><span><i class="tx-part-1"></i><i class="tx-part-3"></i> Relatives</span>
      <span class="tx-key">Best annotation <i data-swatch="T1"></i> T1 <i data-swatch="T2"></i> T2 <i data-swatch="T3"></i> T3 <i></i> none</span>
    </div>
    <div class="tx-actions"><span>Bars count the chosen pool. Expand a radius for all relatives or a clade for unreserved reviewed species.</span><button class="tx-all"></button></div>
    <details class="tx-guide"><summary>Reading the tree</summary>
      <p>The bar is the share of each clade held out of the selected pool. Solid ID and OD segments are focal species. Hatching shows the extra species excluded by their radii. The rest remain training candidates. Branch lengths carry no time scale.</p>
      <p>Radii are policy thresholds in millions of years (Myr), applied to TimeTree 6 divergence. OD* has no additional genome inside the radius. ID+ and OD+ add a feature from an already excluded relative. Relative counts include every reservation, even outside the selected pool. Dashed rings mark species outside that pool.</p>
      <p>Choose a group to narrow the tree or a clade to see examples and class totals. Expand unreserved species to see the rest of the annotation inventory. Search also covers the wider species registry.</p>
      <p>Tiles show the strongest reported evidence by functional class across providers and assemblies, as in <a href="#view=annotations">Annotations</a>. A blank tile means no T1–3 evidence. Counts of training candidates with windows also require coordinates and a named assembly. No training mixture is fixed.</p>
      <p class="tx-mobile-key">Tile order from left to right · ${fields.map(className).join(' · ')}</p>
    </details>
    <div class="tx-frame" role="region" aria-label="Taxonomy tree" tabindex="0">
      <div class="tx-head"><button data-home title="All species · return to all branches" aria-label="Root · all species">All</button><b>Group</b><b>Clade · gap</b><div><b>Species</b><b class="tx-rhead">Radius · relatives</b><span class="tx-heat">${fields.map(f=>`<b title="${esc(className(f))}" data-short="${({promoter:"Prom.",enhancer:"Enh.",silencer:"Sil.",lncrna:"lnc",snrna:"sn",snorna:"sno"})[f]||esc(className(f))}">${esc(className(f))}</b>`).join('')}</span></div></div>
      <div class="tx-tree"></div>
    </div>
    <dialog class="tx-dialog" aria-labelledby="tx-title"><form method="dialog"><button aria-label="Close">×</button></form><article></article></dialog>
  </section>`;
  const tx=root.querySelector('.tx'),q=sel=>tx.querySelector(sel);
  const pane=q('.tx-frame'),tree=q('.tx-tree'),pool=q('.tx-pool'),branch=q('.tx-branch'),sort=q('.tx-sort');
  const dialog=q('dialog'),search=q('input'),results=q('.tx-results');
  let registry;
  function speciesRow(t,open){
    const s=records[t],primary=focal(t),inside=qualifies(s,pool.value);
    const size=s.buffer?.length||0;
    const hint=status(t)+(inside?'':' · outside selected pool')+(s.screenOnly?' · genome screen only':'');
    const r=primary?(s.radius?s.radius+' Myr':'Species only'):s.role?(s.supplement?'Selected relative':'Relative'):status(t);
    return `<div class="tx-leaf" data-buffered="${!!open||!!s.owner&&!primary}" data-species="${t}" data-role="${s.role||''}" data-focal="${primary}" data-inside="${!!inside}">
      <button class="tx-name" data-spec="${t}" title="${esc(species(t).name+' · '+hint)}">
        <i aria-hidden="true"></i>${s.role?`<b>${role(s)}</b>`:''}<span>${esc(label(t))}</span>
      </button>
      <div class="tx-radius">${r}${primary&&size?`<button data-rel="${t}" aria-expanded="${open}" aria-label="${esc((open?'Hide':'Show')+' '+size+' relatives of '+label(t))}">${open?'−':'+'}${size}</button>`:primary&&s.radius?' · 0':''}</div>
      ${s.screenOnly?'<span class="tx-unreviewed">Genome screen only</span>':`<span class="tx-heat">${heat(t)}</span>`}
    </div>`;
  }
  function cladeRow(c,v){
    const {k,ids}=c,show=expanded.has(k);
    const extra=ids.filter(t=>!records[t].owner);
    const leaves=c.decision?['ID','OD'].map(r=>{
      const t=c.decision[r],open=folds.has(t);
      return speciesRow(t,open)+(open?records[t].buffer.map(q=>speciesRow(q,false)).join(''):'');
    }).join(''):'';
    const more=c.decision?extra:ids;
    const path=branches[c.branch].path;
    return `<div class="tx-clade" data-clade="${k}">
      <div class="tx-node"><div>
        <button class="tx-title" data-inspect="${k}" title="${esc(path.join(' › ')+' › '+c.label)}">${esc(c.label)}</button>
        ${v.total?`<button class="tx-impact" data-inspect="${k}">${gap(v)}<b>${esc(percent(v.held,v.total))}</b></button>`:
          `<small>${c.decision?'No candidates in pool':'Outside holdout policy'}</small>`}
        <div class="tx-nodefoot">${v.total?`<span>${num(v.held)} / ${num(v.total)}</span>`:''}
        ${c.decision&&more.length?`<button title="Unreserved species reviewed for Annotations" data-more="${k}" aria-expanded="${show}">${show?'−':'+'} ${num(more.length)} unreserved</button>`:''}</div>
      </div></div>
      <div class="tx-leaves">${leaves}${show||!c.decision?more.map(t=>speciesRow(t,false)).join(''):''}</div>
    </div>`;
  }
  function draw(reset=true){
    const p=pool.value,nodes=clades.filter(c=>!branch.value||c.ancestry.includes(branch.value));
    const ids=nodes.flatMap(c=>c.ids),held=ids.filter(t=>records[t].owner),v=tally(nodes,p);
    const n=held.filter(focal).length,reviewed=ids.filter(t=>!records[t].screenOnly).length;
    q('.tx-overview').innerHTML=`<div>${gap(v)}<strong>${v.total?esc(percent(v.held,v.total))+' held out':'Empty pool'}</strong></div>
      <div><b>${esc(summary(v))}</b><small>${tips[p]}</small></div>
      <div><b>${num(held.length)} reserved · ${num(n)} focal · ${num(held.length-n)} relatives</b>
      <small>${num(nodes.length)} clades · ${num(reviewed)} reviewed · ${num(held.length-v.held)} reserved outside this pool</small></div>`;
    const owners=held.filter(t=>focal(t)&&records[t].buffer.length);
    const all=q('.tx-all'),open=owners.every(t=>folds.has(t));
    all.hidden=!owners.length;
    all.textContent=open?'Collapse relatives':'Expand all relatives';
    all.onclick=()=>{for(const t of owners)open?folds.delete(t):folds.add(t);draw();};
    const kingdoms=new Map();
    for(const c of nodes){
      if(!kingdoms.has(c.kingdom))kingdoms.set(c.kingdom,new Map());
      const groups=kingdoms.get(c.kingdom);
      if(!groups.has(c.group))groups.set(c.group,[]);
      groups.get(c.group).push(c);
    }
    tree.innerHTML=[...kingdoms].map(([k,groups])=>`<div class="tx-kingdom domain-name" data-domain="${esc(groupName(k))}">
      <div class="tx-rail"><span>${esc(groupName(k))}</span></div>
      <div>${[...groups].map(([g,list])=>{
        const totals=tally(list,p);
        const rows=list.map(c=>[c,tally([c],p)]);
        const fraction=v=>v.total?v.held/v.total:-1;
        if(sort.selectedIndex)rows.sort((a,b)=>fraction(b[1])-fraction(a[1]));
        return `<div class="tx-group"><div class="tx-parent"><button data-group="${g}" title="${esc(summary(totals))}">${esc(groupName(g))}
          <small>${matrixQuantity(rows.length,'clades')}${totals.total?' · '+esc(percent(totals.held,totals.total)):''}</small>
          ${totals.total?gap(totals):''}</button></div><div class="tx-children">${rows.map(([c,v])=>cladeRow(c,v)).join('')}</div></div>`;
      }).join('')}</div></div>`).join('');
    if(reset)pane.scrollTop=0;
  }
  const path=c=>branches[c.branch].path.concat(c.label).join(' › ');
  const entry=t=>species(t)||registry?.byTaxid.get(t);
  const chip=t=>`<button data-spec="${t}">${esc(entry(t).label)}</button>`;
  function detail(title,body) {
    q('article').innerHTML=`<h3 id="tx-title">${esc(title)}</h3>${body}`;
    dialog.showModal();
    dialog.scrollTop=0;
  }
  function inspect(k){
    const c=lookup.get(k),data=def.clades[k],review=c.ids.filter(t=>!records[t].screenOnly);
    const v=tally([c],pool.value);
    const mapping=ids=>ids.map(id=>ncbi(id,def.ncbi_taxa[id])).join(' · ');
    detail(c.label,`<small>${esc(path(c))}</small><p>${esc(data.description)}</p>
      <b>${pools[pool.value]}</b><p>${summary(v)}${v.total?`<small>${breakdown(v)}</small>`:''}</p>
      <b>Representative species</b><div class="tx-chips">${def.representatives[k].map(e=>chip(e.ncbi_taxid)).join('')}</div>
      <details><summary>NCBI mapping</summary><p>${data.ncbi_include.length?mapping(data.ncbi_include):'Explicit species assignments.'}</p>
        ${data.ncbi_exclude.length?'<p>Excluding '+mapping(data.ncbi_exclude)+'</p>':''}</details>
      <h4>Annotation coverage · ${num(review.length)} reviewed species</h4>
      <small>Species with T1–3 evidence, counted once per class across assemblies. ID and OD include relatives. Outside counts unreserved species outside the dated pool. These counts cover the entire clade regardless of the gap setting.</small>
      <table><thead><tr><th>Class</th><th>ID</th><th>OD</th><th>Retained</th><th>Outside</th><th>Total</th></tr></thead><tbody>
      ${fields.map(f=>{
        const ns=[0,0,0,0];
        for(const t of review)if(best(t,f)){
          const i=scopePart(records[t]);
          ns[i<4?Math.floor(i/2):i-2]++;
        }
        return '<tr><th>'+className(f)+'</th>'+[...ns,ns.reduce((a,b)=>a+b,0)].map(v=>'<td>'+num(v)+'</td>').join('')+'</tr>';
      }).join('')}</tbody></table>`);
  }
  function showSpecies(t){
    const m=entry(t),s=records[t],c=lookup.get(m.clade_id||m.clade);
    const dated=s?s.genome:registry?.byTaxid.get(t)?.dated;
    const n=s?.buffer?.filter(id=>qualifies(records[id],pool.value)).length;
    detail(m.label,`<em>${esc(m.name)}</em> · ${ncbi(t)}
      <p><button data-inspect="${c.k}">${esc(path(c))} ↗</button></p>
      <b>${s?status(t):dated?'Retained':dated===false?'Outside dated pool':'Registry species'}</b>
      ${s?'<small>'+pools[pool.value]+' · '+(qualifies(s,pool.value)?'counted in bar':'outside this pool')+'</small>':''}
      ${s?.owner?`<p>Excluded from both gLM and head training${dated?'':', outside the dated genome pool'}. ${focal(t)?
        (s.radius?s.radius+' Myr radius · '+matrixQuantity(s.buffer.length,'relatives')+' ('+n+' in the chosen pool)':'Species only · no exclusion radius') :
        'Inside the '+records[s.owner].radius+' Myr exclusion radius of '+chip(s.owner)+'.'}</p>`:''}
      ${s?.buffer?.length?`<details><summary>Relatives excluded with this species</summary><div class="tx-chips">${s.buffer.map(chip).join('')}</div></details>`:''}
      ${s?.supplement?'<p>Additional evaluation for '+Object.keys(s.supplement).map(className).join(', ')+'.</p>':''}
      ${s&&!s.screenOnly?`<h4>Strongest annotation evidence</h4><small>Choose a class to see its providers and assemblies in Annotations.</small>
        <div class="tx-links">${fields.map(f=>`<a href="${annot(t,f)}">${className(f)} <b data-swatch="${best(t,f)||''}">${best(t,f)||'—'}</b></a>`).join('')}</div>`:
        '<p>No annotation review in this project.</p>'}`);
  }
  const jump=(el)=>{
    if(el)pane.scrollTop+=el.getBoundingClientRect().top-q('.tx-head').getBoundingClientRect().bottom-5;
  };
  function reveal(c,t){
    if(branch.value&&!c.ancestry.includes(branch.value))branch.value='';
    const s=records[t];
    if(s&&!s.owner)expanded.add(c.k);
    if(s?.owner&&!focal(t))folds.add(s.owner);
    draw(false);
    jump(s?q('[data-species="'+t+'"]'):q('[data-clade="'+c.k+'"]'));
  }
  async function fullRegistry(){
    if(!registry&&location.protocol!=='file:'){
      taxonomySearch??=import('./taxonomy/registry.mjs?pool=1').then(m=>m.loadRegistry()).catch(()=>{taxonomySearch=null;});
      registry=await taxonomySearch;
    }
  }
  let timer;
  function matches(value){
    const hits=[];
    function add(names,rank,attr,title,note){
      const text=names.map(n=>String(n||'').toLowerCase());
      if(text.some(n=>n.includes(value)))hits.push({
        score:rank+(text.includes(value)?0:text.some(n=>n.startsWith(value))?10:20),attr,title,note});
    }
    for(const c of clades)add([c.label],0,'data-inspect="'+c.k+'"',c.label,'Clade · '+groupName(c.group));
    for(const [key,r] of registry?.byTaxid||Object.entries(idx.species)){
      const t=Number(key);
      if(registry&&t!==r.ncbi_taxid)continue;
      const c=lookup.get(r.clade_id||r.clade);
      if(!c)continue;
      add([r.name,r.label,t,r.display_ncbi_taxid,species(t)?.alias],r.tier||2,'data-spec="'+t+'"',r.label,
          (r.name!==r.label?r.name+' · ':'')+c.label);
    }
    return hits.sort((a,b)=>a.score-b.score).slice(0,10).map(h=>
      `<button ${h.attr}>${esc(h.title)} <small>${esc(h.note)}</small></button>`).join('');
  }
  search.onfocus=search.oninput=()=>{
    const value=search.value.trim().toLowerCase();
    results.hidden=!value;
    clearTimeout(timer);
    if(!value)return;
    results.textContent='Searching…';
    timer=setTimeout(async()=>{
      await fullRegistry();
      if(value===search.value.trim().toLowerCase())
        results.innerHTML=(matches(value)||'No matches')+(!registry?'<small>Full registry unavailable. Searching embedded species only.</small>':'');
    },120);
  };
  q('.tx-search').addEventListener('focusout',e=>{
    if(!e.currentTarget.contains(e.relatedTarget))results.hidden=true;
  });
  // Safari can blur the input on pointer down before a result receives its click.
  results.onmousedown=e=>e.preventDefault();
  search.onkeydown=e=>{
    if(e.key==='Escape')results.hidden=true;
    if(e.key==='Enter')results.querySelector('button')?.click();
    if(e.key==='ArrowDown')results.querySelector('button')?.focus();
  };
  tx.onclick=e=>{
    if(dialog.open&&e.target.closest('a[href^="#"]'))dialog.close();
    const b=e.target.closest('button');
    if(!b)return;
    const {group,home,inspect:k,spec,more,rel}=b.dataset;
    if(group||home!=null){
      branch.value=group||'';
      if(!group){expanded.clear();folds.clear();}
      draw();
    }else if(more||rel){
      const set=more?expanded:folds,key=more||Number(rel);
      if(set.has(key))set.delete(key);else set.add(key);
      draw(false);
      q(more?'[data-more="'+more+'"]':'[data-rel="'+rel+'"]').focus({preventScroll:true});
    }else if(k||spec){
      if(results.contains(b)){
        search.value='';results.hidden=true;
        const m=spec&&entry(Number(spec));
        reveal(lookup.get(k||m.clade_id||m.clade),Number(spec));
      }
      if(k)inspect(k);else showSpecies(Number(spec));
    }
  };
  for(const select of [pool,branch,sort])select.onchange=()=>draw();
  const legacy=state.clade||state.unit,selected=lookup.get(def.redirects.clades[legacy]||legacy);
  branch.value=def.redirects.branches[state.branch]||state.branch||'';
  if(branch.selectedIndex<0)branch.value='';
  draw();
  const taxid=Number(state.ncbi_taxid||state.taxid);
  if(taxid)fullRegistry().then(()=>{
    const r=registry?.byTaxid.get(taxid)||species(taxid);
    if(tx.isConnected&&r){
      const t=r.ncbi_taxid||taxid;
      reveal(lookup.get(r.clade_id||r.clade),t);
      showSpecies(t);
    }
  });
  else if(selected){reveal(selected);inspect(selected.k);}
}
