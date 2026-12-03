import {loadRegistry} from './registry.mjs';

const $ = id => document.getElementById(id);
function el(tag, cls, ...children) {
  const element = document.createElement(tag);
  if (cls) element.className = cls;
  element.append(...children);
  return element;
}
const number = n => n.toLocaleString('en-US');
const name = r => r.label || r.alias || r.name;
const path = b => b.path.join(' › ');
const ncbi = (id, label = 'NCBI ' + id) => {
  const a = el('a', '', label);
  a.href = 'https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id=' + id;
  return a;
};
const url = (branch, unit, taxid) => {
  const params = new URLSearchParams({branch});
  if (unit) params.set('unit', unit);
  if (taxid) params.set('taxid', taxid);
  return '#' + params.toString();
};

function start(reg) {
  const {branches, groups, units, records, byTaxid, counts, examples} = reg;
  const dropdown = $('branch'), field = $('search'), results = $('results');
  const viral = records.filter(r => !r.unit);
  const totals = counts();
  $('summary').textContent = Object.keys(branches).length + ' branches · ' + Object.keys(groups).length
    + ' comparison groups · ' + number(totals.genomes) + ' species in the genome screen';
  $('snapshot').textContent = 'Snapshot ' + reg.definition.snapshot;
  let category;
  for (const [id,b] of Object.entries(branches)) {
    const parent = b.path.slice(0,-1).join(' › ') || 'Archaea';
    if (category?.label !== parent) {
      category = el('optgroup');
      category.label = parent;
      dropdown.add(category);
    }
    const leads = b.leads.map(id => name(byTaxid.get(id)));
    category.append(new Option(b.path.at(-1) + '  ·  ' + leads.join(', '), id));
  }
  dropdown.add(new Option('Viral evaluation references', 'viruses'));
  function go(branch, unit, taxid) {
    const dest = url(branch,unit,taxid);
    if (location.hash === dest) render();
    else location.hash = dest;
  }
  dropdown.onchange = () => go(dropdown.value);
  for (const [id,step] of [['prev',-1],['next',1]]) {
    $(id).onclick = () => go(dropdown.options[(dropdown.selectedIndex + step + dropdown.length) % dropdown.length].value);
  }

  function entries(list, selected) {
    const grid = el('div','entries');
    for (const r of list) {
      const title = el('a','species', name(r));
      title.href = url(r.branch || 'viruses', r.unit, r.taxid);
      const card = el('div', 'entry' + (selected === r ? ' hit' : ''), title);
      const scientific = el('div', 'sub');
      if (r.displayTaxid) {
        scientific.append(el('i','',r.alias), ' · ', ncbi(r.displayTaxid), el('br'), 'Species record · ');
      }
      if (r.name !== name(r)) scientific.append(el('i','',r.name), ' · ');
      scientific.append(ncbi(r.taxid));
      if (r.alias && !r.displayTaxid && r.alias !== name(r)) scientific.append(' · Also called ', el('i','',r.alias));
      const sources = [['C','NCBI'],['E','Ensembl'],['P','Phytozome'],['A','atlas CDS']]
        .filter(([f]) => r.evidence?.includes(f)).map(([,label]) => label);
      const facts = r.molecule ? [r.molecule] : [
        r.genome ? 'In genome screen' : 'Outside genome screen',
        sources.length ? 'Gene sets (' + sources.join(', ') + ')' : 'Gene set unconfirmed'
      ];
      if (r.eval) facts.push(number(r.tasks) + ' eval task' + (r.tasks === 1 ? '' : 's'));
      card.append(scientific, el('div','sub',facts.join(' · ')));
      grid.append(card);
    }
    return grid;
  }

  function detail(id,selected) {
    const unit = units[id], list = examples({unit:id});
    const box = el('div','panel');
    const siblings = reg.selectUnits({group:unit.group}).filter(k => k !== id);
    if (siblings.length) {
      const c = counts({group:unit.group});
      const note = el('p','',el('b','',groups[unit.group]),' across all branches · '
        + number(c.genomes) + ' genomes · ' + number(c.geneSets) + ' gene sets · ' + c.evals + ' eval species. Also includes ');
      siblings.forEach((k,i) => {
        const a = el('a','',units[k].label);
        a.href = url(units[k].branch,k);
        if (i) note.append(' and ');
        note.append(a);
      });
      box.append(note);
    }
    if (selected && !list.includes(selected)) box.append(el('h3','','Selected species'),entries([selected],selected));
    ['Lead examples','More examples','Additional species with evaluations'].forEach((label,i) => {
      const subset = list.filter(r => r.tier === i+1);
      if (subset.length) box.append(el('h3','',label),entries(subset,selected));
    });
    const rule = el('details','',el('summary','','Group IDs and NCBI lineage rules'),
      el('p','','Comparison group · ',el('code','',unit.group),'  /  Row · ',el('code','',id)));
    for (const [label,taxa] of [['Include descendants of ',unit.include],['Exclude descendants of ',unit.exclude]]) {
      if (!taxa.length) continue;
      const line = el('p','',label);
      taxa.forEach((t,i) => {
        if (i) line.append(', ');
        line.append(ncbi(t,reg.definition.anchors[t] + ' (' + t + ')'));
      });
      rule.append(line);
    }
    box.append(rule);
    return box;
  }

  const columns = {genomes:'Genomes', geneSets:'Gene sets', evals:'Evals'};
  function stats(scope) {
    const c = counts(scope);
    return Object.entries(columns).map(([key,label]) => {
      const td = el('td','number',number(c[key]));
      td.dataset.label = label;
      return td;
    });
  }
  function brief(list,cls) {
    const line = el('div',cls);
    list.forEach((r,i) => {
      if (i) line.append(' · ');
      const species = el('span','',name(r));
      species.title = r.name;
      if (r.eval) {
        const dot = el('sup','marker','●');
        dot.setAttribute('aria-label','Catalogued evaluation');
        species.append(dot);
      }
      line.append(species);
    });
    return line;
  }
  function table(branch,active,selected) {
    const head = el('tr');
    for (const label of ['Group','Representative species',...Object.values(columns)]) head.append(el('th','',label));
    const body = el('tbody');
    for (const id of reg.selectUnits({branch})) {
      const expanded = active === id;
      const button = el('button','toggle',units[id].label);
      button.id = 'row-' + id;
      button.setAttribute('aria-expanded',expanded);
      const list = examples({unit:id},6);
      const groupCell = el('td','',button,el('span','sub gloss',units[id].description));
      if (units[id].group !== id) groupCell.append(el('span','sub','Part of ' + groups[units[id].group]));
      const row = el('tr', expanded ? 'group active' : 'group',groupCell,
        el('td','',brief(list.slice(0,2),'lead'),brief(list.slice(2),'sub')),...stats({unit:id}));
      row.onclick = () => go(branch,expanded ? null : id);
      body.append(row);
      if (expanded) {
        const td = el('td','',detail(id,selected));
        td.colSpan = 5;
        body.append(el('tr','detail',td));
      }
    }
    const total = el('td','','Branch total');
    total.colSpan = 2;
    return el('table','',el('thead','',head),body,el('tfoot','',el('tr','',total,...stats({branch}))));
  }

  function render() {
    const query = new URLSearchParams(location.hash.slice(1));
    const selected = byTaxid.get(Number(query.get('taxid')));
    const unit = selected ? selected.unit : (reg.definition.unitRedirects?.[query.get('unit')] || query.get('unit'));
    const candidate = selected?.molecule ? 'viruses' : units[unit]?.branch || query.get('branch');
    const branch = candidate === 'viruses' || Object.hasOwn(branches,candidate) ? candidate : 'mammals';
    const focus = document.activeElement?.id;
    dropdown.value = branch;
    field.value = '';
    results.hidden = true;
    if (branch === 'viruses') {
      $('path').textContent = 'Separate catalogue';
      $('title').textContent = 'Viral evaluation references';
      $('intro').textContent = viral.length + ' identified records. These are outside the cellular genome screen and comparison groups.';
      $('rows').replaceChildren(el('div','panel',entries(viral,selected)));
    } else {
      const parts = branches[branch].path;
      $('path').textContent = parts.slice(0,-1).join(' › ') || 'Cellular organisms';
      $('title').textContent = parts.at(-1);
      $('intro').replaceChildren('Open a group for more species. Counts are species in this branch. ',
        el('span','legend','● Catalogued eval'));
      $('rows').replaceChildren(table(branch,unit,selected));
    }
    if (focus?.startsWith('row-')) $(focus)?.focus({preventScroll:true});
    if (selected) document.querySelector('.hit')?.scrollIntoView({block:'nearest'});
    else if (unit) $('row-' + unit)?.scrollIntoView({block:'nearest'});
  }

  const index = [];
  function add(keys,title,subtitle,priority,branch,unit,taxid) {
    index.push({keys:keys.filter(Boolean).map(s => String(s).toLowerCase()),title,subtitle,priority,branch,unit,taxid});
  }
  for (const [id,b] of Object.entries(branches)) add(b.path,b.path.at(-1),'Branch · '+path(b),0,id);
  for (const [id,u] of Object.entries(units)) {
    add([u.label,groups[u.group],id,...u.include.map(t => reg.definition.anchors[t])],
      u.label,'Group · '+path(branches[u.branch]),1,u.branch,id);
  }
  for (const r of records) {
    const keys = [r.name,r.label,r.alias,r.taxid,r.displayTaxid,r.atlasKey,...(r.synonyms || []),
      r.label?.match(/\(([^)]+)\)/)?.[1]];
    const subtitle = [r.label || r.alias ? r.name : '',units[r.unit]?.label || 'Viral reference'].filter(Boolean).join(' · ');
    add(keys,name(r),subtitle,r.tier < 3 ? r.tier : r.eval ? 3 : 4,r.branch || 'viruses',r.unit,r.taxid);
  }
  field.oninput = () => {
    const q = field.value.trim().toLowerCase();
    results.hidden = !q;
    if (!q) return;
    const matches = [];
    for (const item of index) {
      let rank = 3;
      for (const s of item.keys) {
        if (s === q) { rank = 0; break; }
        if (s.startsWith(q)) rank = 1;
        else if (rank > 2 && s.includes(q)) rank = 2;
      }
      if (rank < 3) matches.push({item,score:rank*10+item.priority});
    }
    results.replaceChildren();
    matches.sort((a,b) => a.score-b.score);
    for (const {item} of matches.slice(0,12)) {
      const pick = el('button','',el('b','',item.title),el('span','sub',item.subtitle));
      pick.onmousedown = e => e.preventDefault();

      pick.onclick = () => go(item.branch,item.unit,item.taxid);
      results.append(pick);
    }
    if (!matches.length) results.append(el('p','','No matching name or ID.'));
    if (matches.length>12) results.append(el('p','','12 of ' + number(matches.length) + ' matches. Type more to narrow.'));
    results.scrollTop = 0;
  };
  field.onfocus = field.oninput;
  $('find').onfocusout = e => { if (!$('find').contains(e.relatedTarget)) results.hidden = true; };
  $('find').onkeydown = e => {
    if (e.key === 'Escape') { field.focus(); results.hidden = true; return; }
    if (results.hidden) return;
    const choices = [field,...results.querySelectorAll('button')];
    if (e.key === 'Enter' && e.target === field) choices[1]?.click();
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      choices[choices.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1)]?.focus();
    }
  };
  window.addEventListener('hashchange',render);
  $('app').hidden = false;
  render();
}
loadRegistry().then(start).catch(err => {
  $('summary').textContent = 'Could not load the taxonomy. ' + err.message;
});
