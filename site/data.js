"use strict";

const dataWidths=[8192,131072,1048576];
const dataGroups=[
  ['Derived evaluations','evalTier',[['ID','ID + relatives'],['OD','OD + relatives']]],
  ['Potential training','trainTier',[['outside','Has TimeTree match'],['unmapped','No TimeTree match']]]
];

function completeReferenceVolumes(volumes){
  const valid=n=>Number.isSafeInteger(n)&&n>=0;
  return dataGroups.every(([,control,rows])=>rows.every(([id])=>
    (control==='evalTier'?[1,2]:[2,3]).every(tier=>{
      const v=volumes?.[id]?.[tier];
      return v&&valid(v.species)&&valid(v.total_species)&&v.species<=v.total_species&&
        dataWidths.every(w=>{
          const counts=v.counts?.[w];
          return Array.isArray(counts)&&counts.length===2&&counts.every(valid);
        });
    })));
}

function estimateSpeciesCounts(){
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
  return groups;
}

function renderData(root){
  const num=matrixNumber;
  const exact=annotationAtlas.referenceRelease!=null;
  const volumes=annotationAtlas.volumes;
  if(exact&&!completeReferenceVolumes(volumes)){
    root.innerHTML='<p role="alert">Reference window totals are incomplete for this release.</p>';
    return;
  }
  const legacySpecies=exact?null:estimateSpeciesCounts();
  const compact=new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3});
  function count(value,unit){
    const label=(exact?'':'Approximately ')+num(value)+' '+unit+(value===1?'':'s');
    return `<td aria-label="${label}" title="${label}">${compact.format(value)}</td>`;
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
    <p>${exact?'The species column counts species with at least one qualifying window on their reference assembly, out of all species in each':'Species counts show how many meet the cutoff in each'} <a href="#view=taxonomy">Taxonomy</a> group. ${exact?'Species with only provider records or published evaluations stay in the denominator and contribute no windows. ':''}Within potential training, matched species fall outside every reservation radius according to TimeTree. For unmatched species the distance is unknown.</p>
    <p><b>How we count.</b> Tile each reference chromosome or contig from its first base. Count a window once if it overlaps any qualifying annotation across all providers and feature classes. Every base in that window counts as one token, including flanking DNA. A short final window contributes only its actual length.</p>
    ${exact?'':`<p><b>How we estimate.</b> The assembly chosen for each species serves as its reference for counting windows across providers. Prefer a build with evidence at the stricter cutoff, then the one covering the most classes. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/data.md#choosing-a-reference-assembly">Assembly selection and example ↗</a> Where coordinates or lengths are missing, estimate the union from comparable measured annotations. In a sample of potential training species, applying assembly limits reduced estimated 1,048,576-bp window counts by 11% for matched species and 16% for unmatched species. <a href="https://github.com/eric-czech/marin-glm/blob/main/docs/data.md#checks-on-the-largest-uncertainties">Checks on the largest uncertainties ↗</a></p><p class="volume-note"></p>`}
  </section>`;
  const form=root.querySelector('form');
  const row=(id,label,[species,all,windows,tokens])=>`<tr data-group="${id}"><th scope="row">${label}</th>
    <td>${num(species)} <small>of ${num(all)}</small></td>${count(windows,'window')}${count(tokens,'token')}</tr>`;
  const show=()=>{
    const settings=new FormData(form);
    const width=settings.get('width');
    const notes=[];
    root.querySelector('.volume-table').innerHTML=`<table aria-label="Annotated examples and single-base tokens">
      <thead><tr><th scope="col">Species group</th><th scope="col">Species</th><th scope="col">${exact?'Windows':'Est. windows'}</th><th scope="col">${exact?'Tokens':'Est. tokens'}</th></tr></thead>
      ${dataGroups.map(([title,name,rows])=>{
        const tier=settings.get(name);
        const stats=rows.map(([id])=>volumes[id][tier]);
        const values=rows.map(([id],i)=>{
          const v=stats[i];
          return [exact?v.species:legacySpecies[id][tier],exact?v.total_species:legacySpecies[id][0],...v.counts[width]];
        });
        const total=values[0].map((v,i)=>v+values[1][i]);
        if(!exact){
          const share=(key,base=0)=>(100*((stats[0][key][width][1]+stats[1][key][width][1])/total[3]-base));
          const pct=x=>Math.abs(x).toFixed(1)+'%';
          const change=share('breadth',1);
          notes.push({direct:pct(share('measured')),missing:num(stats[0].missing+stats[1].missing),
            change:(change<0?'−':'+')+pct(change)});
        }
        return '<tbody>'+row(name,title,total)+
          rows.map(([k,label],i)=>row(k,label,values[i])).join('')+'</tbody>';
      }).join('')}</table>`;
    if(!exact){
      const [e,t]=notes;
      root.querySelector('.volume-note').innerHTML=`<b>Direct counts</b> on the chosen references cover ${e.direct} of evaluation tokens and ${t.direct} of potential training tokens.
        <br><b>Reference choice.</b> ${e.missing} evaluation species and ${t.missing} potential training species have a qualifying class only on another assembly. Ranking assemblies by class coverage first changes estimated tokens by ${e.change} for evaluations and ${t.change} for potential training.`;
    }
  };
  form.onchange=show;
  show();
}
