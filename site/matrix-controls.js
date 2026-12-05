"use strict";

const matrixViews=[
  {id:"mixed",label:"Species + Clade",note:"Human, mouse, maize, rice, Arabidopsis, soybean, tomato and E. coli get separate rows when present. Other species stay within their clade, the taxonomy level directly above species."},
  {id:"clades",label:"Clade",note:"One row per clade, the taxonomy level directly above species. Each cellular clade has an ID and an OD selection."},
  {id:"allSpecies",label:"Species",note:"One row per identified species."}
];
const matrixColumns=[
  {id:"grouped",label:"Training data",note:"Data types a task can inform, grouped by training stage."},
  {id:"individual",label:"Genomic features",note:"Individual features or sequence properties tested, such as CDS or context length."}
];

const matrixNumber=n=>n.toLocaleString("en-US");
function matrixQuantity(n,unit){
  return matrixNumber(n)+" "+(n===1&&unit!=="species"?unit.slice(0,-1):unit);
}
// Keep the option values stable for saved URLs, browser history and native pickers.
function countOptions(select,options,counts,unit){
  for(const spec of options){
    const option=[...select.options].find(o=>o.value===spec.id);
    option.value=spec.id;
    option.textContent=spec.label+" · "+matrixQuantity(counts[spec.id],unit);
    option.dataset.note=spec.note;
  }
  return options.find(spec=>spec.id===select.value).note;
}
function rowNote(view,rows){
  const children=rows.filter(r=>r.child).length,other=rows.filter(r=>!r.ids.length).length;
  return matrixViews.find(v=>v.id===view).note+
    (other?" Includes "+matrixQuantity(other,"rows")+" for unspecified species or other records.":"")+
    (children?" Count includes "+matrixQuantity(children,"rows")+" under expanded groups.":"");
}
function matrixNotes(container,items){
  container.replaceChildren(...items.map(([name,description,id])=>{
    const item=document.createElement('span'),heading=document.createElement('b');
    if(id)item.id=id;
    heading.textContent=name;
    item.append(heading,' ',description);
    if(name==='Rows'){
      const link=document.createElement('a');
      link.href='#view=taxonomy';link.textContent='Taxonomy ↗';link.target='_blank';link.rel='noopener';
      item.append(' ',link);
    }
    return item;
  }));
}

