"use strict";

const taxonomySections=[
  {id:'overview',name:'Overview',target:'tx-structure-heading'},
  {id:'species-tree',name:'Species tree',target:'tx-tree-heading'}
];
const taxonomyDetailKeys=['taxid','ncbi_taxid','taxon','clade','unit'];

function taxonomyOverview(def,taxa,esc){
  const branchCounts=new Map();
  for(const taxon of taxa){
    branchCounts.set(taxon.branch,(branchCounts.get(taxon.branch)||0)+taxon.all.length);
  }
  const sum=nodes=>nodes.reduce((total,node)=>total+node.count,0);
  const childGroups=(entries,parentKey,parent,make)=>
    Object.entries(entries).filter(([,node])=>node[parentKey]===parent).map(([id,node])=>make(id,node));
  const divisionsIn=domain=>childGroups(def.divisions,'domain',domain,(divisionId,division)=>{
    const branches=childGroups(def.branches,'division',divisionId,(id,branch)=>({
      id,label:branch.label,count:branchCounts.get(id)||0
    }));
    return {id:divisionId,label:division.label,branches,count:sum(branches)};
  });
  const domains=Object.entries(def.domains).map(([id,domain])=>{
    const divisions=divisionsIn(id);
    return {id,label:domain.label,divisions,count:sum(divisions)};
  });
  const total=sum(domains);
  const share=(count,parent)=>(parent?100*count/parent:0)+'%';
  const count=n=>`<span class="tx-structure-count">${matrixNumber(n)}</span>`;
  const meter=(n,parent)=>`<span class="tx-structure-meter" aria-hidden="true" style="--share:${share(n,parent)}"></span>`;
  return `<section class="tx-structure" aria-labelledby="tx-structure-heading">
    <div class="tx-structure-intro">
      <div><h2 id="tx-structure-heading">Overview</h2>
        <p>${matrixQuantity(total,'catalog species')} · Domain › Division › Branch</p></div>
      <p>Bars show each group’s share of its parent.</p>
    </div>
    <div class="tx-structure-total" aria-hidden="true">
      ${domains.map(d=>`<span data-domain="${esc(d.label)}" style="width:${share(d.count,total)}"></span>`).join('')}
    </div>
    <div class="tx-structure-grid">
      ${domains.map(d=>`<section class="tx-structure-domain" data-domain="${esc(d.label)}" data-overview-domain="${esc(d.id)}">
        <h3><span>${esc(d.label)}</span>${count(d.count)}</h3>
        <div class="tx-structure-divisions" style="--division-count:${d.divisions.length}">
          ${d.divisions.map(v=>`<section class="tx-structure-division" data-overview-division="${esc(v.id)}">
            <h4><span>${esc(v.label)}</span>${count(v.count)}</h4>
            ${meter(v.count,d.count)}
            <ul>${v.branches.map(b=>`<li data-overview-branch="${esc(b.id)}">
              <div><span>${esc(b.label)}</span>${count(b.count)}</div>
              ${meter(b.count,v.count)}
            </li>`).join('')}</ul>
          </section>`).join('')}
        </div>
      </section>`).join('')}
    </div>
  </section>`;
}

// Taxon rows sit directly under their Division headings.

