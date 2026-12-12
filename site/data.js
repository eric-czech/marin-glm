"use strict";

function renderData(root,esc){
  const num=matrixNumber;
  const compact=new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3});
  const exact=annotationAtlas.referenceRelease!=null;
  const count=(x,unit)=>{
    const label=(exact?'':'Approximately ')+num(x)+' '+unit+(x===1?'':'s');
    return `<td aria-label="${label}" title="${label}">${compact.format(x)}</td>`;
  };
  const {divisions,metadata}=annotationAtlas.taxonomy;
  const volumes=annotationAtlas.volumes;
  const divisionIds=Object.keys(divisions);
  const dataWidths=[8192,131072,1048576];
  const groupsForDisplay=[
    ['Derived evaluations','evalTier',[['ID','ID + relatives'],['OD','OD + relatives']]],
    ['Potential training','trainTier',[['outside','Has TimeTree match'],['unmapped','No TimeTree match']]]
  ];
  const valid=n=>Number.isSafeInteger(n)&&n>=0;
  const exactRow=v=>v&&valid(v.species)&&valid(v.total_species)&&v.species<=v.total_species&&
    dataWidths.every(w=>Array.isArray(v.counts?.[w])&&v.counts[w].length===2&&v.counts[w].every(valid));
  if(exact&&!groupsForDisplay.every(([,control,rows])=>rows.every(([id])=>
    (control==='evalTier'?[1,2]:[2,3]).every(tier=>{
      const v=volumes?.[id]?.[tier];
      return exactRow(v)&&divisionIds.every(division=>exactRow(v.by_division?.[division]));
    })))){
    root.innerHTML='<p role="alert">Reference window totals are incomplete for this release.</p>';
    return;
  }
  const choices=(name,title,values,labels,initial)=>`<fieldset><legend>${title}</legend><div>
    ${values.map((v,i)=>`<label><input type="radio" name="${name}" value="${v}" ${v===initial?'checked':''}><span>${labels[i]}</span></label>`).join('')}
    </div></fieldset>`;
  root.innerHTML=`<section class="volume">
    <form>
      ${choices('width','Window size (bp)',dataWidths,dataWidths.map(num),8192)}
      ${choices('evalTier','Derived evaluation evidence',[1,2],['T1','T1 + T2'],2)}
      ${choices('trainTier','Potential training evidence',[2,3],['T1 + T2','T1 + T2 + T3'],3)}
    </form>
    <div class="volume-table" aria-live="polite"></div>
    <p>Expand a row to see counts by <a href="#view=taxonomy">Division</a>. The species column counts ${exact?'species with qualifying reference windows':'species with evidence at the selected cutoff'}. For non-reserved species, a TimeTree match establishes that they fall outside the reservation radii.</p>
    <p><b>Counting windows.</b> Divide each chromosome or contig into non-overlapping windows. Count a window once if any qualifying annotation overlaps it, across all providers and feature classes. Count one token per base, including flanking DNA. Keep short final windows at their actual length.</p>
    ${exact?'':`<p><b>Estimating totals.</b> Count directly where all qualifying annotations have been checked against the primary assembly. For the rest, adjust the previous estimates using the measured change on comparable species. Few completed species required liftover, so those estimates are less certain. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/data.md#data-page">Method and limitations ↗</a></p>
    <p class="volume-note"></p>`}
  </section>`;
  const form=root.querySelector('form');
  const table=root.querySelector('.volume-table');
  const expanded=new Set();
  const metrics=(summary,width)=>[summary.species,summary.total_species,...summary.counts[width]];
  const combined=(rows)=>rows.reduce((a,b)=>a.map((value,i)=>value+b[i]));
  const cells=([species,all,windows,tokens])=>`<td>${num(species)} <small>of ${num(all)}</small></td>${count(windows,'window')}${count(tokens,'token')}`;
  function dataRow(id,label,values,groups,width,subtotal=false){
    return `<tbody><tr class="volume-parent${subtotal?' volume-subtotal':''}" data-group="${id}"><th scope="row">
      <button type="button" class="volume-toggle" data-toggle="${id}" aria-expanded="${expanded.has(id)}" aria-controls="volume-${id}-taxa">${label}</button></th>
      ${cells(values)}</tr></tbody>
      <tbody class="volume-breakdown" id="volume-${id}-taxa"${expanded.has(id)?'':' hidden'}>
      ${divisionIds.map(division=>`<tr data-taxon="${esc(division)}"><th scope="row">${esc(divisions[division].label)}${taxonomyScopeCue(metadata,'division:'+division,esc)}</th>${cells(combined(groups.map(g=>metrics(g.by_division[division],width))))}</tr>`).join('')}</tbody>`;
  }
  const show=()=>{
    const settings=new FormData(form),width=settings.get('width');
    const notes=[];
    table.innerHTML=`<table aria-label="Annotated examples and single-base tokens">
      <thead><tr><th scope="col">Species group</th><th scope="col">Species</th><th scope="col">${exact?'Windows':'Est. windows'}</th><th scope="col">${exact?'Tokens':'Est. tokens'}</th></tr></thead>
      ${groupsForDisplay.map(([title,name,rows])=>{
        const stats=rows.map(([id])=>volumes[id][settings.get(name)]);
        const values=stats.map(row=>metrics(row,width));
        const total=combined(values);
        if(!exact){
          const measured=stats.reduce((sum,row)=>sum+row.measured[width][1],0);
          notes.push(total[3] ? (100*measured/total[3]).toFixed(1)+'%' : '0%');
        }
        return dataRow(name,title,total,stats,width,true)+
          rows.map(([id,label],i)=>dataRow(id,label,values[i],[stats[i]],width)).join('');
      }).join('')}</table>`;
    if(!exact){
      const [e,t]=notes;
      root.querySelector('.volume-note').textContent=`Direct counts cover ${e} of estimated evaluation tokens and ${t} of estimated potential training tokens.`;
    }
  };
  table.onclick=event=>{
    const button=event.target.closest('.volume-toggle');
    if(!button)return;
    const id=button.dataset.toggle,open=!expanded.has(id);
    if(open)expanded.add(id);
    else expanded.delete(id);
    button.setAttribute('aria-expanded',String(open));
    table.querySelector(`#volume-${id}-taxa`).hidden=!open;
  };
  form.onchange=show;
  show();
}
