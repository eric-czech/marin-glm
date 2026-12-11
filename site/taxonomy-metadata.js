"use strict";

function taxonomyScopeCue(metadata,node,esc){
  const notes=metadata.nodes[node]?.notes;
  if(!notes?.length)return '';
  const description=esc(notes.map(note=>note.description).join(' '));
  const glyph=notes.some(note=>note.type==='label_exception')?'*':'·';
  return `<sup class="taxonomy-scope-cue" role="img" tabindex="0" aria-label="${description}" data-taxonomy-note="${description}">${glyph}</sup>`;
}

function bindTaxonomyNotes(){
  const tip=document.createElement('div');
  tip.className='taxonomy-scope-tip';tip.setAttribute('role','tooltip');tip.hidden=true;
  document.body.append(tip);
  let anchor=null;
  const hide=()=>{tip.hidden=true;anchor=null;};
  function show(event){
    const target=event.target.closest?.('[data-taxonomy-note]');
    if(!target||target===anchor)return;
    anchor=target;
    tip.textContent=target.dataset.taxonomyNote;
    tip.hidden=false;
    const from=target.getBoundingClientRect(),box=tip.getBoundingClientRect();
    tip.style.left=Math.max(8,Math.min(from.left,innerWidth-box.width-8))+'px';
    tip.style.top=(from.bottom+box.height+8>innerHeight?
      Math.max(8,from.top-box.height-6):from.bottom+6)+'px';
  }
  function leave(event){
    if(anchor===event.target&&!anchor?.contains(event.relatedTarget))hide();
  }
  document.addEventListener('pointerover',show);
  document.addEventListener('pointerout',leave);
  document.addEventListener('focusin',show);
  document.addEventListener('focusout',leave);
  document.addEventListener('keydown',event=>{if(event.key==='Escape')hide();});
  document.addEventListener('scroll',hide,true);
}
