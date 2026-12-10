"use strict";

const branchLayout={id:"branches",label:"Branch",note:"Each row counts clades assigned directly to that branch. Expand a branch to see its clades."};
const matrixViews=[
  {id:"mixed",label:"Species + Clade",note:"Human, mouse, maize, rice, Arabidopsis, soybean, tomato and E. coli get separate rows when present. Other species stay within their clade, the taxonomy level directly above species."},
  {id:"clades",label:"Clade",note:"One row per clade, the taxonomy level directly above species."},
  {id:"allSpecies",label:"Species",note:"One row per identified species."},
  branchLayout
];
const matrixView=id=>matrixViews.find(v=>v.id===id);
function withRowLayout(params,view,defaultView){
  if(view===defaultView)params.delete('taxonDetail');
  else params.set('taxonDetail',view);
  return params;
}
function syncRowLayout(view,defaultView){
  history.replaceState(null,'','#'+withRowLayout(new URLSearchParams(location.hash.slice(1)),view,defaultView));
}
const matrixColumns=[
  {id:"grouped",label:"Training data",note:"Data types a task can inform, grouped by training stage."},
  {id:"individual",label:"Genomic features",note:"Project annotation classes, plus other elements and whole sequence. Task details show the source feature and scored target."}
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
  return matrixView(view).note+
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

const annotationSpecies={id:"all",label:"All species",
  note:"Species with T1–3 annotations on an identified reference or a published evaluation. Each species counts once.",
  match:()=>true};
const speciesScopes=[
  annotationSpecies,
  {id:"selected",label:"ID & OD selections",note:"Whole species chosen for development (ID) or final evaluation (OD).",match:s=>s.selected},
  {id:"reserved",label:"All reserved species",note:"Held out of gLM pretraining and head training to protect evaluation. Includes ID and OD selections and relatives within their TimeTree radii.",match:s=>s.owner},
  {id:"unplaced",label:"No TimeTree match",note:"No verified divergence date. These species count in coverage but cannot be assessed against a radius.",match:s=>!s.placed},
  {id:"evalOnly",label:"Published evaluations only",note:"Species in published evaluations without a usable T1–3 annotation for any of the twelve classes.",match:s=>!s.annotated}
];
let speciesScope="all";
function initialScope(params,t){
  const requested=params.get("subset")||speciesScope;
  const s=speciesScopes.find(x=>x.id===requested);
  return s&&(!t||s.match(t))?requested:'all';
}
function syncScope(id){
  speciesScope=id;
  const params=new URLSearchParams(location.hash.slice(1));
  if(id==='all')params.delete('subset');
  else params.set('subset',id);
  // Remove a stale deep link if the newly chosen subset hides its species.
  for(const key of ['taxid','ncbi_taxid','species']){
    const s=annotationRecords[params.get(key)];
    if(s&&!speciesScopes.find(x=>x.id===id).match(s))params.delete(key);
  }
  history.replaceState(null,'','#'+params);
}
const scopeParts=["ID selected","ID relatives","OD selected","OD relatives","Not reserved"];
function scopePart(s){
  return s.owner?(s.role==="OD"?2:0)+(s.selected?0:1):4;
}
function speciesStatus(s){
  return s.selected?s.role+' · '+(s.role==='OD'?'final evaluation':'development'):
    s.role?s.role+' · reserved relative':!s.placed?'Not reserved · no TimeTree match':'Not reserved';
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
      <div class="scope-parts"><b>ID · development</b><b>OD · final</b><b>Not<br>reserved</b>
        <span>Selected</span><span>Relatives</span><span>Selected</span><span>Relatives</span>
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
    return note;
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
