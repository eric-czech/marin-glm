"""Resolve PlantCAD2 evaluation organisms from tables and preparation code.

This authors the catalogue once; builds consume the resulting records. Genome
membership, evaluated input origin, validation and assay species stay separate.
"""
import hashlib
import json

from common import Catalogue, ROOT
from organism_views import curate as organism_views

DATE = '2026-11-29'
REV = 'badeff54189cbc3011d6a530947e2601c73f4582'
BASE = 'https://github.com/plantcad/plantcad2/blob/' + REV + '/'
MLM = 'plantcad2-pretraining-mlm'
LEAF = ['plantcad2-ft-cross_species_leaf_on_off_expression',
        'plantcad2-ft-cross_species_leaf_absolute_expression']
MAX = 'plantcad2-ft-maximum-expression'
CONSERVATION = ['plantcad2-conservation_within_poaceae_non_tis',
                'plantcad2-conservation_within_poaceae_tis']
MANIFEST = 'data/support/research/catalog/plantcad-organism-inspections.json'


def curate(d):
    c = Catalogue(d)
    taxonomy = json.loads((ROOT/'data/support/research/catalog/taxonomy-inspections.json').read_text())
    inspection = json.loads((ROOT/MANIFEST).read_text())
    rows = inspection['mlm_species']
    assert len(rows) == inspection['cross_check']['rows_matched'] == 65
    paper_cache = ROOT/'data/support/cache/papers/plantcad2-supp-tables.json'
    if paper_cache.is_file():
        table=json.loads(paper_cache.read_text())['plantcad2-mmc3.xlsx']['Table S2']
        paper_rows={r[0]:r[:11] for r in table[2:] if r[0]}
        assert len(paper_rows)==65
        for r in rows:
            values=paper_rows[r['Species']]
            assert list(r.values())[:4]==values[:4]
            assert all(float(r[k])==v for k,v in zip(list(r)[4:11],values[4:11]))
    for r in rows:
        assert int(r['Test Nucleotides (bp)']) > 0

    def source(id, title, path, locator, statement, kind='code', url=None):
        local = 'data/support/cache/sources/plantcad/plantcad2-analysis--' + path.replace('/', '--')
        c.source(id, title, url or BASE+path, kind, REV,
                 local if (ROOT/local).is_file() else None)
        return c.evidence(id+'-evidence', id, locator, statement,
                          'code' if kind == 'code' else 'documentation')

    manifest_url = ('https://huggingface.co/plantcad/genecad_revision_models/blob/'
                    'bf9e3afc3bcd51a1009a3d4ed2e72ebeb300252e/analysis/source_data/'
                    '00_manifests/plantcad2_pretraining_species.tsv')
    c.source('plantcad2-mlm-species-table', 'PlantCAD2 Table S2: 65-species MLM test inventory',
             manifest_url, 'dataset', 'bf9e3afc3bcd51a1009a3d4ed2e72ebeb300252e', MANIFEST,
             'All 65 rows and eleven data columns cross-checked against journal Table S2 (mmc3.xlsx); retained inspection JSON contains those values and the source TSV checksum.')
    c.source('plantcad2-ranunculales-placement', 'Angiosperm Phylogeny Website: Ranunculales within eudicots',
        'https://www.mobot.org/MOBOT/research/APweb/orders/ranunculalesweb.htm', 'taxonomy')
    ranunculales_ev=c.evidence('plantcad2-ranunculales-eudicots','plantcad2-ranunculales-placement',
        'Eudicots, Phylogeny: Ranunculales sister to the remaining eudicots; Ranunculaceae/Aquilegia',
        'Aquilegia (Ranunculaceae, Ranunculales) is a eudicot. The intermediate eudicot node is omitted from its NCBI lineage, so placement also uses the Angiosperm Phylogeny Website.', 'documentation')
    mlm_ev = c.evidence('plantcad2-mlm-65-species', 'plantcad2-mlm-species-table',
        'Table S2, 65 data rows; pinned TSV lines 2–66; journal supplement #mmc3',
        'Every listed species has positive held-out test nucleotides and reported PlantCAD2-S/M/L MLM accuracy. These are evaluation organisms, not an inference from pretraining membership.',
        'data', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC13576720/#mmc3')
    central_ev = source('plantcad2-mlm-test-loader', 'PlantCAD2 central-token test loader',
        'pipelines/evolutionary_constraint/run_pretraining_test/main.py',
        'Lines 69–100: load test, retain all seq and assembly rows, crop context, shuffle=False',
        'The central-token context protocol consumes the complete held-out test table with assembly IDs; it crops the same sequences without organism filtering or subsampling. Context accuracies are pooled, not per-species scores.')
    conservation_ev = source('plantcad2-pharus-preparation', 'PlantCAD2 Poaceae conservation reference preparation',
        'pipelines/Poaceae_CDS_PhyloP/0_data_prep/process.R',
        'Lines 3, 13 and 38–44: ASM1935983 FASTA, phyloP file matching and sequence-relative context coordinates',
        'Evaluation contexts originate from ASM1935983.cds5K.unique.fa matched to Poaceae phyloP records. NCBI assembly GCA_019359835.1 identifies ASM1935983v1 as Pharus latifolius, taxid 38686. The alignment taxa used to derive labels are not additional input species.')
    c.source('plantcad2-pharus-assembly', 'NCBI assembly ASM1935983v1: Pharus latifolius',
        'https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_019359835.1/', 'genome',
        'GCA_019359835.1', 'data/support/cache/sources/plantcad/Pharus-GCA_019359835.1-report.json')
    assembly_ev = c.evidence('plantcad2-pharus-assembly-identity', 'plantcad2-pharus-assembly',
        'Assembly report: accession, organism and assembly_info.assembly_name',
        'GCA_019359835.1 / ASM1935983v1 is Pharus latifolius (taxid 38686), isolate CRB341.', 'data')
    cohort_ev = source('plantcad2-pharus-cohorts', 'PlantCAD2 Poaceae TIS and non-TIS cohort scoring',
        'pipelines/Poaceae_CDS_PhyloP/1_plantcad/pcv1.sub',
        'Lines 25–39 non-TIS conserved/neutral downsampled inputs; lines 45–59 separate TIS inputs',
        'Both non-TIS and TIS conserved/neutral cohorts are evaluated within the same Poaceae reference pipeline. This establishes preparation provenance, not a row-by-row checksum identity with the later HF serializer.')
    max_ev = source('plantcad2-max-expression-builder', 'PlantCAD2 maximum-expression dataset preparation',
        'review/4_max_expression/0_data_prep/data_prep.py',
        'Validation species, NAM test FASTAs/GFFs, promoter and terminator extraction',
        'Maximum-expression preparation holds Tripsacum zopilotense and Zea diploperennis for validation and uses 26 maize NAM genomes for test. Inputs concatenate 1,024 upstream and 1,024 downstream bases. Code imports maximum-expression targets; it does not release the processed labeled test cohort.')
    expression_ev = source('plantcad2-expression-test-origin', 'PlantCAD2 cross-species expression data preparation',
        'pipelines/expression_panand/0_data_prep/data_prep.ipynb',
        'Species split and NAM-specific test construction',
        'The expression adaptation panel uses Andropogoneae training taxa, Tripsacum zopilotense and Zea diploperennis validation, and 26 Zea mays NAM genomes as test. Training taxa do not establish test coverage.')
    result_ev = source('plantcad2-external-expression-results', 'PlantCAD2 rice and tomato expression test results',
        'review/6_gene_exp_more_species/figures/evaluation_results.csv',
        '24 result rows: osa/sly × binary/regression × six models',
        'Rice and tomato are additional external test cohorts. The table reports AUROC/AUPRC for binary expression and Spearman/Pearson for regression. The repository contains builders and aggregate results; processed test sequences and labels are not present.', kind='dataset')
    adapter_ev = source('plantcad2-external-expression-adapters', 'PlantCAD2 external expression checkpoint application',
        'review/6_gene_exp_more_species/predict_abs.sh', 'Lines 9–37; companion predict_binary.sh',
        'External rice/tomato prediction uses existing cross_species_leaf expression adapters for PlantCAD2 S/M/L; this is transfer of PanAnd-trained checkpoints, not additional fitting on rice/tomato test examples.')
    for task,sid,ev,path,title in [
        (MLM,'plantcad2-mlm-test-loader',central_ev,'pipelines/evolutionary_constraint/run_pretraining_test/main.py','Central-token context evaluation code'),
        (MAX,'plantcad2-max-expression-builder',max_ev,'review/4_max_expression/0_data_prep/data_prep.py','Maximum-expression preparation code')]+[
        (t,'plantcad2-pharus-preparation',conservation_ev,'pipelines/Poaceae_CDS_PhyloP/0_data_prep/process.R','Pharus conservation reference preparation') for t in CONSERVATION]:
        rid=sid+'-code'
        c.resource(rid,sid,title,'evaluation-code','github',BASE+path,ev,revision=REV,
            notes='Analysis/preparation code; availability of this file does not imply release of every processed evaluation cohort.')
        c.task_resource(task,rid,ev,relation='evaluation-code')

    # Real lineage nodes for the newly resolved input taxa. The monocot
    # remainder is a display partition and reuses the actual Monocots taxon.
    nodes = {n['id']: n for n in d['coverage_nodes']}
    for id, name, label in [('magnoliids', 'magnoliids', 'Magnoliids'),
                            ('nymphaeales', 'Nymphaeales', 'Water lilies')]:
        rec = taxonomy[name];tid = rec['tax_id']
        c.put('populations', dict(id=id, name=name, rank=rec['rank'].lower(),
            parent_id='angiosperms', ncbi_taxid=tid, notes='Source-resolved evaluation lineage.'))
        n = dict(id=id, parent_id='angiosperms', population_id=id, label=label,
            scientific=name, rank=rec['rank'].title(), note='', section='cellular', jump=None,
            sources_json=json.dumps(['https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(tid)]))
        c.put('coverage_nodes', n);nodes[id] = n

    def link(task, name, ev, group, variant=None, note='Evaluated input sequence origin.'):
        rec = taxonomy[name];tid = rec['tax_id'];node = nodes[group]
        pop = next((p for p in d['populations'] if p['ncbi_taxid'] == tid and p['rank'].lower() == 'species'), None)
        if not pop:pop = next((p for p in d['populations'] if p['name'] == name), None)
        pid = pop['id'] if pop else 'taxon-'+str(tid)
        c.put('populations', dict(id=pid, name=name, rank='species',
            parent_id=node['population_id'], ncbi_taxid=tid,
            notes='Evaluation organism identified from cited source; taxonomy checked with NCBI.'))
        previous = next((m for m in d['coverage_mappings'] if m['population_id'] == pid
                         and json.loads(m['metadata_json']).get('speciesId') == tid), None)
        key = previous['all_species_row'].split(':', 1)[1] if previous else group+'-sp-'+str(tid)
        if not any(r['id'] == 'allSpecies:'+key for r in d['coverage_rows']):
            c.put('coverage_rows', dict(id='allSpecies:'+key, view='allSpecies', row_key=key,
                node_id=group, population_ids_json=json.dumps([pid]), metadata_json=json.dumps(dict(
                    id=key, label=name, displayLabel=name, common='', displayParent=group))))
        url='https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(tid)
        sid='plantcad2-organism-taxonomy-'+str(tid)
        c.source(sid, 'NCBI taxonomy: '+name, url, 'taxonomy', 'NCBI Datasets taxonomy, '+DATE,
                 'data/support/research/catalog/taxonomy-inspections.json')
        tev=c.evidence(sid+'-identity', sid, name+': tax_id, parents and classification',
            f'NCBI taxid {tid} identifies {name}; taxonomy records establish placement, not evaluation participation.', 'documentation')
        c.put('task_populations', dict(task_id=task, population_id=pid, variant_id=variant,
            relation='sequence-origin', coverage=note, evidence_id=ev), ('task_id','population_id','relation'))
        c.put('coverage_mappings', dict(id=task+'-mapping-'+pid, task_id=task, population_id=pid,
            evidence_id=ev, supporting_json=json.dumps([ev,tev]), basis='source-resolved evaluated organism',
            clade_row='clade:'+group, species_row='species:'+key, all_species_row='allSpecies:'+key,
            metadata_json=json.dumps(dict(row=key, name=name, species=name, speciesId=tid,
                clade=group, allSpeciesRow=key, basis='source-resolved evaluated organism',
                url=c.get('evidence',ev)['url'], taxonomy=url, note=note))))
        return pid

    # Remove the imprecise origins, not their source records or unrelated tasks.
    target = set([MLM]+LEAF+[MAX]+CONSERVATION)
    d['coverage_mappings'] = [m for m in d['coverage_mappings'] if m['task_id'] not in target]
    d['task_populations'] = [p for p in d['task_populations'] if not (p['task_id'] in target and p['relation']=='sequence-origin')]
    for i, r in enumerate(rows, start=2):
        name=r['Species'];tid=taxonomy[name]['tax_id'];order=r['Order']
        group = ('poaceae' if r['Family']=='Poaceae' else 'monocots-other'
            if order in {'Poales','Asparagales','Dioscoreales','Zingiberales','Alismatales'}
            else 'magnoliids' if order=='Laurales' else 'nymphaeales' if order=='Nymphaeales' else 'eudicots')
        ev=c.evidence('plantcad2-mlm-species-'+str(tid), 'plantcad2-mlm-species-table',
            f'Table S2: {name}; pinned TSV line {i}',
            f"{name}: {r['Test Nucleotides (bp)']} held-out test nucleotides; MLM accuracy S/M/L = {r['PlantCAD2-S']}/{r['PlantCAD2-M']}/{r['PlantCAD2-L']}. Context-length scores are pooled across the complete test set, not reported per organism.",
            'data', manifest_url+'#L'+str(i))
        vid=MLM+'-species-'+str(tid)
        c.put('variants', dict(id=vid, task_id=MLM, name=name+' held-out test', dataset_revision='Journal Table S2',
            context=name, input_length='8,192 bp before context cropping', target_count=None, target_unit=None,
            notes='Random-mask scores are reported per species; the central-token protocol uses this species as part of the full pooled test set. Historical dataset revision identity remains separate.', evidence_id=ev))
        link(MLM,name,ev,group,vid,'Table S2 test species; both random-mask diagnostic and full-cohort central-context protocol.')
        c.count(MLM,int(r['Test Nucleotides (bp)']),'nucleotides',ev,split='test',variant=vid,
                qualifier='Table S2 test nucleotides; not the number of masked targets or independent loci.')
        mapping=c.get('coverage_mappings',MLM+'-mapping-'+next(p['id'] for p in d['populations'] if p['ncbi_taxid']==tid and p['rank']=='species'))
        mapping['supporting_json']=json.dumps([ev,central_ev]+json.loads(mapping['supporting_json'])[1:])
        if order=='Ranunculales':mapping['supporting_json']=json.dumps(json.loads(mapping['supporting_json'])+[ranunculales_ev])
    c.resource('plantcad2-mlm-species-inventory','plantcad2-mlm-species-table','65-species MLM test inventory',
        'manifest','huggingface',manifest_url,mlm_ev,revision='bf9e3afc3bcd51a1009a3d4ed2e72ebeb300252e',
        notes='Species, test nucleotide counts and per-model accuracy; metadata only, not the sequence dataset.')
    d['task_resources']=[r for r in d['task_resources'] if not
        (r['task_id']==MLM and r['resource_id']=='plantcad2-mlm-species-inventory' and r['relation']!='identity-manifest')]
    c.task_resource(MLM,'plantcad2-mlm-species-inventory',mlm_ev,relation='identity-manifest')
    c.get('tasks',MLM)['description']='Reconstruct held-out masked tokens across 65 named flowering-plant species. Random-mask accuracy is reported per species; central-token context-length accuracy pools the complete test cohort.'
    for p in d['protocols']:
        if p['id']==MLM+'-random':
            p['notes']='Table S2 identifies all 65 evaluated species, test nucleotide counts and per-species S/M/L accuracy. Exact historical sequence partition revision remains distinct from known species identity.'
        if p['id']==MLM+'-central':
            p['source_evidence_id']=central_ev
            p['notes']='The released analysis code loads every row of the test table, retains assembly IDs and crops context lengths without species filtering. All 65 Table S2 species contribute to the pooled metric; no per-species context curve is claimed. Exact historical partition revision is not bound by the paper.'
    for t in CONSERVATION:
        pid=link(t,'Pharus latifolius',conservation_ev,'poaceae',note='Reference input ASM1935983v1 / GCA_019359835.1; label-alignment taxa are not additional input organisms.')
        c.get('coverage_mappings',t+'-mapping-'+pid)['supporting_json']=json.dumps([conservation_ev,assembly_ev,cohort_ev])
        c.get('tasks',t)['limitations']='Test-only cohorts have no fitted train/validation split. Input origin is resolved from reference preparation and assembly identity; a row-by-row checksum link between pipeline files and the later HF serialization is not supplied.'
        for v in d['variants']:
            if v['task_id']==t:v['context']='Pharus latifolius; ASM1935983v1 / GCA_019359835.1'
    maize_key=None
    for t in LEAF+[MAX]:
        ev=max_ev if t==MAX else expression_ev
        pid=link(t,'Zea mays',ev,'poaceae',note='26 maize NAM genomes form the test cohort; Andropogoneae fitting and validation taxa are recorded separately.')
        maize_key=c.get('coverage_mappings',t+'-mapping-'+pid)['all_species_row'].split(':',1)[1]
        for name in ['Tripsacum zopilotense','Zea diploperennis']:
            rec=taxonomy[name];vpid='taxon-'+str(rec['tax_id'])
            old=next((p for p in d['populations'] if p['ncbi_taxid']==rec['tax_id']),None)
            if old:vpid=old['id']
            else:c.put('populations',dict(id=vpid,name=name,rank='species',parent_id='poaceae',ncbi_taxid=rec['tax_id'],notes='Expression validation population; not NAM test coverage.'))
            c.put('task_populations',dict(task_id=t,population_id=vpid,variant_id=None,relation='validation-origin',
                coverage='Held-out validation species; excluded from test-organism heatmap assignments.',evidence_id=ev),('task_id','population_id','relation'))
        c.put('task_populations',dict(task_id=t,population_id='andropogoneae',variant_id=None,relation='training-origin',
            coverage='Andropogoneae expression adaptation panel; validation species and NAM test accessions held out as documented.',evidence_id=ev),('task_id','population_id','relation'))
        for v in d['variants']:
            if v['task_id']==t:
                if v['name']=='test' or v['id'].endswith('-orthogroup'):v['context']='Zea mays: 26 NAM test genomes'
                elif v['name']=='validation':v['context']='Tripsacum zopilotense; Zea diploperennis'
                elif v['name']=='train':v['context']='Andropogoneae adaptation panel, excluding validation taxa and NAM test genomes'
    for i,t in enumerate(LEAF):
        task=c.get('tasks',t)
        task['target']='Leaf expressed/unexpressed status' if i==0 else 'Leaf expression level'
        task['description']='Evaluate PanAnd-trained expression models on 26 maize NAM genomes, with separate rice and tomato transfer tests. Species-specific thresholds and target transformations are protocol variants.'
        task['label_basis']='RNA-seq expression; NAM and supplemental transfer label definitions are recorded separately.'
        task['output_description']='NAM: TPM >1 versus ≤1; rice/tomato transfer: positive versus zero expression' if i==0 else 'NAM: leaf log10 TPM; rice/tomato transfer: mean replicate log10(TPM+1)'
        task['limitations']='NAM data are released. The separate rice/tomato transfer cohorts have public preparation code and aggregate metrics, but no released processed test files or post-filter example counts were located. Training/validation species do not count as test coverage.'
        for name,short in [('Oryza sativa','osa'),('Solanum lycopersicum','sly')]:
            builder_ev=source('plantcad2-expression-'+short+'-builder', 'PlantCAD2 '+name+' expression test preparation',
                'review/6_gene_exp_more_species/data_prep_'+short+'.R',
                'Replicate transformation, gene matching, positions 3073:5120 and binary-label conversion',
                'The builder selects two RNA-seq replicates, transforms each as log10(TPM+1), averages replicates and matches gene sequences. It keeps a 2,048-bp crop and drops unmatched rows. Binary labels are positive expression versus zero, not the NAM TPM>1 rule.')
            variant=t+'-external-'+short;protocol=variant+'-transfer'
            c.put('variants',dict(id=variant,task_id=t,name=name+' external transfer test',context=name,input_length='2,048 bp',
                dataset_revision=REV,target_count=None,target_unit=None,evidence_id=builder_ev,
                notes='Existing PanAnd-trained checkpoint; no fitting on this external test. '+task['output_description']+'. Processed cohort not released.'))
            pid=link(t,name,builder_ev,'poaceae' if short=='osa' else 'eudicots',variant,
                'Supplemental external transfer test, separate from released maize NAM cohort.')
            c.protocol(protocol,t,name+' external expression transfer','parameter-efficient fine-tune',
                'DNA → existing PanAnd-trained LoRA/head; prediction only on the external cohort',
                'External species test; use all matched, nonmissing rows produced by the species builder. No within-cohort fitting split is defined.',
                'species / gene',builder_ev,metrics=[('auroc','External species cohort'),('auprc','External species cohort')] if i==0
                    else [('spearman','External species cohort'),('pearson','External species cohort')],
                fitted='Existing PanAnd expression adapters; no rice/tomato fitting in this protocol',variant=variant,
                selection='Apply the existing expression checkpoint; no checkpoint selection on this external cohort is defined.',
                notes=('Positive expression versus zero' if i==0 else 'Mean of two replicate log10(TPM+1) values')+'; fixed 2,048-bp input. Public builder and aggregate metrics; processed inputs/labels not released.')
            c.put('protocol_collections',dict(protocol_id=protocol,evaluation_id='plantcad2-ft',evidence_id=result_ev),('protocol_id','evaluation_id'))
            c.put('protocol_training_components',dict(id=protocol+'--pre-promoters--'+pid,protocol_id=protocol,
                component_id='pre-promoters',population_id=pid,rationale='Fixed promoter/terminator expression transfer test; no context-length comparison in this supplemental arm.',evidence_id=builder_ev,attribution='curatorial'))
            c.use(t,'plantcad2','plantcad2',result_ev,protocol,
                note='Supplemental species transfer: S/M/L existing expression adapters. Dataset-specific labels override the NAM threshold.')
            c.limit('protocols',protocol,'processed_test_cohort','not-released',
                'Builder and aggregate metrics are public; processed per-example input/label cohort is not in the pinned analysis tree or NAM HF configurations.',result_ev)
            rid='plantcad2-expression-'+short+'-preparation-code'
            c.resource(rid,'plantcad2-expression-'+short+'-builder',name+' expression preparation code',
                'evaluation-code','github',BASE+'review/6_gene_exp_more_species/data_prep_'+short+'.R',builder_ev,revision=REV,
                notes='Prepares supplemental external test labels and sequences from upstream files; processed cohort not released.')
            c.task_resource(t,rid,builder_ev,relation='evaluation-code',variant=variant,
                note='External species transfer builder; does not provide the processed test inputs/labels.')
            c.review('protocols',protocol,'Species builder, checkpoint application and aggregate result table inspected; target transformation, fixed input and absent processed cohort distinguished.',
                [builder_ev,result_ev,adapter_ev], 'Processed test cohort and final post-filter example count are not released.')
        # Existing context comparison is on NAM, not on external transfer tests.
        maize=next(p['id'] for p in d['populations'] if p['ncbi_taxid']==4577 and p['rank']=='species')
        for tab in ['protocol_training_components','protocol_categories']:
            for a in d[tab]:
                if a['protocol_id']==t+'-lora':a['population_id']=maize
        for r in d['task_resources']:
            if r['task_id']==t and r['relation']=='evaluation-data':
                r['note']='Released NAM maize cohort only; supplemental rice/tomato cohorts are not included.'
                r['variant_id']=t+'-test'

    maximum=c.get('tasks',MAX)
    maximum.update(status='artifact-audited',dataset_name='PlantCAD2 maximum-expression NAM test',
        input_description='1,024 bp promoter +1,024 bp terminator DNA',
        description='Maximum-expression regression with LoRA adaptation; preparation code separates two validation species from 26 maize NAM test genomes.',
        limitations='Public preparation code resolves species and 2,048-bp input construction. No matching processed maximum-expression test file or final per-split count is released; imported upstream target normalization is not reconstructed from adjacent leaf-expression labels.')
    protocol=c.get('protocols',MAX+'-paper')
    protocol.update(source_evidence_id=max_ev,split_rule='Tripsacum zopilotense and Zea diploperennis validation; 26 Zea mays NAM genomes test. Other fitting taxa are in the Andropogoneae adaptation panel.',
        notes=maximum['limitations'])
    for r in d['source_limits']:
        if r['entity_table']=='tasks' and r['entity_id']==MAX and r['field']=='matching_target_file':
            r.update(detail='Preparation code is public and resolves test organisms and inputs; no processed maximum-expression test cohort is released in the pinned analysis tree or named HF configurations.',evidence_id=max_ev)
    for r in d['task_resources']:
        if r['task_id']==MAX and r['evidence_id']=='final-plantcad-max-expression-table':
            r.update(relation='results',note='Table S9 reports aggregate metrics; it does not release per-gene evaluation inputs or labels.')
            resource=c.get('data_resources',r['resource_id'])
            resource.update(kind='results',url='https://pmc.ncbi.nlm.nih.gov/articles/PMC13576720/#mmc10',
                notes='Aggregate expression metrics in Table S9; not a released per-example evaluation dataset.')

    # Adding external protocols must not expand the practical policy beyond
    # its released NAM data. An allowlist covers the full existing collection.
    for member in d['evaluation_tasks']:
        if member['evaluation_id']!='plantcad2-ft':continue
        tid=member['task_id']
        previous=next((x for x in d['policy_task_decisions'] if x['evaluation_id']=='plantcad2-ft' and x['task_id']==tid),None)
        if previous and tid not in LEAF+[MAX]:
            if not json.loads(previous['evidence_urls_json']):
                previous['evidence_urls_json']=json.dumps([c.get('evidence',c.get('tasks',tid)['evidence_id'])['url']])
            continue
        c.put('policy_task_decisions',dict(policy_id='initial-evaluation-policy',evaluation_id='plantcad2-ft',task_id=tid,
            eligible=tid!=MAX,note='Retain the released NAM maize expression test. Supplemental rice/tomato transfer data are not released and are outside this selection.' if tid in LEAF
                else 'Preparation code and Table S9 aggregate results are public; the processed maximum-expression input/label cohort is not released, so it is outside this selection.' if tid==MAX
                else 'Existing collection selection; task-specific source and release limits remain in Evaluations.',
            rows_json=json.dumps([maize_key]) if tid in LEAF else None,features_json=None,
            evidence_urls_json=json.dumps([BASE+'review/6_gene_exp_more_species/figures/evaluation_results.csv'] if tid in LEAF
                else [c.get('evidence',c.get('tasks',tid)['evidence_id'])['url']])),('policy_id','evaluation_id','task_id'))

    for t,evs in [(MLM,[mlm_ev,central_ev])]+[(t,[conservation_ev,assembly_ev,cohort_ev]) for t in CONSERVATION]+[(t,[expression_ev,result_ev,adapter_ev]) for t in LEAF]+[(MAX,[max_ev])]:
        c.review('tasks',t,'Evaluated species resolved from Table S2, assembly-linked preparation and expression cohort builders; fitting/validation origins and public test release scope distinguished.',evs,c.get('tasks',t)['limitations'])
    for p in d['protocols']:
        if p['task_id'] in target and '-external-' not in p['id']:
            c.review('protocols',p['id'],'Test-organism identities and fitting/validation separation checked against the linked table or preparation code; existing metric and interface definitions retained.',
                [p['source_evidence_id']],p['notes'] or '')
    for table in ['sources','evidence','source_reviews']:
        for r in d[table]:
            if r['id'].startswith(('plantcad2-mlm-species','plantcad2-mlm-65','plantcad2-organism-','plantcad2-pharus','plantcad2-max-expression','plantcad2-expression-','plantcad2-external-expression','plantcad2-mlm-test-loader','plantcad2-ranunculales')):
                r['retrieved' if table=='sources' else 'inspected' if table=='evidence' else 'reviewed']=DATE
            if table=='source_reviews' and (r['entity_id'] in target or any(r['entity_id'].startswith(t+'-') for t in target)):
                r['reviewed']=DATE
    taxonomy_hash=hashlib.sha256((ROOT/'data/support/research/catalog/taxonomy-inspections.json').read_bytes()).hexdigest()
    for s in d['sources']:
        if s['local_path']=='data/support/research/catalog/taxonomy-inspections.json':s['sha256']=taxonomy_hash
    return organism_views(d)


if __name__=='__main__':
    file=ROOT/'data/support/cache/catalogue.json'
    data=curate(json.loads(file.read_text()))
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print('Resolved PlantCAD2 species; coverage mappings:',len(data['coverage_mappings']))
