// All rule operands are NCBI taxon IDs. Supply a resolved organism's full lineage.
export function classifyNcbiLineage(definition, taxids) {
  const ids = new Set(Array.from(taxids, Number));
  if (![2, 2157, 2759].some(id => ids.has(id))) return null;
  const matches = Object.keys(definition.clades).filter(key => {
    const {ncbi_include, ncbi_exclude} = definition.clades[key];
    return ncbi_include.some(id => ids.has(id)) && !ncbi_exclude.some(id => ids.has(id));
  });
  if (matches.length > 1) throw new Error('Overlapping taxonomy rules for ' + matches.join(', '));
  return matches[0] ?? null;
}

export function createRegistry(definition, tsv, atlas) {
  if (definition.schemaVersion !== 2) throw new Error('Unsupported taxonomy schema');
  const {branches, collections, clades, representatives} = definition;
  const byTaxid = new Map(), byAtlasName = new Map();
  const members = new Map(Object.keys(clades).map(key => [key, []]));
  const [header, ...lines] = tsv.split(/\r?\n/);
  if (header !== 'ncbi_taxid\tscientific_name\tdisplay_name\tclade_id\tevidence\tatlas_key\tin_dated_pool') throw new Error('Unknown species columns');
  const records = [];
  function add(record) {
    if (byTaxid.has(record.ncbi_taxid)) throw new Error('Duplicate taxon ' + record.ncbi_taxid);
    if (record.atlasKey) {
      const annotation = atlas.species[record.atlasKey];
      if (!annotation) throw new Error('Missing atlas record for ' + record.atlasKey);
      byAtlasName.set(record.atlasKey, record);
      record.eval = Boolean(annotation.ref);
      record.tasks = annotation.tasks ?? 0;
    }
    records.push(record);
    byTaxid.set(record.ncbi_taxid, record);
  }
  for (const line of lines) {
    if (!line) continue;
    const [id, name, display, clade, evidence, atlasKey, dated] = line.split('\t');
    const {branch} = clades[clade];
    const record = {
      ncbi_taxid:Number(id), label:display, name, clade, branch, evidence, atlasKey,
      genome:evidence.includes('G'), dated:dated==='1', geneSet:/[CEPA]/.test(evidence),
      eval:false, tasks:0, tier:3
    };
    add(record);
    members.get(clade).push(record);
  }
  for (const [clade, list] of Object.entries(representatives)) {
    list.forEach((example, order) => {
      const record = byTaxid.get(example.ncbi_taxid);
      if (record?.clade !== clade) throw new Error('Misplaced example ' + example.ncbi_taxid);
      Object.assign(record, example, {order});
      if (record.display_ncbi_taxid) byTaxid.set(record.display_ncbi_taxid, record);
    });
  }
  function selectClades({clade, branch, collection} = {}) {
    return Object.keys(clades).filter(key => (!clade || key === clade)
      && (!branch || clades[key].branch === branch || branches[clades[key].branch].ancestors.includes(branch))
      && (!collection || collections[collection].clades.includes(key)));
  }

  // Editorial order within a tier. Across clades, interleave examples by their
  // position so the first subgroup cannot crowd out the rest of a branch.
  function examples(scope = {}, limit = Infinity) {
    const pinned = branches[scope.branch]?.leads || [];
    const pin = id => pinned.includes(id) ? pinned.indexOf(id) : pinned.length;
    const suggestions = selectClades(scope).flatMap(key =>
      members.get(key).filter(record => record.tier < 3 || record.eval));
    return suggestions.sort((a,b) => a.tier - b.tier || pin(a.ncbi_taxid) - pin(b.ncbi_taxid)
      || (a.order ?? 0) - (b.order ?? 0) || (a.tier === 3 ? b.tasks - a.tasks : 0)
      || a.ncbi_taxid - b.ncbi_taxid).slice(0, Math.max(0,limit));
  }

  function counts(scope) {
    const result = {genomes:0, geneSets:0, evals:0};
    for (const key of selectClades(scope)) {
      for (const r of members.get(key)) {
        if (r.genome) result.genomes++;
        if (r.genome && r.geneSet) result.geneSets++;
        if (r.eval) result.evals++;
      }
    }
    return result;
  }
  // Read-only check on a resolved NCBI lineage. Never overwrite reviewed membership.
  function checkNcbiLineage(taxid, lineage) {
    const assigned = byTaxid.get(taxid)?.clade ?? null;
    if (assigned && !clades[assigned].ncbi_include.length) return {assigned, suggested:null, status:'explicit'};
    if (!lineage.map(Number).includes(taxid)) throw new Error('Missing species in NCBI lineage');
    const suggested = classifyNcbiLineage(definition, lineage);
    const status = !suggested ? 'unmatched' : !assigned ? 'new' : suggested === assigned ? 'match' : 'review';
    return {assigned, suggested, status};
  }
  return {checkNcbiLineage, definition, branches, collections, clades, byTaxid, byAtlasName, records, members,
          selectClades, examples, counts};
}

export async function loadRegistry(base = new URL('../data/support/site/', import.meta.url)) {
  async function get(name) {
    const response = await fetch(new URL(name, base));
    if (!response.ok) throw new Error(name + ' returned ' + response.status);
    return response;
  }
  const [definition, bytes, atlas] = await Promise.all([
    get('project-taxonomy.json').then(r => r.json()),
    get('project-species.tsv.gz?pool=1').then(r => r.arrayBuffer()),
    get('reviewed-species.json').then(r => r.json())
  ]);
  // A server can decompress .gz files before the browser receives them.
  const tsv = new Uint8Array(bytes)[0] === 31
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
    : new TextDecoder().decode(bytes);
  return createRegistry(definition, tsv, atlas);
}
