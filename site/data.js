"use strict";

function renderData(root){
  const num=matrixNumber;
  const compact=new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3});
  const count=x=>`<td aria-label="Approximately ${compact.format(x)}">${compact.format(x)}</td>`;
  const groups={ID:[0,0,0,0],OD:[0,0,0,0],outside:[0,0,0,0],unmapped:[0,0,0,0]};
  for(const s of Object.values(annotationRecords)){
    const counts=groups[s.role||(s.placed?'outside':'unmapped')];
    counts[0]++;
    let first=4;
    for(const items of Object.values(s.features)){
      for(const e of items)first=Math.min(first,Number(e.cat.slice(1)));
    }
    for(let k=first;k<=3;k++)counts[k]++;
  }
  const choices=(name,title,values,labels,initial)=>`<fieldset><legend>${title}</legend><div>
    ${values.map((v,i)=>`<label><input type="radio" name="${name}" value="${v}" ${v===initial?'checked':''}><span>${labels[i]}</span></label>`).join('')}
    </div></fieldset>`;
  root.innerHTML=`<section class="volume">
    <form>
      ${choices('width','Window size (bp)',[8192,131072,1048576],['8,192','131,072','1,048,576'],8192)}
      ${choices('evalTier','Derived evaluation evidence',[1,2],['T1','T1 + T2'],2)}
      ${choices('trainTier','Potential training evidence',[2,3],['T1 + T2','T1 + T2 + T3'],3)}
    </form>
    <div class="volume-table" aria-live="polite"></div>
    <p>The species column shows how many species in each <a href="#view=taxonomy">Taxonomy</a> group have evidence at the selected cutoff. For non-reserved species, a TimeTree match establishes that they fall outside the reservation radii.</p>
    <p><b>Counting windows.</b> Divide each chromosome or contig into non-overlapping windows. Count a window once if any qualifying annotation overlaps it, across all providers and feature classes. Count one token per base, including flanking DNA. Keep short final windows at their actual length.</p>
    <p><b>Estimating totals.</b> Count directly where all qualifying annotations have been checked against the primary assembly. For the rest, adjust the previous estimates using the measured change on comparable species. Few completed species required liftover, so those estimates are less certain. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/data.md#data-page">Method and limitations ↗</a></p>
    <p class="volume-note"></p>
  </section>`;
  const form=root.querySelector('form');
  const groupsForDisplay=[
    ['Derived evaluations','evalTier',[['ID','ID + relatives'],['OD','OD + relatives']]],
    ['Potential training','trainTier',[['outside','Has TimeTree match'],['unmapped','No TimeTree match']]]
  ];
  const show=()=>{
    const settings=new FormData(form);
    const notes=[];
    root.querySelector('.volume-table').innerHTML=`<table aria-label="Annotated examples and single-base tokens">
      <thead><tr><th scope="col">Species group</th><th scope="col">Species</th><th scope="col">Est. windows</th><th scope="col">Est. tokens</th></tr></thead>
      ${groupsForDisplay.map(([title,name,rows])=>{
        const tier=settings.get(name),width=settings.get('width');
        const values=rows.map(([id])=>[groups[id][tier],groups[id][0],...annotationAtlas.volumes[id][tier].counts[width]]);
        const total=values[0].map((v,i)=>v+values[1][i]);
        const stats=rows.map(([id])=>annotationAtlas.volumes[id][tier]);
        const measured=stats.reduce((sum,row)=>sum+row.measured[width][1],0);
        notes.push(total[3] ? (100*measured/total[3]).toFixed(1)+'%' : '0%');
        const row=(id,label,[species,all,windows,tokens])=>`<tr data-group="${id}"><th scope="row">${label}</th>
          <td>${num(species)} <small>of ${num(all)}</small></td>${count(windows)}${count(tokens)}</tr>`;
        return '<tbody>'+row(name,title,total)+
          rows.map(([k,label],i)=>row(k,label,values[i])).join('')+'</tbody>';
      }).join('')}</table>`;
    const [e,t]=notes;
    root.querySelector('.volume-note').textContent=`Direct counts cover ${e} of estimated evaluation tokens and ${t} of estimated potential training tokens.`;
  };
  form.onchange=show;
  show();
}
