"use strict";

// The tree projects project branches into seven groups. A kingdom is a rail, never another node.
let taxonomySearch;
function renderTaxonomy(root,{db,esc,state}) {
  const atlas=annotationAtlas, def=atlas.taxonomy, fields=atlas.features;
  const idx=db.coverage.projectIndex, records=annotationRecords, num=matrixNumber;
  const branches=def.branches;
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
    dated:'Includes unreviewed, unreserved genomes beyond the species drawn here.',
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
  function status(t){
    const s=records[t];
    if(s.supplement)return s.role+'+ · selected relative';
    if(focal(t))return s.role+(s.role==='OD'&&!s.active?' · distance only':' · focal');
    if(s.role)return s.role+' · relative';
    return s.genome?'Retained':s.placed?'Outside pool':'Unplaced';
  }
  const branchOptions=Object.entries(branches).map(([b,path])=>`<option value="${b}">${esc(path.path.join(' › '))}</option>`).join('');
  root.innerHTML=`<section class="tx">
    <div class="tx-controls">
      <label>Measure gaps among<select class="tx-pool">${Object.entries(pools).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
      <label>Branch<select class="tx-branch"><option value="">All branches</option>${branchOptions}</select></label>
      <label>Clade order<select class="tx-sort"><option>Taxonomy</option><option>Largest gap in group</option></select></label>
      <div class="tx-search"><label>Find in taxonomy<input type="search" placeholder="Clade, species or NCBI ID" autocomplete="off"></label><div class="tx-results" hidden></div></div>
    </div>
    <div class="tx-overview" aria-live="polite"></div>
    <details class="tx-guide"><summary>Reading the tree</summary>
      <p>Each mark is one reviewed or reserved species. Within a clade, each colored band groups a focal diamond with the relatives excluded by its radius. Unreserved species follow in gray. Hollow marks fall outside the chosen pool. The tree and the reservations stay the same across pools.</p>
      <p>The bars show the share of the chosen pool held out. Solid ID and OD segments count focal species, hatching counts their relatives and gray counts retained species. All dated genomes includes many unreviewed candidates beyond the species drawn here. No training mixture is fixed.</p>
      <p>Radii are thresholds in millions of years (Myr), applied to TimeTree 6 divergence. Branch lengths carry no time scale. A distance-only OD species has no extra genome inside the radius. Selected relatives contribute specific features without extending the radius.</p>
      <p>Hover over a species for its strongest tier per class across providers and assemblies, as in <a href="#view=annotations">Annotations</a>. Tap for details. Use the arrow keys within a clade. Choose a clade name for a species list and coverage totals, or a group to narrow the tree. Search also covers the wider species registry.</p>
    </details>
    <div class="tx-frame" role="region" aria-label="Taxonomy tree">
      <div class="tx-legend">
        <button data-home title="Show all branches">All</button>
        <span>Group › Clade › Species</span>
        <span class="tx-band" data-role="ID">◆ ● ID · development</span>
        <span class="tx-band" data-role="OD">◆ ● OD · final</span>
        <span>◆ Focal</span><span>● Relative</span><span><i></i> Unreserved</span><span>○ Outside pool</span>
        <span class="tx-pct">Bars · % held out</span>
      </div>
      <div class="tx-tree"></div>
    </div>
    <div class="tx-tip" id="tx-tip" role="tooltip" hidden></div>
    <dialog class="tx-dialog" aria-labelledby="tx-title"><form method="dialog"><button aria-label="Close">×</button></form><article></article></dialog>
  </section>`;
  const tx=root.querySelector('.tx'),q=sel=>tx.querySelector(sel);
  const tip=q('.tx-tip'),tree=q('.tx-tree'),pool=q('.tx-pool'),branch=q('.tx-branch'),sort=q('.tx-sort');
  const dialog=q('dialog'),search=q('input'),results=q('.tx-results');
  // The key wraps on phones. Keep the current group immediately below it while scrolling.
  const key=q('.tx-legend');
  new ResizeObserver((_,observer)=>{
    if(!key.isConnected)observer.disconnect();
    else tree.style.setProperty('--key-height',key.offsetHeight+'px');
  }).observe(key);
  let registry;
  // Keep every reservation together even when some members are outside the selected pool.
  function clusters(c){
    const rest=c.ids.filter(t=>!records[t].owner);
    const sets=c.decision?['ID','OD'].map(r=>{
      const t=c.decision[r];
      return [t,...records[t].buffer];
    }):[];
    if(rest.length)sets.push(rest);
    return sets;
  }
  function cladeRow(c,v){
    const title=path(c)+' · '+summary(v);
    const marks=clusters(c).map((set,j)=>set.map((t,i)=>{
      const s=records[t],inside=!!qualifies(s,pool.value);
      const hint=label(t)+' · '+status(t)+(inside?'':' · outside selected pool');
      return `<button class="tx-leaf${i===0?' start':''}${i===set.length-1?' end':''}" data-species="${t}" data-spec="${t}"
        data-role="${s.role||''}" data-focal="${focal(t)}" data-inside="${inside}"
        tabindex="${i||j?-1:0}" aria-label="${esc(hint)}"></button>`;
    }).join('')).join('');
    return `<div class="tx-clade" data-clade="${c.k}">
      <button class="tx-title" data-inspect="${c.k}" title="${esc(title)}">${esc(c.label)}</button>
      <div class="tx-leaves" role="group" aria-label="${esc(c.label)} species">${marks}</div>
      <button class="tx-impact" tabindex="-1" data-inspect="${c.k}" title="${esc(title)}" aria-label="${esc(title)}">
        ${v.total?gap(v)+'<b>'+esc(percent(v.held,v.total))+'</b>':'—'}</button>
    </div>`;
  }
  function draw(){
    hideTip();
    const p=pool.value,nodes=clades.filter(c=>!branch.value||c.ancestry.includes(branch.value));
    const ids=nodes.flatMap(c=>c.ids),held=ids.filter(t=>records[t].owner),v=tally(nodes,p);
    const n=held.filter(focal).length,reviewed=ids.filter(t=>!records[t].screenOnly).length;
    q('.tx-overview').innerHTML=`<div>${gap(v)}<strong>${v.total?esc(percent(v.held,v.total))+' held out':'Empty pool'}</strong></div>
      <div><b>${esc(summary(v))}</b><small>${tips[p]}</small></div>
      <div><b>${num(held.length)} reserved · ${num(n)} focal · ${num(held.length-n)} relatives</b>
      <small>${num(nodes.length)} clades · ${num(ids.length)} marks · ${num(reviewed)} reviewed · ${num(held.length-v.held)} reserved outside pool</small></div>`;
    const groups=new Map();
    for(const c of nodes){
      if(!groups.has(c.group))groups.set(c.group,[]);
      groups.get(c.group).push(c);
    }
    tree.classList.toggle('tx-wide',groups.size>1);
    tree.innerHTML=[...groups].map(([g,list])=>{
      const totals=tally(list,p),domain=groupName(list[0].kingdom);
      const rows=list.map(c=>[c,tally([c],p)]);
      const fraction=v=>v.total?v.held/v.total:-1;
      if(sort.selectedIndex)rows.sort((a,b)=>fraction(b[1])-fraction(a[1]));
      return `<div class="tx-group domain-name" data-domain="${esc(domain)}" data-branch="${g}">
        <button class="tx-parent" data-group="${g}" title="${esc(summary(totals))}">
          <span>${domain!==groupName(g)?esc(domain)+' › ':''}<b>${esc(groupName(g))}</b></span>
          <small>${matrixQuantity(rows.length,'clades')}${totals.total?' · '+esc(percent(totals.held,totals.total)):''}</small>
        </button>
        ${rows.map(([c,v])=>cladeRow(c,v)).join('')}
      </div>`;
    }).join('');
  }
  const path=c=>branches[c.branch].path.concat(c.label).join(' › ');
  const entry=t=>species(t)||registry?.byTaxid.get(t);
  const chip=t=>`<button data-spec="${t}">${esc(entry(t).label)}</button>`;
  function detail(title,body) {
    hideTip();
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
      <details class="tx-list"><summary>Species in the tree · ${c.ids.length}</summary>
        ${clusters(c).map(set=>{
          const s=records[set[0]];
          return `<h4>${s.role?s.role+' · '+(s.radius?s.radius+' Myr':'species only'):'Unreserved'}</h4>
          <div class="tx-chips">${set.map(chip).join('')}</div>`;
        }).join('')}
      </details>
      <b>Representative species</b><div class="tx-chips">${def.representatives[k].map(e=>chip(e.ncbi_taxid)).join('')}</div>
      <details class="tx-mapping"><summary>NCBI mapping</summary><p>${data.ncbi_include.length?mapping(data.ncbi_include):'Explicit species assignments.'}</p>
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
        <div class="tx-links">${fields.map(f=>`<a data-class="${f}" href="${annot(t,f)}">${className(f)} <b data-swatch="${best(t,f)||''}">${best(t,f)||'—'}</b></a>`).join('')}</div>`:
        '<p>No annotation review in this project.</p>'}`);
  }
  function reveal(c,t){
    if(branch.value&&!c.ancestry.includes(branch.value)){
      branch.value='';
      draw();
    }
    const el=q('[data-species="'+t+'"]')||q('.tx-title[data-inspect="'+c.k+'"]');
    if(el){
      el.scrollIntoView({block:'center'});
      el.focus({preventScroll:true});
    }
  }
  let preview;
  function hideTip(){
    tip.hidden=true;
    preview?.removeAttribute('aria-describedby');
    preview=null;
  }
  function peek(b){
    if(!b||dialog.open)return;
    hideTip();
    const t=Number(b.dataset.species),s=records[t],origin=records[s.owner];
    const radius=origin?.radius?origin.radius+' Myr':'Species only';
    const note=origin?(focal(t)?radius+' · '+matrixQuantity(s.buffer.length,'relatives'):
      radius+' · '+label(s.owner)):'';
    tip.innerHTML=`<strong>${esc(label(t))}</strong>
      ${label(t)!==species(t).name?'<em>'+esc(species(t).name)+'</em>':''}
      <span data-role="${s.role||''}">${status(t)}${note?' · '+esc(note):''}</span>
      ${b.dataset.inside==='false'?'<small>Outside the chosen pool</small>':''}
      ${s.screenOnly?'<small>Genome screen only · no annotation review</small>':
        '<div>'+fields.map(f=>`<span>${className(f)} <b data-swatch="${best(t,f)||''}">${best(t,f)||'—'}</b></span>`).join('')+'</div>'}`;
    preview=b;
    b.setAttribute('aria-describedby','tx-tip');
    tip.hidden=false;
    const a=b.getBoundingClientRect(),area=tx.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
    tip.style.left=Math.max(6,Math.min(a.left-w/2,document.documentElement.clientWidth-w-6))-area.left+'px';
    tip.style.top=(a.top>=h+14?a.top-h-10:Math.max(4,Math.min(a.bottom+10,innerHeight-h-6)))-area.top+'px';
  }
  tree.onpointerover=e=>{if(e.pointerType!=='touch')peek(e.target.closest('.tx-leaf'));};
  tree.onpointerout=hideTip;
  tree.addEventListener('focusin',e=>{
    const b=e.target.closest('.tx-leaf');
    if(!b)return;
    b.parentElement.querySelector('[tabindex="0"]').tabIndex=-1;
    b.tabIndex=0;
    if(b.matches(':focus-visible'))peek(b);
  });
  tree.addEventListener('focusout',hideTip);
  tree.onkeydown=e=>{
    if(e.key==='Escape')hideTip();
    const b=e.target.closest('.tx-leaf');
    if(!b)return;
    const next={ArrowLeft:b.previousElementSibling,ArrowRight:b.nextElementSibling,
      Home:b.parentElement.firstChild,End:b.parentElement.lastChild}[e.key];
    if(next){e.preventDefault();next.focus();}
  };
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
    const {group,home,inspect:k,spec}=b.dataset;
    if(group||home!=null){
      branch.value=group||'';
      draw();
      q('.tx-frame').scrollIntoView({block:'nearest'});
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