function renderTaxonomy(root,{db,esc,state}) {
  const atlas=annotationAtlas, def=atlas.taxonomy, fields=atlas.features;
  const idx=db.coverage.projectIndex, records=annotationRecords, num=matrixNumber;
  const {divisions,domains}=def;
  const species=t=>idx.species[t], label=t=>species(t).label;
  const focal=t=>records[t].owner===t;
  let members=new Set();
  const relatives=t=>(records[t]?.buffer||[]).filter(id=>members.has(id));
  const lookup=new Map(),cardStats=new Map();
  const taxa=idx.taxa.filter(c=>c.taxon_id).map(c=>{
    const k=c.taxon_id, {division,domain}=idx.paths[c.branch];
    const node={...c,all:c.ids,ids:[],k,division,domain,decision:atlas.decisions[k]};
    lookup.set(k,node);
    return node;
  });
  const best=(t,f)=>hasReferenceRelease?bestReferenceTier(records[t],f):strongestAnnotation(records[t].features[f]||[])?.cat;
  const ncbi=(id,title)=>`<a href="https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=${id}" target="_blank" rel="noopener">${esc(title||'NCBI TaxID '+id)} ↗</a>`;
  const annot=(t,f='cds')=>'#view=annotations&species='+t+'&element='+f+'&subset='+speciesScope;
  const percent=(x,n)=>!n?'—':x&&100*x/n<0.1?'<0.1%':(100*x/n).toLocaleString('en-US',{maximumFractionDigits:1})+'%';
  // Reservation requires a TimeTree match. Mapping status is independent of annotation tier.
  const part=t=>records[t].placed?scopePart(records[t]):5;
  const unmappedWithSupport=new Set(Object.values(records).filter(s=>!s.placed&&
    (hasReferenceRelease?Object.values(s.referenceFeatures||{}).some(bands=>bands[1][0]>0):
      Object.values(s.features).some(items=>items.some(e=>inTier(e,'T12'))))).map(s=>s.ncbi_taxid));
  function tally(nodes){
    const counts=[0,0,0,0,0,0];
    let total=0, supported=0;
    for(const c of nodes)for(const t of c.ids){
      counts[part(t)]++;
      total++;
      if(unmappedWithSupport.has(t))supported++;
    }
    return {counts,held:total-counts[4]-counts[5],total,supported};
  }
  const summary=({held,total,counts})=>
    `${num(held)} of ${num(total)} reserved · ${num(counts[4])} outside all radii · ${num(counts[5])} without a TimeTree match`;
  const rates=v=>[percent(v.held,v.total),percent(v.counts[5],v.total)];
  const rateText=v=>{
    const [reserved,unmapped]=rates(v);
    return reserved+' reserved · '+unmapped+' without a TimeTree match';
  };
  const rateCells=(v,head=false)=>`<span class="tx-rates">${head?'<span>Reserved</span><span title="No TimeTree match">No date</span>':''}
    ${rates(v).map(x=>'<b>'+esc(x)+'</b>').join('')}</span>`;
  const mappingNote=({counts:a,supported})=>a[5]?
    `Of ${num(a[4]+a[5])} species not reserved, ${percent(a[4],a[4]+a[5])} are outside all radii according to TimeTree. Of those without a match, ${num(supported)} have T1 or T2 ${hasReferenceRelease?'annotations on their project reference':'evidence'} for at least one feature.`:'';
  const breakdown=({counts:a})=>'ID '+num(a[0])+' selected + '+num(a[1])+' relatives · OD '+num(a[2])+' selected + '+num(a[3])+' relatives';
  const gap=v=>`<span class="tx-gap" role="img" aria-label="${esc(summary(v))}">${v.counts.map((n,i)=>n?
    `<i class="tx-part-${i}" style="width:${100*n/v.total}%"></i>`:'').join('')}</span>`;
  const status=t=>!records[t].placed?'No TimeTree match · distance unknown':
    records[t].owner?speciesStatus(records[t])+' · TimeTree match':'TimeTree match · outside all radii';
  const linkedScope=taxonomyScope(state.branch,def);
  const linkedBranch=linkedScope.startsWith('branch:')?linkedScope.slice(7):linkedScope;
  const scopeOptions=taxonomyOptions(idx,def,esc,undefined,b=>b===linkedBranch);
  root.innerHTML=`<div class="tx">
    ${taxonomyOverview(def,taxa,esc)}
    <section class="tx-species-tree" aria-labelledby="tx-tree-heading">
    <h2 id="tx-tree-heading">Species tree</h2>
    <p class="tx-tree-note">Each mark is a species from Annotations. Reserved species are held out of gLM pretraining and head training to protect ID and OD evaluations.</p>
    <div class="tx-controls">
      <div class="scope-control"><label for="tree-scope">Species included</label><select id="tree-scope" class="counted">${speciesScopes.map(s=>'<option value="'+s.id+'">'+s.label+'</option>').join('')}</select></div>
      <label>Taxonomy<select class="tx-scope"><option value="">All taxa</option>${scopeOptions}</select></label>
      <label>Taxon order<select class="tx-sort"><option>Taxonomy</option><option>Highest % reserved</option></select></label>
      <div class="tx-search"><label>Find in taxonomy<input type="search" placeholder="Taxon, species or NCBI ID" autocomplete="off"></label><div class="tx-results" hidden></div></div>
    </div>
    <div class="matrix-notes" id="species-note"></div>
    <div class="tx-overview" aria-live="polite"></div>
    <details class="tx-guide"><summary>Reading the tree</summary>
      <p>One mark per species in the chosen Annotations subset.${hasReferenceRelease?' Species with only provider records or published evaluations keep their marks.':''} Each bar shows the shares of the species shown in that row. Both percentages use the same total. Reserved includes ID and OD selections and their reserved relatives. Unmapped means the species has no TimeTree match. Solid color marks species selected for evaluation. Stripes mark relatives held out to protect those evaluations.</p>
      <p>Blue circles mark species that TimeTree places outside every reservation radius. Gray squares mark species without a TimeTree match. Recovering a match would let us check whether the species falls inside a radius. Gray says nothing about annotation quality. Neither group is reserved, and training membership is undecided.</p>
      <p>Within each taxon, blue circles and gray squares are grouped by TimeTree status. Shading connects a selection to its reserved relatives. A 10 million year radius, for example, reserves species whose split from the selection was less than 10 million years ago. Some selections have no relatives inside their radius. An additional selected species can share an existing radius. Marks stay in their own taxon and only species in the chosen subset are shown. Spacing has no time scale.</p>
      <p>Hover over a taxon or species to see its full taxonomy path, including the Branch. Species previews show the strongest annotation tier per class across providers${hasReferenceRelease?' on its project reference':' and assemblies'}, as in <a href="#view=annotations">Annotations</a>. Tap for details. Use the arrow keys within a taxon. Choose a taxon name for a species list and coverage totals. Click a Division to narrow the tree.</p>
    </details>
    <div class="tx-frame" role="region" aria-label="Taxonomy tree">
      <div class="tx-legend">
        <button data-home title="Show the whole taxonomy">All</button>
        <span>Domain › Division › Branch › Taxon › Species</span>
        <span class="tx-band" data-role="ID">◆ ● ID · development</span>
        <span class="tx-band" data-role="OD">◆ ● OD · final</span>
        <span>◆ Selected</span><span>● Reserved relative</span><span><i></i> Outside all radii</span>
        <span class="tx-missing"><i></i> Unmapped · No TimeTree match</span>
      </div>
      <div class="tx-tree"></div>
    </div>
    </section>
    <div class="tx-tip" id="tx-tip" role="tooltip" hidden></div>
    <dialog class="tx-dialog" aria-labelledby="tx-title"><form method="dialog"><button aria-label="Close">×</button></form><article></article></dialog>
  </div>`;
  const tx=root.querySelector('.tx'),q=sel=>tx.querySelector(sel);
  const tip=q('.tx-tip'),tree=q('.tx-tree'),scopeSelect=q('.tx-scope'),sort=q('.tx-sort');
  const dialog=q('dialog'),search=q('input'),results=q('.tx-results');
  // The key wraps on phones. Keep the current group immediately below it while scrolling.
  const key=q('.tx-legend');
  new ResizeObserver((_,observer)=>{
    if(!key.isConnected)observer.disconnect();
    else tree.style.setProperty('--key-height',key.offsetHeight+'px');
  }).observe(key);
  const subset=q('#tree-scope'),picker=speciesPicker(q('.scope-control'));
  const params=new URLSearchParams(location.hash.slice(1));
  subset.value=initialScope(params,records[Number(state.ncbi_taxid||state.taxid)]);
  function clusters(c){
    const rest=[],groups=new Map();
    for(const t of c.ids){
      const s=records[t];
      if(!s.owner){rest.push(t);continue;}
      if(!groups.has(s.owner))groups.set(s.owner,[]);
      groups.get(s.owner).push(t);
    }
    const sets=[...groups.entries()].sort(([l],[r])=>records[l].role.localeCompare(records[r].role)||l-r)
      .map(([owner,ids])=>ids.sort((l,r)=>Number(r===owner)-Number(l===owner)||Number(records[r].selected)-Number(records[l].selected)));
    if(rest.length)sets.push(rest.sort((l,r)=>part(l)-part(r)));
    return sets;
  }
  function taxonRow(c,v){
    cardStats.set('taxon:'+c.k,{trail:c.trail,totals:v});
    const title=taxonomyPath(c.trail)+' · '+rateText(v)+' · '+summary(v);
    return `<div class="tx-taxon" data-taxon="${c.k}">
      <button class="tx-title" data-inspect="${c.k}">${esc(c.label)}</button>
      <canvas class="tx-marks" tabindex="0" role="button" aria-label="${esc(title)}. Arrow keys browse species. Enter opens details."></canvas>
      <button class="tx-impact" tabindex="-1" data-inspect="${c.k}" aria-label="${esc(title)}">
        ${gap(v)}${rateCells(v)}</button>
    </div>`;
  }
  // Mark area is deliberately unequal. Only the trailing bars encode fractions.
  function paint(canvas,w,c,colors){
    const scale=window.devicePixelRatio||1;
    const points=[], bands=[];
    let x=0,y=0;
    for(const ids of clusters(c)){
      const role=records[ids[0]].role;
      if(!role){
        if(x>w*.55){y+=12;x=0;}
        const step=Math.max(2,Math.min(8,Math.sqrt(16*(w-x)/ids.length)));
        const cols=Math.max(1,Math.floor((w-x)/step)),lines=Math.ceil(ids.length/cols);
        const offset=Math.max(0,6-lines*step/2);
        ids.forEach((t,i)=>points.push({t,x:x+(i%cols+.5)*step,y:y+offset+(Math.floor(i/cols)+.5)*step,
                                         size:step,cols}));
        continue;
      }
      if(x&&x+10*ids.length>w){x=0;y+=12;}
      let a=x;
      for(const t of ids){
        const size=records[t].selected?12:8;
        if(x+size>w){bands.push({a,x,y,role});x=a=0;y+=12;}
        points.push({t,x:x+size/2,y:y+6,size,cols:1});x+=size;
      }
      bands.push({a,x,y,role});x+=3;
    }
    let h=12;
    for(const p of points)h=Math.max(h,p.y+p.size/2);
    h=Math.ceil(h);
    canvas.width=Math.round(w*scale);
    canvas.height=Math.round(h*scale);
    canvas.style.height=h+'px';
    canvas.points=points;
    const g=canvas.getContext('2d');
    g.scale(canvas.width/w,canvas.height/h);
    for(const {a,x,y,role} of bands){
      g.fillStyle=role==='ID'?'#d3eeeb':'#fae2cf';
      g.beginPath();g.roundRect(a,y,x-a,12,3);g.fill();
    }
    for(const {x,y,t,size} of points){
      const s=records[t];
      g.fillStyle=colors[part(t)];
      g.beginPath();
      if(!s.placed){
        g.rect(x-size*.31,y-size*.31,size*.62,size*.62);
      }else if(s.selected){
        g.moveTo(x,y-5);g.lineTo(x+5,y);g.lineTo(x,y+5);g.lineTo(x-5,y);
      }else g.arc(x,y,size*.35,0,2*Math.PI);
      g.fill();
    }
  }
  function resize(){
    const columns=[...tree.querySelectorAll('canvas')].map(c=>[c,c.getBoundingClientRect().width]);
    const style=getComputedStyle(tx), colors=['id','id','od','od','rest','unmapped'].map(k=>style.getPropertyValue('--'+k).trim());
    for(const [canvas,w] of columns)if(w)paint(canvas,w,lookup.get(canvas.parentElement.dataset.taxon),colors);
  }
  let previousWidth;
  new ResizeObserver((_,observer)=>{
    if(!tree.isConnected){observer.disconnect();return;}
    if(previousWidth!==tree.clientWidth){previousWidth=tree.clientWidth;resize();}
  }).observe(tree);
  function draw(){
    hideTip();cardStats.clear();results.hidden=true;
    const linkedOption=scopeSelect.querySelector('option[value^="branch:"]');
    if(linkedOption&&!linkedOption.selected)linkedOption.remove();
    const scope=taxa.filter(c=>withinScope(idx,c.branch,scopeSelect.value)).flatMap(c=>c.all.map(t=>records[t]));
    const sets=Object.fromEntries(speciesScopes.map(s=>[s.id,scope.filter(s.match)]));
    syncScope(subset.value);
    const note=picker(sets);
    q('#species-note').innerHTML=esc(note)+' <a href="#view=annotations&subset='+subset.value+(scopeSelect.value?'&branch='+encodeURIComponent(scopeSelect.value):'')+'">Annotations ↗</a>';
    members=new Set(sets[subset.value].map(s=>s.ncbi_taxid));
    for(const c of taxa)c.ids=c.all.filter(t=>members.has(t));
    const nodes=taxa.filter(c=>c.ids.length),v=tally(nodes);
    q('.tx-overview').innerHTML=`<div>${gap(v)}${rateCells(v,true)}</div>
      <div><b>${esc(summary(v))}</b><small>${matrixQuantity(nodes.length,'taxa')} · ${breakdown(v)}</small>
        <small>${esc(mappingNote(v))}</small></div>`;
    if(!v.total){tree.innerHTML='<p>No species in this subset and taxonomy filter.</p>';return;}
    const byDivision=new Map();
    for(const c of nodes){
      if(!byDivision.has(c.division))byDivision.set(c.division,[]);
      byDivision.get(c.division).push(c);
    }
    tree.classList.toggle('tx-wide',byDivision.size>1);
    const fraction=v=>v.held/v.total;
    tree.innerHTML=[...byDivision].map(([division,list])=>{
      const totals=tally(list),domain=domains[list[0].domain].label,name=divisions[division].label;
      cardStats.set('division:'+division,{trail:[domain,name],totals});
      const rows=list.map(c=>[c,tally([c])]);
      if(sort.selectedIndex)rows.sort((a,b)=>fraction(b[1])-fraction(a[1]));
      return `<section class="tx-group domain-name" data-domain="${esc(domain)}" data-division="${division}">
        <button class="tx-parent" data-scope="division:${division}">
          <span>${domain!==name?esc(domain)+' › ':''}<b>${esc(name)}</b>
            <small>${matrixQuantity(list.length,'taxa')}</small></span>
          ${rateCells(totals,true)}
        </button>
        ${rows.map(([c,v])=>taxonRow(c,v)).join('')}
      </section>`;
    }).join('');
    resize();
  }
  const pathParts=trail=>`${esc(taxonomyPath(trail.slice(0,-1)))} <span aria-hidden="true">›</span> <b>${esc(trail.at(-1))}</b>`;
  const entry=species;
  const chip=t=>`<button data-spec="${t}">${esc(entry(t).label)}</button>`;
  function detail(title,body) {
    hideTip();
    q('article').innerHTML=`<h3 id="tx-title">${esc(title)}</h3>${body}`;
    dialog.showModal();
    dialog.scrollTop=0;
  }
  function inspect(k){
    const c=lookup.get(k),data=def.taxa[k];
    const v=tally([c]);
    const mapping=ids=>ids.map(id=>ncbi(id,def.ncbi_taxa[id])).join(' · ');
    const notes=def.metadata.nodes['taxon:'+k]?.notes||[];
    const descriptions=notes.length?notes.map(note=>note.description):[data.description];
    detail(c.label,`<p class="tx-path">${pathParts(c.trail)}</p>${descriptions.map(text=>'<p>'+esc(text)+'</p>').join('')}
      <p><b>${esc(rateText(v))}</b><br>${esc(summary(v))}<small>${breakdown(v)}</small><small>${esc(mappingNote(v))}</small></p>
      <details class="tx-list"><summary>Species in the tree · ${num(c.ids.length)}</summary>
        ${clusters(c).map(set=>{
          const s=records[set[0]];
          return `<h4>${s.role?s.role+' · '+(records[s.owner].radius?records[s.owner].radius+' Myr':'species only'):'Not reserved'}</h4>
          <div class="tx-chips">${set.map(chip).join('')}</div>`;
        }).join('')}
      </details>
      ${c.decision?.reason?'<p>'+esc(c.decision.reason)+'</p>':''}
      <b>Examples in this view</b><div class="tx-chips">${[...new Set([...def.representatives[k].map(e=>e.ncbi_taxid).filter(t=>members.has(t)),...c.ids])].slice(0,12).map(chip).join('')}</div>
      <details class="tx-mapping"><summary>NCBI mapping</summary><p>${data.ncbi_include.length?mapping(data.ncbi_include):'Explicit species assignments.'}</p>
        ${data.ncbi_exclude.length?'<p>Assigned to other taxa · '+mapping(data.ncbi_exclude)+'</p>':''}</details>
      <h4>Annotation coverage · ${matrixQuantity(c.ids.length,'species')}</h4>
      <small>Species with T1–3 evidence, counted once per class ${hasReferenceRelease?'on the project reference':'across assemblies'}. ID and OD include reserved relatives. Without a TimeTree match, the radius cannot be checked.</small>
      <table><thead><tr><th>Class</th><th>ID</th><th>OD</th><th>Outside<br>all radii</th><th>No TimeTree<br>match</th><th>Total</th></tr></thead><tbody>
      ${fields.map(f=>{
        const ns=[0,0,0,0];
        for(const t of c.ids)if(best(t,f)){
          const i=part(t);
          ns[i<4?Math.floor(i/2):i-2]++;
        }
        return '<tr><th>'+className(f)+'</th>'+[...ns,ns.reduce((a,b)=>a+b,0)].map(v=>'<td>'+num(v)+'</td>').join('')+'</tr>';
      }).join('')}</tbody></table>`);
  }
  function showSpecies(t){
    const m=entry(t),s=records[t],c=lookup.get(m.taxon_id);
    const shown=relatives(t);
    const notes=def.metadata.nodes['species:'+t]?.notes||[];
    detail(m.label,`<em>${esc(m.name)}</em> · ${ncbi(t)}
      ${notes.map(note=>'<p>'+esc(note.description)+'</p>').join('')}
      <p><button class="tx-path" data-inspect="${c.k}">${pathParts(c.trail)} <span aria-hidden="true">↗</span></button></p>
      <b>${status(t)}</b>
      ${s?.owner?`<p>Reserved for evaluation. Held out of gLM pretraining and head training. ${focal(t)?
        (s.radius?s.radius+' Myr radius · '+matrixQuantity(shown.length,'relatives')+' shown':'Only this species is reserved by this selection.') :
        'Inside the '+records[s.owner].radius+' Myr reservation radius of '+chip(s.owner)+'.'}</p>`:''}
      ${shown.length?`<details><summary>Reserved relatives shown in the tree</summary><div class="tx-chips">${shown.map(chip).join('')}</div></details>`:''}
      ${s.selected?`<p>Nearest dated species with ${hasReferenceRelease?'original provider labels':'annotations'} outside all reservations · ${chip(s.nearest)}. ${s.similar?'Similar distance to':'Distance differs from'} ${chip(s.peer)}.</p>`:''}
      ${!s.placed?'<p>This species is not reserved. Without a TimeTree match we cannot tell whether it falls inside a reservation radius.</p>':''}
      <h4>Strongest annotation evidence${hasReferenceRelease?' on the project reference':''}</h4>
      ${hasReferenceRelease?'<p>'+esc(referenceStatus(s))+'</p>':!s.annotated?'<p>Included through published evaluations. No usable T1–3 labels.</p>':''}
      <small>Choose a class to see providers and assemblies in Annotations.</small>
      <div class="tx-links">${fields.map(f=>`<a data-class="${f}" href="${annot(t,f)}">${className(f)} <b data-swatch="${best(t,f)||''}">${best(t,f)||'—'}</b></a>`).join('')}</div>`);
  }
  function reveal(c,t){
    if(!withinScope(idx,c.branch,scopeSelect.value)){
      scopeSelect.value='';
      draw();
    }
    const row=tree.querySelector('[data-taxon="'+c.k+'"]');
    const el=row?.querySelector(t?'canvas':'.tx-title');
    if(el&&t)el.current=el.points.findIndex(p=>p.t===t);
    if(el){
      el.scrollIntoView({block:'center'});
      el.focus({preventScroll:true});
    }
  }
  const cursor=document.createElement('span');
  cursor.className='tx-cursor';cursor.hidden=true;
  tx.append(cursor);
  let preview;
  function hideTip(){
    tip.hidden=cursor.hidden=true;
    preview?.removeAttribute('aria-describedby');
    preview=null;
  }
  function showTip(anchor,html,point,clientX){
    if(preview!==anchor){
      preview?.removeAttribute('aria-describedby');
      preview=anchor;
      anchor.setAttribute('aria-describedby','tx-tip');
    }
    const a=anchor.getBoundingClientRect(),area=tx.getBoundingClientRect();
    const x=point?a.left+point.x:clientX??(a.left+a.width/2);
    const y=point?a.top+point.y:a.top, bottom=point?y:a.bottom;
    cursor.hidden=!point;
    if(point)cursor.style.cssText='left:'+(x-area.left)+'px;top:'+(y-area.top)+'px;width:'+(point.size+4)+'px';
    tip.innerHTML=html;
    tip.hidden=false;
    const w=tip.offsetWidth,h=tip.offsetHeight;
    tip.style.left=Math.max(6,Math.min(x-w/2,document.documentElement.clientWidth-w-6))-area.left+'px';
    tip.style.top=(y>=h+18?y-h-10:Math.max(6,Math.min(bottom+10,innerHeight-h-6)))-area.top+'px';
  }
  function peekCard(anchor,clientX){
    if(preview===anchor||dialog.open)return;
    const {trail,totals}=cardStats.get(anchor.dataset.scope||'taxon:'+anchor.dataset.inspect);
    showTip(anchor,`<div class="tx-path">${pathParts(trail)}</div>
      <div class="tx-tip-stats">${rateCells(totals,true)}<p>${esc(summary(totals))}</p>
      <small>${esc(breakdown(totals))}</small></div>`,null,clientX);
  }
  function peek(b,i){
    const point=b?.points?.[i];
    if(!point||dialog.open){hideTip();return;}
    if(preview===b&&b.current===i)return;
    b.current=i;
    const t=point.t,s=records[t],origin=records[s.owner];
    const c=lookup.get(species(t).taxon_id);
    const radius=origin?.radius?origin.radius+' Myr':'Species only';
    const note=origin?(focal(t)?radius+' · '+matrixQuantity(relatives(t).length,'relatives')+' shown':
      radius+' · '+label(s.owner)):'';
    showTip(b,`<strong class="tx-tip-name">${esc(label(t))}</strong>
      ${label(t)!==species(t).name?'<em>'+esc(species(t).name)+'</em>':''}
      <div class="tx-path">${pathParts(c.trail)}</div>
      <span class="tx-tip-status" data-role="${s.role||''}">${esc(status(t)+(note?' · '+note:''))}</span>
      <div class="tx-tip-evidence">${fields.map(f=>{
        const tier=best(t,f)||'';
        return `<span>${className(f)} <b data-swatch="${tier}">${tier||'—'}</b></span>`;
      }).join('')}</div>`,point);
  }
  function hit(e){
    const b=e.target;
    if(!b.points)return -1;
    let closest=-1,distance=Infinity;
    for(let i=0;i<b.points.length;i++){
      const p=b.points[i],d=(p.x-e.offsetX)**2+(p.y-e.offsetY)**2;
      if(d<distance&&d<=Math.max(32,p.size**2)){distance=d;closest=i;}
    }
    return closest;
  }
  const cardTarget='.tx-title,.tx-impact,.tx-parent';
  function previewPointer(e){
    if(e.pointerType==='touch')return;
    if(e.target.points){peek(e.target,hit(e));return;}
    const anchor=e.target.closest(cardTarget);
    if(anchor)peekCard(anchor,e.clientX);
    else hideTip();
  }
  tree.onpointerover=tree.onpointermove=previewPointer;
  tree.onpointerout=e=>{if(!preview?.contains(e.relatedTarget))hideTip();};
  tree.onclick=e=>{
    if(e.target.points){
      const i=hit(e);
      if(i>=0)showSpecies(e.target.points[i].t);
      else inspect(e.target.parentElement.dataset.taxon);
    }
  };
  tree.addEventListener('focusin',e=>{
    if(!e.target.matches(':focus-visible'))return;
    if(e.target.points)peek(e.target,e.target.current||0);
    else if(e.target.matches(cardTarget))peekCard(e.target);
  });
  tree.addEventListener('focusout',hideTip);
  tree.onkeydown=e=>{
    if(e.key==='Escape')hideTip();
    const b=e.target,i=b.current||0,row=b.points?.[i];
    if(!row)return;
    if(e.key==='Enter'||e.key===' '){e.preventDefault();showSpecies(row.t);return;}
    const next={ArrowLeft:i-1,ArrowRight:i+1,ArrowUp:i-row.cols,ArrowDown:i+row.cols,Home:0,End:b.points.length-1}[e.key];
    if(next!=null){e.preventDefault();peek(b,Math.min(Math.max(next,0),b.points.length-1));}
  };
  const examples=new Map(Object.values(def.representatives).flat().map(e=>[e.ncbi_taxid,e]));
  function matches(value){
    const hits=[];
    function add(names,rank,attr,title,note){
      const text=names.map(n=>String(n||'').toLowerCase());
      if(text.some(n=>n.includes(value)))hits.push({
        score:rank+(text.includes(value)?0:text.some(n=>n.startsWith(value))?10:20),attr,title,note});
    }
    for(const c of taxa)if(c.ids.length)add([c.label],0,'data-inspect="'+c.k+'"',c.label,'Taxon · '+divisions[c.division].label);
    for(const t of members){
      const r=species(t),c=lookup.get(r.taxon_id),example=examples.get(t);
      add([r.name,r.label,t,example?.display_ncbi_taxid,r.alias],example?.tier||3,'data-spec="'+t+'"',r.label,
          (r.name!==r.label?r.name+' · ':'')+c.label);
    }
    return hits.sort((a,b)=>a.score-b.score).slice(0,10).map(h=>
      `<button ${h.attr}>${esc(h.title)} <small>${esc(h.note)}</small></button>`).join('');
  }
  search.onfocus=search.oninput=()=>{
    const value=search.value.trim().toLowerCase();
    results.hidden=!value;
    if(value)results.innerHTML=matches(value)||'No match in the tree';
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
    const {scope,home,inspect:k,spec}=b.dataset;
    if(b.matches('.tx-parent,[data-home]')){
      scopeSelect.value=scope||'';
      syncTaxonomyScope(scopeSelect.value);
      draw();
      q('.tx-frame').scrollIntoView({block:'nearest'});
    }else if(k||spec){
      if(results.contains(b)){
        search.value='';results.hidden=true;
        const m=spec&&entry(Number(spec));
        reveal(lookup.get(k||m.taxon_id),Number(spec));
      }
      if(k)inspect(k);else{
        const t=Number(spec);
        if(!members.has(t)){
          if(!speciesScopes.find(s=>s.id===subset.value).match(records[t]))subset.value='all';
          scopeSelect.value='';draw();reveal(lookup.get(records[t].taxon_id),t);
        }
        showSpecies(t);
      }
    }
  };
  scopeSelect.onchange=()=>{syncTaxonomyScope(scopeSelect.value);draw();};
  for(const select of [sort,subset])select.onchange=()=>draw();
  const legacy=state.taxon||state.clade||state.unit,selected=lookup.get(def.redirects.taxa[legacy]||legacy);
  restoreTaxonomyScope(scopeSelect,state.branch||'',def);
  draw();
  const taxid=Number(state.ncbi_taxid||state.taxid);
  const mapped=records[taxid]?taxid:[...examples.values()].find(e=>e.display_ncbi_taxid===taxid)?.ncbi_taxid;
  if(mapped){
    if(!members.has(mapped)){subset.value='all';scopeSelect.value='';draw();}
    reveal(lookup.get(species(mapped).taxon_id),mapped);
    showSpecies(mapped);
  }
  else if(selected?.ids.length){reveal(selected);inspect(selected.k);}
}
