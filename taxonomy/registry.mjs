// All rule operands are NCBI taxon IDs. Supply a resolved organism's full lineage.
export function classifyLineage(definition, taxids) {
  const ids = new Set(Array.from(taxids, Number));
  if (![2, 2157, 2759].some(id => ids.has(id))) return null;
  const matches = Object.keys(definition.units).filter(key => {
    const {include, exclude} = definition.units[key];
    return include.some(id => ids.has(id)) && !exclude.some(id => ids.has(id));
  });
  if (matches.length > 1) throw new Error('Overlapping taxonomy rules for ' + matches.join(', '));
  return matches[0] ?? null;
}

export function createRegistry(definition, tsv, atlas) {
  if (definition.schemaVersion !== 1) throw new Error('Unsupported taxonomy schema');
  const {branches, groups, units, representatives, viralReferences} = definition;
  const byTaxid = new Map(), byAtlasName = new Map();
  const members = new Map(Object.keys(units).map(key => [key, []]));
  const [header, ...lines] = tsv.split(/\r?\n/);
  if (header !== 'taxid\tscientific_name\tunit\tevidence\tatlas_key') throw new Error('Unknown species columns');
  const records = [];
  function add(record) {
    if (byTaxid.has(record.taxid)) throw new Error('Duplicate taxon ' + record.taxid);
    if (record.atlasKey) {
      const annotation = atlas.species[record.atlasKey];
      if (!annotation) throw new Error('Missing atlas record for ' + record.atlasKey);
      byAtlasName.set(record.atlasKey, record);
      record.eval = Boolean(annotation.ref);
      record.tasks = annotation.tasks ?? 0;
    }
    records.push(record);
    byTaxid.set(record.taxid, record);
  }
  for (const line of lines) {
    if (!line) continue;
    const [id, name, unit, evidence, atlasKey] = line.split('\t');
    const {branch, group} = units[unit];
    const record = {
      taxid:Number(id), name, unit, branch, group, evidence, atlasKey,
      genome:evidence.includes('G'), geneSet:/[CEPA]/.test(evidence),
      eval:false, tasks:0, tier:3
    };
    add(record);
    members.get(unit).push(record);
  }
  for (const [unit, list] of Object.entries(representatives)) {
    list.forEach((example, order) => {
      const record = byTaxid.get(example.taxid);
      if (record?.unit !== unit) throw new Error('Misplaced example ' + example.taxid);
      Object.assign(record, example, {order});
      if (record.displayTaxid) byTaxid.set(record.displayTaxid, record);
    });
  }
  for (const reference of viralReferences) {
    add({taxid:reference.taxid, atlasKey:reference.atlasKey, name:reference.atlasKey,
         molecule:reference.genome, label:reference.label, unit:null, branch:null, group:null});
  }

  function selectUnits({unit, branch, group} = {}) {
    return Object.keys(units).filter(key => (!unit || key === unit)
      && (!branch || units[key].branch === branch) && (!group || units[key].group === group));
  }

  // Editorial order within a tier. Across units, interleave examples by their
  // position so the first subgroup cannot crowd out the rest of a branch.
  function examples(scope = {}, limit = Infinity) {
    const pinned = branches[scope.branch]?.leads || [];
    const pin = id => pinned.includes(id) ? pinned.indexOf(id) : pinned.length;
    const suggestions = selectUnits(scope).flatMap(key =>
      members.get(key).filter(record => record.tier < 3 || record.eval));
    return suggestions.sort((a,b) => a.tier - b.tier || pin(a.taxid) - pin(b.taxid)
      || (a.order ?? 0) - (b.order ?? 0) || (a.tier === 3 ? b.tasks - a.tasks : 0)
      || a.taxid - b.taxid).slice(0, Math.max(0,limit));
  }

  function counts(scope) {
    const result = {genomes:0, geneSets:0, evals:0};
    for (const key of selectUnits(scope)) {
      for (const r of members.get(key)) {
        if (r.genome) result.genomes++;
        if (r.genome && r.geneSet) result.geneSets++;
        if (r.eval) result.evals++;
      }
    }
    return result;
  }
  return {definition, branches, groups, units, byTaxid, byAtlasName, records, members,
          selectUnits, examples, counts};
}

export async function loadRegistry(base = new URL('../data/support/site/', import.meta.url)) {
  async function get(name) {
    const response = await fetch(new URL(name, base));
    if (!response.ok) throw new Error(name + ' returned ' + response.status);
    return response;
  }
  const [definition, bytes, atlas] = await Promise.all([
    get('project-taxonomy.json').then(r => r.json()),
    get('project-species.tsv.gz').then(r => r.arrayBuffer()),
    get('reviewed-species.json').then(r => r.json())
  ]);
  // A server can decompress .gz files before the browser receives them.
  const tsv = new Uint8Array(bytes)[0] === 31
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
    : new TextDecoder().decode(bytes);
  return createRegistry(definition, tsv, atlas);
}