const speciesScopes=[
  {id:"all",label:"All reviewed",note:"All species reviewed for annotations, including those outside the genome pool.",match:s=>!s.screenOnly},
  {id:"ref",label:"In published evaluations",note:"Species in the Evaluations catalog, regardless of training or holdout status.",match:s=>s.ref},
  {id:"focal",label:"ID + OD focal",note:"Species chosen for development (ID) or final evaluation (OD).",match:s=>s.owner===s.ncbi_taxid},
  {id:"supplement",label:"Selected relatives",note:"Already reserved relatives used for specific features. They remain in the Relatives columns.",match:s=>!!s.supplement},
  {id:"held",label:"All reserved",note:"Both training stages exclude these species. Includes relatives from the wider genome screen.",match:s=>s.owner},
  {id:"ID",label:"ID + relatives",note:"Development species and relatives excluded with them.",match:s=>s.role==='ID'},
  {id:"OD",label:"OD + relatives",note:"Final evaluation species and relatives excluded with them.",match:s=>s.role==='OD'},
  {id:"retained",label:"gLM training candidates",note:"Reviewed, dated DNA candidates, including unlabeled species. No training mixture is fixed.",match:s=>s.genome&&!s.owner},
  {id:"head",label:"Head candidates · T1",note:"Retained species with counted T1 windows for at least one feature. Select a cell to check that feature.",match:s=>s.genome&&!s.owner&&Object.values(s.features).some(items=>items.some(e=>e.cat==="T1"&&e.t>0&&e.assembly))},
  {id:"headPlus",label:"Head candidates · T1 + T2",note:"Comparison pool with counted T1 or T2 windows in at least one class. Includes the T1 candidates.",match:s=>s.genome&&!s.owner&&Object.values(s.features).some(items=>items.some(e=>inTier(e,"T12")&&e.t>0&&e.assembly))},
  {id:"unplaced",label:"No TimeTree placement",note:"No verified species placement. Includes viral references outside the cellular policy.",match:s=>!s.placed}
];
// Each reviewed species belongs to exactly one column. Filter rows can overlap.
const scopeParts=["ID focal","ID relatives","OD focal","OD relatives","Training candidates","Outside genome pool"];
function scopePart(s){
  if(s.owner)return (s.role==="OD"?2:0)+(s.owner===s.ncbi_taxid?0:1);
  return s.genome?4:5;
}
function speciesSummary(id,items,defaultNote){
  const totals=scopeParts.map(()=>0);
  for(const s of items)totals[scopePart(s)]++;
  const [i,ir,o,orr,candidates,outside]=totals,n=matrixNumber;
  if(id==="all"||id==="ref"){
    const name=id==="all"?"Reviewed for annotations":"In the Evaluations catalog";
    return name+" · "+n(i+ir+o+orr)+" reserved · "+matrixQuantity(candidates,"training candidates")+" · "+n(outside)+" outside the genome pool.";
  }
  if(id==="focal")return n(i)+" chosen for development (ID) and "+n(o)+" for final evaluation (OD).";
  if(["held","ID","OD"].includes(id)){
    const name={held:"focal",ID:"development",OD:"final evaluation"}[id];
    return n(i+o)+" "+name+" species and "+matrixQuantity(ir+orr,"relatives")+" excluded from training · "+n(items.filter(s=>s.screenOnly).length)+" relatives have only genome-screen data.";
  }
  return defaultNote;
}
function speciesPicker(container){
  const select=container.querySelector('select');
  // Native fallback for browsers without top-layer popovers.
  if(!('showPopover' in HTMLElement.prototype))return sets=>updateSelect(sets);
  select.hidden=true;
  const trigger=document.createElement('button'),menu=document.createElement('div');
  trigger.type="button";
  trigger.className="scope-trigger";
  trigger.setAttribute("popovertarget","scope-menu");
  trigger.setAttribute("aria-haspopup","listbox");
  trigger.setAttribute("aria-describedby","species-note");
  menu.id="scope-menu";
  menu.popover="auto";
  menu.innerHTML=`<div class="scope-head">
    <div class="scope-intro"><strong>Species included</strong> Each species counts once per row. Filters can overlap.</div>
    <div class="scope-line" aria-hidden="true"><div class="scope-name">Filter <b>Total</b></div>
      <div class="scope-parts"><b>ID · development</b><b>OD · final</b><b>Not reserved</b>
        <span>Focal</span><span>Relatives</span><span>Focal</span><span>Relatives</span><span>In<br>pool</span><span>Outside<br>pool</span>
      </div></div></div>
    <div role="listbox" aria-label="Species included"></div>`;
  const list=menu.querySelector('[role=listbox]');
  const buttons=speciesScopes.map(spec=>{
    const item=document.createElement('button');
    item.type="button";
    item.className="scope-line";
    item.dataset.scope=spec.id;
    item.setAttribute("role","option");
    item.tabIndex=-1;
    item.onclick=()=>{
      select.value=spec.id;
      menu.hidePopover();
      select.dispatchEvent(new Event('change',{bubbles:true}));
      trigger.focus({preventScroll:true});
    };
    list.append(item);
    return item;
  });
  container.querySelector('label').htmlFor=trigger.id='scope-toggle';
  container.append(trigger,menu);
  let cleanup;
  menu.addEventListener("toggle",()=>{
    cleanup?.abort();
    if(!menu.matches(':popover-open'))return;
    const position=()=>{
      const r=trigger.getBoundingClientRect(),space=innerHeight-r.bottom-12,above=r.top-12;
      const below=space>=Math.min(menu.scrollHeight,above);
      menu.style.maxHeight=Math.min(innerHeight-16,Math.max(250,below?space:above))+'px';
      menu.style.left=Math.max(8,Math.min(r.left,document.documentElement.clientWidth-menu.offsetWidth-8))+'px';
      menu.style.top=Math.max(8,Math.min(below?r.bottom+4:r.top-menu.offsetHeight-4,innerHeight-menu.offsetHeight-8))+'px';
    };
    position();
    focusItem(select.selectedIndex);
    cleanup=new AbortController();
    for(const event of ['resize','scroll'])window.addEventListener(event,()=>{
      if(menu.isConnected&&menu.matches(':popover-open'))position();
      else cleanup.abort();
    },{signal:cleanup.signal});
  });
  function focusItem(i){
    const item=buttons[i];
    item.focus({preventScroll:true});
    menu.scrollTop=Math.min(menu.scrollTop,item.offsetTop-menu.firstElementChild.offsetHeight);
    menu.scrollTop=Math.max(menu.scrollTop,item.offsetTop+item.offsetHeight-menu.clientHeight);
  }
  trigger.onkeydown=e=>{
    if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();trigger.click();}
  };
  list.onkeydown=e=>{
    const i=buttons.indexOf(document.activeElement);
    const next={ArrowDown:Math.min(i+1,buttons.length-1),ArrowUp:Math.max(0,i-1),Home:0,End:buttons.length-1}[e.key];
    if(next!=null){e.preventDefault();focusItem(next);}
    if(e.key==='Tab'){menu.hidePopover();trigger.focus({preventScroll:true});}
  };
  function updateSelect(sets){
    const note=countOptions(select,speciesScopes,Object.fromEntries(speciesScopes.map(o=>[o.id,sets[o.id].length])),'species');
    return speciesSummary(select.value,sets[select.value],note);
  }
  return sets=>{
    const note=updateSelect(sets);
    trigger.textContent=select.selectedOptions[0].textContent;
    trigger.setAttribute('aria-label','Species included, '+trigger.textContent);
    speciesScopes.forEach(({id,label,note},i)=>{
      const item=buttons[i],parts=scopeParts.map(()=>0);
      for(const s of sets[id])parts[scopePart(s)]++;
      const total=matrixNumber(sets[id].length);
      item.setAttribute("aria-selected",String(id===select.value));
      item.setAttribute("aria-label",label+", "+total+" species. "+note+" "+parts.map((n,j)=>scopeParts[j]+" "+n).join(", "));
      item.innerHTML=`<span class="scope-name">${label}<b>${total}</b><small>${note}</small></span>
        <span class="scope-parts">${parts.map((n,j)=>`<span data-part="${n?j:'empty'}" title="${scopeParts[j]} · ${n}">${n?matrixNumber(n):'–'}</span>`).join('')}</span>`;
    });
    return note;
  };
}
