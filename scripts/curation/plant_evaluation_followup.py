"""Source review of PlantCaduceus, PlantCAD2 and GeneCAD evaluation gaps."""
import json

import common
from common import Catalogue

PC2_REV = 'badeff54189cbc3011d6a530947e2601c73f4582'
PC2 = 'https://github.com/plantcad/plantcad2/blob/' + PC2_REV + '/'
GC_REV = 'bf9e3afc3bcd51a1009a3d4ed2e72ebeb300252e'
GC = 'https://huggingface.co/plantcad/genecad_revision_models/blob/' + GC_REV + '/'
ANNOTATION = ('precision', 'recall', 'f1')
GENECAD_ORIGINAL = ('walnut', 'coffee', 'common-bean', 'nicotiana-sylvestris', 'nicotiana-tabacum')
GENECAD_REVISED = GENECAD_ORIGINAL + ('oil-palm', 'tripterygium', 'artichoke')
GENECAD_FULL = GENECAD_REVISED + ('maize',)


def document(c, key, title, url, statement, basis='data', revision=None, locator=None):
    c.source(key, title, url, kind={'data': 'dataset', 'code': 'repository'}.get(basis, basis),
             version=revision)
    return c.evidence(key + '-review', key, locator or title, statement, basis)


def paper(c, key, title, year, source, status, scope, doi=None, date=None):
    c.put('papers', dict(id=key, title=title, source_id=source.removesuffix('-review'),
                          year=year, doi=doi, publication_date=date, status=status,
                          scope=scope, notes=None))
    c.review('papers', key, 'Inspected named targets, species, fitting and evaluation procedures.', [source])


def model(c, key, title, scope, publication, evidence, architecture, tokens, training, context):
    c.put('models', dict(id=key, name=title, scope=scope, paper_id=publication,
                         description=architecture, evidence_id=evidence, notes=None))
    summary = dict(architecture=architecture, tokenization=tokens, training_data=training, context=context)
    c.put('model_summaries', dict(id=key, **summary))
    for field in summary:
        c.field('model_summaries', key, field, evidence)
    c.review('models', key, 'Reviewed architecture, tokenization, training and context.', [evidence])


def collection(c, key, title, publication, evidence, description):
    c.put('evaluations', dict(id=key, name=title, paper_id=publication,
                              source_id=c.get('evidence', evidence)['source_id'], status='audited',
                              description=description, scope_note='Only evaluated cohorts are shown.',
                              evidence_id=evidence, notes=None))
    c.review('evaluations', key, description, [evidence])


def variant(c, t, suffix, title, evidence, context=None, length=None, revision=None, notes=None):
    return c.put('variants', dict(id=t + '-' + suffix, task_id=t, name=title, dataset_revision=revision,
                                  context=context, input_length=length, target_count=None,
                                  target_unit=None, notes=notes, evidence_id=evidence))


def cohort(c, task, population, evidence, note, v=None):
    existing = next((m for m in c.data['coverage_mappings']
                     if m['task_id'] == task and m['population_id'] == population), None)
    if not existing:
        c.population(task, population, evidence, note, v)
        existing = c.get('coverage_mappings', task + '-mapping-' + population)
    c.put('task_populations', dict(task_id=task, population_id=population, relation='sequence-origin',
                                  evidence_id=evidence, variant_id=v, coverage=note),
          ('task_id', 'population_id', 'relation'))
    existing['evidence_id'] = evidence
    existing['supporting_json'] = json.dumps(sorted(set(json.loads(existing['supporting_json'])) | {evidence}))
    metadata = json.loads(existing['metadata_json'])
    metadata.update(note=note, url=c.get('evidence', evidence)['url'])
    existing['metadata_json'] = json.dumps(metadata, ensure_ascii=False)


def protocol(c, t, suffix, suite, evidence, title, mode, interface, split, unit, metrics,
             component, *, fitted, selection, embeds=False, v=None, population=None):
    p = c.protocol(t + '-' + suffix, t, title, mode, interface, split, unit, evidence,
                   metrics=tuple((m, 'Report independently for each scored cohort and protocol.') for m in metrics),
                   embeddings=embeds, fitted=fitted, selection=selection, variant=v)
    c.put('protocol_collections', dict(protocol_id=p, evaluation_id=suite, evidence_id=evidence),
          ('protocol_id', 'evaluation_id'))
    c.put('protocol_training_components', dict(id=p+'--'+component+'--'+(population or 'all'),
          protocol_id=p, component_id=component, population_id=population,
          rationale='Sequence-pretrained backbone with the cited evaluation protocol.',
          evidence_id=evidence, attribution='curatorial'))
    c.review('protocols', p, 'Inspected the source readout, selection and assessed cohorts.', [evidence])
    return p


def task(c, suite, t, name, target, evidence, features, populations, *, description, label,
         inputs, output, form, unit, kind, limit, status='paper-audited', structure='none',
         scope='restricted-target'):
    c.put('tasks', dict(id=t, name=name, dataset_name=c.get('evaluations', suite)['name'],
                         target=target, description=description, label_basis=label, task_type=kind,
                         status=status, evidence_id=evidence, limitations=limit,
                         input_description=inputs, output_description=output))
    c.member(t, suite, evidence)
    for feature in features:
        c.category(t, feature, evidence, 'The source measures ' + target + '.')
    if 'cds' in features:
        c.put('task_feature_scopes', dict(id=t+'-cds-scope', task_id=t, feature_id='cds',
             scope=scope, rationale=description, evidence_id=evidence))
    axis = {'dense-labels': 'contiguous', 'linked-structure': 'linked',
            'sampled-positions': 'sampled'}.get(form, 'none')
    c.output(t, form, evidence, output, unit, axis=axis, structure=structure)
    for pop in populations:
        cohort(c, t, pop, evidence, 'Scored cohort documented by the source.')
    c.review('tasks', t, description, [evidence], limit)
    return t


def result_resource(c, t, evidence, host, notes):
    source = c.get('sources', c.get('evidence', evidence)['source_id'])
    resource = c.resource(source['id'], source['id'], source['title'], 'results', host,
                          source['url'], evidence, revision=source['version'], notes=notes)
    c.task_resource(t, resource, evidence, relation='results', note=notes)


def plantcaduceus(c):
    sources = next(row for row in c.data['coverage_settings'] if row['key'] == 'sources')
    groups = json.loads(sources['value_json'])
    group = next(row for row in groups if row['id'] == 'plantcad')
    if 'plantcad1' not in group['evaluations']:
        group['evaluations'].insert(0, 'plantcad1')
    group.update(label='PlantCAD1/2 / GeneCAD / Botanic-1',
                 note='PlantCaduceus, PlantCAD2, GeneCAD and BOTANIC-1 evaluations.')
    sources['value_json'] = json.dumps(groups)
    title = 'Cross-species modeling of plant genomes at single-nucleotide resolution using a pretrained DNA language model'
    pub = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC12184517/'
    arch = document(c, 'plantcad1-paper', title, pub,
                    'Caduceus-based DNA language model trained on 16 angiosperm genomes; the main sizes are 20M and 32M.', 'paper',
                    locator='Abstract, Figure 1 and Materials and Methods')
    sites = c.evidence('plantcad1-gene-sites', 'plantcad1-paper', 'Figure 2, Figure S2 and Methods',
        'Four site classifiers use frozen embeddings, primarily XGBoost, with a reported linear ablation. Arabidopsis chromosomes 1–4 supply training and chromosome 5 supplies an in-species test; five named additional plants are transfer tests. BUSCO-supported primary transcripts define positives and local sequence-matched candidate sites supply negatives.')
    constraint = c.evidence('plantcad1-constraint', 'plantcad1-paper', 'Figure 3 and Materials and Methods',
        'A supervised XGBoost model on frozen embeddings fits alignment-derived evolutionary constraint on sorghum chromosomes 1–9, tests on chromosome 10 and transfers to an analogous maize test cohort.')
    variant_ev = c.evidence('plantcad1-variants', 'plantcad1-paper', 'Figures 4–5 and Materials and Methods',
        'The allele score is derived from language model probabilities. Separate tests examine simulated substitutions, population allele frequency proxies and examples of known causal variants.')
    paper(c, 'plantcad1', title, 2025, arch, 'journal', 'primary-model', '10.1073/pnas.2421738122')
    model(c, 'plantcad1', 'PlantCaduceus (PlantCAD1)', 'primary', 'plantcad1', arch,
          'Bidirectional Caduceus with reverse-complement equivariance; 20M and 32M models.',
          'Single-nucleotide DNA tokens', '16 angiosperm genomes', '512 bp for reported downstream comparisons.')
    collection(c, 'plantcad1', 'PlantCaduceus paper evaluations', 'plantcad1', arch,
               'Translation and splice boundaries, evolutionary constraint, and zero-shot variant diagnostics.')
    review = 'collection-plantcad1'
    c.put('project_reviews', dict(id=review, name='PlantCaduceus paper evaluations',
          decision='outside-definition', dedicated=0, reviewed=common.DATE,
          search_scope='Original research paper and associated dataset releases.',
          rationale='The collection documents the model study’s evaluations.', evidence_id=arch))
    c.put('project_review_evaluations', dict(review_id=review, evaluation_id='plantcad1',
          relation='associated-collection', note='Retained as a model-associated evaluation source.',
          evidence_id=arch), ('review_id', 'evaluation_id'))
    c.put('project_review_papers', dict(review_id=review, paper_id='plantcad1',
          relation='associated-model', evidence_id=arch), ('review_id', 'paper_id', 'relation'))
    species = ('arabidopsis', 'rice', 'sorghum', 'maize', 'taxon-3635', 'soybean')
    site_rev = 'ce38574d8a2aa8737167c6d5416a37a82d15eba4'
    data = document(c, 'plantcad1-site-release', 'PlantCaduceus cross-species single-nucleotide annotation release',
                    'https://huggingface.co/datasets/kuleshov-group/cross-species-single-nucleotide-annotation/tree/'+site_rev,
                    'Released train and validation examples and maize, rice and sorghum test files for the four site tasks.',
                    'documentation', site_rev)
    for key, name, feature in (
        ('tis', 'Translation initiation', 'translation-start'), ('tts', 'Translation termination', 'translation-stop'),
        ('donor', 'Splice donor', 'splice'), ('acceptor', 'Splice acceptor', 'splice'),
    ):
        t = task(c, 'plantcad1', 'plantcad1-'+key, name+' site detection', name.lower()+' site identity',
                 sites, (feature,), species, description='Classify annotated sites against candidate motif negatives.',
                 label='BUSCO-supported reference annotation and motif-matched candidates.',
                 inputs='512-bp target-centered genomic DNA', output='Probability that the candidate is an annotated site',
                 form='sampled-positions', unit='candidate site', kind='binary classification',
                 limit='Class prevalence is set by negative sampling. Cross-species transfer does not establish absence from LM pretraining.')
        split = 'Arabidopsis chromosomes 1–4 fit the classifier; chromosome 5 is an in-species test. The other five scored species are external tests.'
        for pop in species:
            role = 'Arabidopsis chromosome 5 within-species test' if pop == 'arabidopsis' else 'Cross-species transfer test'
            cohort(c, t, pop, sites, role)
        for readout in ('XGBoost', 'linear'):
            p = protocol(c, t, readout.lower(), 'plantcad1', sites, 'Frozen '+readout+' probe', 'frozen probe',
                         'Target position embedding → '+readout, split, 'chromosome or recipient genome',
                         ('auprc',), 'pre-genes', fitted=readout+' classifier',
                         selection='Reported fit on Arabidopsis training sites.', embeds=True)
            c.use(t, 'plantcad1', 'plantcad1', sites, p)
        res = c.resource('plantcad1-site-release', 'plantcad1-site-release',
                         'Cross-species single-nucleotide annotation', 'dataset', 'huggingface',
                         c.get('evidence', data)['url'], data, revision=site_rev,
                         notes='Cotton and soybean scores are documented in the paper.')
        c.task_resource(t, res, data)
    t = task(c, 'plantcad1', 'plantcad1-constraint', 'Genome-wide evolutionary constraint',
             'alignment-defined site constraint', constraint, ('genome',), ('sorghum', 'maize'),
             description='Evaluate a supervised constraint classifier on held-out sorghum and cross-species maize.',
             label='Andropogoneae alignment-derived constraint', inputs='Target-centered genomic DNA',
             output='Constraint class probability', form='sampled-positions', unit='target site', kind='binary classification',
             limit='Alignment-derived evolutionary proxy; no general causal effect or individual feature accuracy is implied.')
    split = 'Sorghum chr1–9 fit; chr10 within-species test; maize transfer test.'
    cohort(c, t, 'sorghum', constraint, 'Held-out sorghum chromosome 10.')
    cohort(c, t, 'maize', constraint, 'Separate maize transfer test.')
    p = protocol(c, t, 'xgboost', 'plantcad1', constraint, 'Frozen constraint probe', 'frozen probe',
                 'Target nucleotide embedding → XGBoost', split, 'chromosome / species',
                 ('auprc',), 'pre-genome', fitted='XGBoost classifier', selection='Fit on sorghum chr1–9.', embeds=True)
    c.use(t, 'plantcad1', 'plantcad1', constraint, p)
    constraint_rev = '35cc4dd8923c3a6ade8632d606e76621971040fc'
    e = document(c, 'plantcad1-constraint-release', 'Public evolutionary-constraint cohort',
                 'https://huggingface.co/datasets/plantcad/evolutionary-constraint/tree/'+constraint_rev,
                 'The release includes full and 10k-row sorghum validation Parquets.', 'documentation', constraint_rev)
    res = c.resource('plantcad1-constraint-release', 'plantcad1-constraint-release', 'Evolutionary constraint',
                     'dataset', 'huggingface', c.get('evidence', e)['url'], e, revision=constraint_rev,
                     notes='This release documents sorghum validation; the paper also reports maize transfer.')
    c.task_resource(t, res, e)
    for key, title, target, species, features, labels, notes in (
        ('mutagenesis', 'Simulated substitution score', 'substitution consequence strata', ('sorghum', 'maize'),
         ('genome', 'cds'), 'SnpEff consequence classes', 'Sequence-annotation classes are proxies. The exploratory score uses a compact checkpoint.'),
        ('allele-frequency', 'Population allele-frequency comparison', 'frequency-stratified substitution scores',
         ('maize', 'arabidopsis'), ('genome',), 'Observed population allele frequencies',
         'Frequency varies with sampling, demography and selection; it is a proxy.'),
        ('causal-variants', 'Known causal-variant case studies', 'rank of an established causal variant',
         ('arabidopsis', 'maize'), ('genome', 'cds'), 'Reported causal alleles and neighboring candidate variants',
         'Selected loci, including the known maize sugary1 coding allele; no genome-wide causal accuracy estimate.'),
    ):
        t = task(c, 'plantcad1', 'plantcad1-'+key, title, target, variant_ev, features, species,
                 description=notes, label=labels, inputs='Reference and alternate nucleotide with local genomic sequence',
                 output='Allele likelihood contrast summarized across the named strata or loci', form='diagnostic',
                 unit='allele or locus', kind='diagnostic', limit=notes, scope='mixed')
        p = protocol(c, t, 'score', 'plantcad1', variant_ev, 'Zero-shot allele scoring', 'zero-shot',
                     'Masked nucleotide probabilities', 'Source-defined scored variants; no evaluation-label fitting.',
                     'variant or locus', ('allele-log-odds-shift',), 'pre-genome',
                     fitted='No fitted downstream readout', selection='Use the cited pretrained model.')
        c.use(t, 'plantcad1', 'plantcad1', variant_ev, p)
    e = 'plantcad2-leaderboard-results-ev'
    zero = 'conservation_within_andropogoneae conservation_within_poaceae_non_tis conservation_within_poaceae_tis structural_variant_effect_prediction'.split()
    zero.extend(motif+'_'+kind for motif in ('tis', 'tts', 'donor', 'acceptor')
                for kind in ('recovery', 'core_noncore_classification'))
    for name in zero:
        t = 'plantcad2-'+name
        c.use(t, 'plantcad1', 'plantcad2-leaderboard', e, provenance='external-evaluation',
              note='Official PlantCAD2 leaderboard PlantCAD result at 512 bp; separate from the PlantCaduceus paper protocol.')


def plantcad2(c):
    suite = 'plantcad2-ft'
    t = 'plantcad2-ft-cross_species_acr_train_on_arabidopsis'
    fig = document(c, 'plantcad2-figure4-frozen-acr', 'PlantCAD2 Figure S10 frozen probe scores',
                   PC2+'review/update_figures/benchmark_evo2_embedding_acr/metric.md',
                   'Eleven scored cohorts and ten size/pooling or orientation conditions per cohort, each with average precision for a linear classifier and XGBoost. The column named Neural Network uses a single linear layer.',
                   revision=PC2_REV, locator='Figure 4B and S10; per-species metric table')
    species = ('arabidopsis', 'eutrema', 'poplar', 'common-bean', 'soybean', 'brachypodium',
               'barley', 'rice', 'setaria-viridis', 'sorghum', 'maize')
    split = ('Fit on Arabidopsis. Score Arabidopsis chromosome-held-out validation and ten distinct '
             'transfer species. Arabidopsis is an in-species validation cohort.')
    for pop in species:
        role = 'Scored Arabidopsis validation; training uses separate Arabidopsis chromosomes.' if pop == 'arabidopsis' else 'Scored species transfer test.'
        v = variant(c, t, 's10-'+pop, 'Figure S10: '+c.get('populations', pop)['name'], fig,
                    context=role, length='600 bp', revision=PC2_REV,
                    notes='The linked table has model-size, pooling, orientation and readout scores for this species.')
        cohort(c, t, pop, fig, role, v)
    result_resource(c, t, fig, 'github',
                    '220 per-cohort average-precision values. PlantCAD2 small, medium and large × mean/max; Evo 2-7B × forward, reverse complement, average and concatenation.')
    for readout in ('linear', 'XGBoost'):
        p = protocol(c, t, 'frozen-'+readout.lower(), suite, fig, 'PlantCAD2 frozen '+readout+' probe',
                     'frozen probe', 'Small, medium or large token states → sequence mean or max pooling → '+readout,
                     split, 'chromosome / species', ('ap',), 'pre-chromatin',
                     fitted=readout+' classifier', selection='Fit on the Arabidopsis training partition.', embeds=True)
        c.use(t, 'plantcad2', 'plantcad2', fig, p, note='Figure S10, separate from LoRA.')
        p = 'plantcad2-evo-acr-'+readout
        item = c.get('protocols', p)
        item.update(model_interface='Evo 2-7B frozen last-token state: forward, reverse complement, arithmetic mean of strands, or concatenation',
                    split_rule=split, selection='Fit on the Arabidopsis training partition.',
                    source_evidence_id=fig, notes='Figure S10 plant transfer comparison by the PlantCAD2 authors.')
        for m in c.data['protocol_metrics']:
            if m['protocol_id'] == p:
                m.update(metric_id='ap', evidence_id=fig, aggregation='scikit-learn average_precision_score')
        c.field('protocols', p, 'model_interface', fig)
        c.review('protocols', p, 'Inspected the released per-species score grid and frozen probe code.', [fig])
        for run in c.data['model_evaluations']:
            if run['protocol_id'] == p and run['model_id'] == 'evo2':
                run.update(evidence_id=fig, note='Figure S10 external frozen-embedding comparison.')
    variants_ev = c.get('tasks', t)['evidence_id']
    for n in (300, 600, 1000):
        variant(c, t, 'fig4b-'+str(n), 'Figure 4B LoRA: '+str(n)+' bp', variants_ev, length=str(n)+' bp',
                notes='Peak/background window experiment. The Figure S10 frozen comparison uses 600 bp.')
    original = c.get('tasks', t)
    original.update(description='Classify experimentally defined accessible chromatin regions versus genomic background. Figure 4B reports LoRA; Figure S10 also reports frozen PlantCAD2 and Evo 2 probes.',
                    limitations='Site-level accessibility labels do not establish particular regulatory element classes or pretraining exclusion.')
    c.review('tasks', t, 'Linked Figure 4 and S10 readouts and all reported validation or transfer cohorts.',
             [variants_ev, fig], original['limitations'])

    nine = 'plantcad2-ft-cross_species_acr_train_on_nine_species'
    for table in ('task_populations', 'coverage_mappings'):
        c.data[table][:] = [r for r in c.data[table]
                            if r['task_id'] != nine or r['population_id'] in ('maize', 'barley')]
    for pop, name in (('maize', 'zea_mays'), ('barley', 'hordeum_vulgare')):
        cohort(c, nine, pop, 'plantcad2-acr', 'Held-out species test in Figure 4C/D.', nine+'-test_'+name)

    tf = document(c, 'plantcad2-tf-motif-analysis', 'PlantCAD2 Arabidopsis TF motif analysis',
                  PC2.replace('/blob/', '/tree/')+'review/9_ap2_tf_family',
                  'Figures S8–S9: DREB2 DAP-seq peak analysis includes Evo 2. A separate PlantCAD2 analysis mines sequence up to 1.5 kb upstream of annotated translation starts and reports 104 motifs, 27 matching JASPAR.',
                  'code', PC2_REV)
    for key, name, inputs, desc in (
        ('dreb2', 'DREB2 motifs within DAP-seq peaks', 'Arabidopsis DREB2 DAP-seq peaks',
         'Compare motifs recovered from PlantCAD2 and Evo 2 scores with TF motif profiles.'),
        ('upstream', 'Motif discovery upstream of translation starts',
         'Arabidopsis TAIR10 sequence up to 1.5 kb upstream of annotated translation starts',
         'TF-MoDISco clusters PlantCAD2 attribution patterns; 27 of 104 motifs have a JASPAR match.'),
    ):
        t = task(c, 'plantcad2-zero', 'plantcad2-tf-'+key, name, 'recovered transcription-factor sequence motifs',
                 tf, ('tfbs',), ('arabidopsis',), description=desc, label='DAP-seq loci or JASPAR motif reference',
                 inputs=inputs, output='Recovered motif profiles and database matches', form='diagnostic',
                 unit='motif', kind='diagnostic', limit='Sequence motif recovery does not measure accuracy of promoter or enhancer annotation.')
        p = protocol(c, t, 'attribution', 'plantcad2-zero', tf, 'Attribution motif discovery',
                     'zero-shot diagnostic', 'Sequence attribution → TF-MoDISco; profile comparison with Tomtom',
                     'Source-defined Arabidopsis input cohort; no fitted supervised predictor.',
                     'motif / input cohort', (), 'pre-enhancers', fitted='Motif clustering',
                     selection='Use the published motif clustering and matching configuration.')
        c.use(t, 'plantcad2', 'plantcad2', tf, p)
        if key == 'dreb2':
            c.use(t, 'evo2', 'plantcad2', tf, provenance='external-evaluation',
                  note='External Evo 2 DREB2 motif comparison in Figure S8.')

    expression_species = ('arabidopsis', 'poplar', 'rice', 'maize')
    for key, name, file, metrics, desc in (
        ('max', 'Maximum expression regression', 'max_exp_performance', ('pearson', 'spearman'),
         'Predict maximum RNA-seq expression across available samples.'),
        ('high-off', 'High versus off expression', 'on_off_performance', ('ap', 'auroc'),
         'Compare high-expression genes (upper quartile) with the low/off group; exclude the middle.'),
        ('on-off', 'On versus off expression', 'on_off_performance', ('ap', 'auroc'),
         'Predict RNA-seq expression on/off across all eligible genes.'),
    ):
        e = document(c, 'plantcad2-expression-pilot-'+key, 'PlantCAD2 repository: '+name,
                     PC2+'pipelines/expression_angiosperm/figures/'+file+'.ipynb',
                     desc+' Committed outputs show Arabidopsis, black cottonwood, rice and maize.',
                     revision=PC2_REV)
        t = task(c, suite, 'plantcad2-expression-pilot-'+key, name+' (repository pilot)',
                 name.lower(), e, ('gene', 'regulatory'), expression_species,
                 description=desc, label='Gene-level aggregated RNA-seq expression',
                 inputs='Gene-anchored Arabidopsis and recipient plant DNA windows',
                 output='Gene-level expression score', form='isolated', unit='gene',
                 kind='regression' if key == 'max' else 'binary classification',
                 limit='Repository pilot separate from the journal leaf and maize NAM tasks. Prepared inputs for other species do not establish measured results.')
        for pop in expression_species:
            cohort(c, t, pop, e, 'Arabidopsis held-out validation group 5.' if pop == 'arabidopsis' else 'Scored species transfer recipient.')
        for n in (2048, 8192):
            variant(c, t, 'context-'+str(n), str(n)+' bp context', e, length=str(n)+' bp', revision=PC2_REV)
        p = protocol(c, t, 'pilot', suite, e, 'Arabidopsis expression transfer pilot', 'fitted readout',
                     'Gene-anchored sequence → gene-level prediction',
                     'Fit on Arabidopsis non-group-5 rows; score Arabidopsis group 5 and the three plotted recipients.',
                     'gene / recipient species', metrics, 'pre-genes', fitted='Task-specific supervised predictor',
                     selection='Use the runs shown in the committed figure notebook.')
        c.use(t, 'plantcad2', 'plantcad2', e, p, provenance='released-example')
        result_resource(c, t, e, 'github', 'Committed pilot figures and results.')

    e = document(c, 'plantcad2-lloyd-essentiality-pilot', 'PlantCAD2 Lloyd essentiality pilot',
                 PC2+'pipelines/Lloyd_2015_essential_genes/figures/performance_evalution.ipynb',
                 'Committed evaluation plots show PlantCAD2 88M on Arabidopsis genes with Lloyd Lethal versus other labels.',
                 revision=PC2_REV)
    t = task(c, suite, 'plantcad2-lloyd-essentiality', 'Arabidopsis gene essentiality (repository pilot)',
             'lethal versus other gene labels', e, ('gene',), ('arabidopsis',),
             description='Use a composite sequence score at annotated translation and splice boundaries to rank genes.',
             label='Lloyd et al. Arabidopsis lethal/other labels', inputs='Annotated gene-boundary sequence contexts',
             output='Gene-level essentiality ranking', form='isolated', unit='gene', kind='binary classification',
             limit='Only the displayed Arabidopsis run is credited. Translation and splice boundaries are score inputs.')
    p = protocol(c, t, 'pilot', suite, e, 'Composite annotated-site likelihood', 'zero-shot',
                 'Combine translation initiation, termination, donor and acceptor likelihood summaries.',
                 'Source-defined Arabidopsis gene cohort.', 'gene', ('ap', 'auroc'), 'pre-genes',
                 fitted='No additional supervised readout identified in the plotted analysis.',
                 selection='Use the PlantCAD2 88M run shown in the notebook.')
    c.use(t, 'plantcad2', 'plantcad2', e, p, provenance='released-example')
    result_resource(c, t, e, 'github', 'Scored Arabidopsis pilot only.')

    for short, path, key in (
        ('Poaceae and Andropogoneae context', 'review/update_figures/Figure2/Figure2B_results.tsv',
         'plantcad2-conservation_within_andropogoneae'),
        ('NAM maximum expression', 'review/update_figures/add_mse_in_expression/exp-max.tsv', 'plantcad2-ft-maximum-expression'),
        ('Leaf expression', 'review/update_figures/add_mse_in_expression/exp-leaf-abs.tsv', 'plantcad2-ft-cross_species_leaf_absolute_expression'),
        ('Leaf translation', 'review/update_figures/add_mse_in_expression/te-abs.tsv', 'plantcad2-ft-cross_species_leaf_absolute_translation'),
    ):
        e = document(c, key+'-result-file', 'PlantCAD2 '+short+' result file', PC2+path,
                     'Per-protocol values from the revision repository; consult the linked source for score and context columns.', revision=PC2_REV)
        result_resource(c, key, e, 'github', 'Reported results and conditions.')
    for label, path, key in (
        ('potato GERP', 'review/3_potato_deleterious_mutations/5_figures/metric.md', 'potato-gerp'),
        ('Arabidopsis deletion phastCons', 'review/7_phastcons/model_performance_phastcons.tsv',
         'structural_variant_effect_prediction'),
    ):
        e = document(c, 'plantcad2-'+key+'-additional-results', 'PlantCAD2 '+label+' results', PC2+path,
                     'Reported results under the named conservation or deletion scoring definition.',
                     revision=PC2_REV)
        result_resource(c, 'plantcad2-'+key, e, 'github', 'Separate score conditions from the same study.')


def genecad(c):
    suite = 'genecad'
    model(c, 'genecad', 'GeneCAD', 'evaluation-source', 'genecad', 'genecad-paper-methods',
          'PlantCAD2 annotation adaptation with a ModernBERT head, constrained decoding and optional protein-based refinement.',
          'Single-nucleotide DNA tokens', 'Historical frozen-backbone and revised unfrozen models have distinct plant reference sets.',
          '8,192-bp annotation windows; genome-wide decoder.')
    c.review('models', 'genecad', 'Distinguish the historical frozen and revised unfrozen GeneCAD adaptations.',
             ['genecad-paper-methods', 'genecad-release-overview-ev'],
             'NTv3 evaluates the separately identified GeneCAD v0.3.0 comparator.')
    for run in c.data['model_evaluations']:
        if run['model_id'] == 'plantcad2' and (
            run['task_id'].startswith('genecad-') or '-protocol-genecad-' in (run['protocol_id'] or '')
        ):
            run['model_id'] = 'genecad'

    legacy = c.get('tasks', 'genecad-legacy-nucleotide')
    legacy['limitations'] += ' The paper scores per-base annotation labels; the displayed aggregate does not independently validate UTR ends.'
    for t in ('genecad-legacy-nucleotide', 'genecad-legacy-exon', 'genecad-legacy-transcript'):
        cats = c.data['task_categories']
        cats[:] = [r for r in cats if not (r['task_id'] == t and r['category_id'] in ('utr5', 'utr3'))]
        c.category(t, 'utr', 'genecad-paper-methods', 'UTR-inclusive annotation; no standalone 5′- or 3′-UTR accuracy is inferred.')
        c.field('tasks', t, 'limitations', 'genecad-paper-methods', 'Historical aggregate endpoints pool UTRs.')

    example = document(c, 'genecad-arabidopsis-example', 'GeneCAD Arabidopsis evaluation example',
                       'https://github.com/plantcad/genecad#outputs-2',
                       'README reports CDS exon, transcript and locus scores; full-exon base, intron and intron chain scores; separate coding start/stop, donor/acceptor and BUSCO.',
                       'documentation')
    example_limit = ('README scored example on Arabidopsis, a GeneCAD training species. The output alone does '
                     'not establish a held-out split or exact checkpoint.')
    for base, f1 in (
        ('cds-exon', '0.8835'), ('cds-transcript', '0.6613'), ('cds-locus', '0.7338'),
        ('boundary-start', '0.8589'), ('boundary-stop', '0.8580'),
        ('boundary-donor', '0.8940'), ('boundary-acceptor', '0.8915'), ('busco', '99.1% complete'),
    ):
        t = 'genecad-'+base
        v = variant(c, t, 'arabidopsis-readme', 'Arabidopsis README example', example,
                    context='Arabidopsis thaliana', notes=example_limit+' Reported '+('BUSCO: ' if base=='busco' else 'F1: ')+f1+'.')
        cohort(c, t, 'arabidopsis', example, example_limit, v)
        p = protocol(c, t, 'arabidopsis-readme', suite, example, 'Arabidopsis README output',
                     'released-example', 'GeneCAD genome annotation → documented output comparison',
                     example_limit, 'genomic annotation', ('busco-complete',) if base == 'busco' else ANNOTATION,
                     'pre-coding' if base == 'busco' else 'pre-genes',
                     fitted='Published GeneCAD adaptation', selection='README example checkpoint unspecified.',
                     v=v, population='arabidopsis')
        c.use(t, 'genecad', 'genecad', example, p, provenance='released-example', note=example_limit)

    utr = document(c, 'genecad-full-exon-result', 'GeneCAD revised UTR-inclusive annotation metrics',
                   GC+'analysis/source_data/06_metrics/utr_metrics.tsv',
                   'Full-exon GffCompare base, exon, intron, intron chain, transcript and locus metrics. The score file reports 528 tool/mode/level records across nine species.',
                   revision=GC_REV)
    ends = document(c, 'genecad-utr-presence', 'GeneCAD revised 5′ and 3′ UTR presence',
                    GC+'analysis/source_data/06_metrics/utr_presence.tsv',
                    'Counts of transcripts bearing 5′, 3′ or both UTRs; presence counts are not coordinate accuracy.',
                    revision=GC_REV)
    for key, name, features, form, structure, readme_f1 in (
        ('base', 'Full-exon nucleotide overlap', ('exon', 'utr'), 'dense-labels', 'none', '0.8065'),
        ('exon', 'Exact full-exon boundaries', ('exon', 'utr'), 'element-set', 'none', None),
        ('intron', 'Exact paired splice junction', ('intron', 'splice-junction'), 'element-set', 'none', '0.8523'),
        ('chain', 'Intron chain in full transcripts', ('intron', 'splice-junction'), 'linked-structure', 'splice-pattern', '0.4610'),
        ('transcript', 'Full-transcript structure', ('gene', 'transcript', 'exon', 'utr'), 'linked-structure', 'full-transcript', None),
        ('locus', 'Locus with a matching full transcript', ('gene', 'transcript', 'exon', 'utr'), 'linked-structure', 'gene-locus', None),
    ):
        t = task(c, suite, 'genecad-full-'+key, name, name.lower(), utr, features, GENECAD_FULL,
                 description='Score the named full-annotation endpoint, with UTR-inclusive exon definitions.',
                 label='Reference protein-coding annotation with full exons', inputs='GeneCAD and baseline GFF3 annotations',
                 output=name, form=form, unit=name.lower(), kind='structured prediction',
                 limit='Reported per-species comparisons. The pooled exon/transcript endpoints do not score 5′ or 3′ UTRs independently.',
                 status='artifact-audited', structure=structure)
        c.category(t, 'dense-annotation', utr, 'Scores structured output from dense genome annotation.', 'measured')
        for pop in GENECAD_FULL:
            note = 'Separate maize contrast with unequal training exposure across tools.' if pop == 'maize' else 'Held-out angiosperm reference in the revised benchmark.'
            cohort(c, t, pop, utr, note)
        result_resource(c, t, utr, 'huggingface', 'Full-exon reference comparison metrics.')
        for mode in ('default', 'strict'):
            v = variant(c, t, mode, 'Revised GffCompare '+mode, utr, revision=GC_REV,
                        notes='Strict uses exact terminal coordinates; default permits the scorer’s terminal tolerance.')
            p = protocol(c, t, mode, suite, utr, 'Full-exon GffCompare '+mode, 'full fine-tune',
                         'Full exon and intron coordinates scored against the reference',
                         'Eight held-out angiosperms, plus the separately reported maize cohort.',
                         'species / annotation unit', ANNOTATION, 'pre-genes',
                         fitted='Released GeneCAD adaptation', selection='Use the named released predictions.', v=v)
            c.use(t, 'genecad', 'genecad', utr, p, provenance='original-release')
        if readme_f1:
            v = variant(c, t, 'arabidopsis-readme', 'Arabidopsis README example', example,
                        context='Arabidopsis thaliana', notes=example_limit+' Reported F1: '+readme_f1+'.')
            cohort(c, t, 'arabidopsis', example, example_limit, v)
            p = protocol(c, t, 'arabidopsis-readme', suite, example, 'Arabidopsis README output',
                         'released-example', 'Full-exon and intron overlap from the README example',
                         example_limit, 'annotation unit', ANNOTATION, 'pre-genes',
                         fitted='Published GeneCAD adaptation', selection='README example checkpoint unspecified.',
                         v=v, population='arabidopsis')
            c.use(t, 'genecad', 'genecad', example, p, provenance='released-example')
        if key in ('exon', 'transcript'):
            result_resource(c, t, ends, 'huggingface', 'Descriptive UTR presence counts, separate from accuracy.')
    limits = 'The results are tied to their documented release and scoring conditions.'
    metrics_root = 'analysis/source_data/06_metrics/'
    diagnostics = (
        ('single-isoform', 'Longest predicted CDS isoform rescoring', 'd18_single_isoform', GENECAD_FULL,
         ('cds',), 'Re-score with only the longest-CDS predicted transcript per gene; all reference isoforms remain eligible.',
         ANNOTATION, 'pre-coding', 'Reference coding-only gene models'),
        ('locus-strata', 'CDS locus recovery by reference strata', 'd17_strata.tsv', GENECAD_FULL,
         ('cds',), 'Report recovery by exon count and, where available, RNA-seq abundance; paired comparisons use a separate McNemar table.',
         ('recall',), 'pre-coding', 'Reference CDS loci; expression and structure strata'),
        ('rna-junction-support', 'RNA-seq support for predicted intron chains', 'rnaseq_support', GENECAD_ORIGINAL,
         ('intron', 'splice-junction'), 'Measure whether any or all predicted introns have RNA-seq support, split by reference match including novel loci.',
         ('validation-rate',), 'pre-genes', 'BRAKER3 bam2hints RNA-seq introns'),
        ('training-ablation', 'Pretraining and two-species annotation ablations', 'revision_cds_metrics.tsv', GENECAD_REVISED,
         ('cds',), 'Revised random initialization (NOPT) and two-species training (SP2) ablations on eight held-out genomes.',
         ANNOTATION, 'pre-coding', 'Revised coding-only references'),
        ('decoder-ablation', 'Decoder and ReelProtein ablations', 'wp7_cds_metrics.tsv', GENECAD_ORIGINAL,
         ('cds',), 'Compare plain, frame-aware and hybrid decoding plus optional ReelProtein filtering using the same base predictions.',
         ANNOTATION, 'pre-coding', 'Revised coding-only references'),
        ('maize-curated-genes', 'Curated maize CDS gene recovery', 'maize_gene_matches.tsv', ('maize',),
         ('cds',), 'Score recovery of 417 classical genes and 119 NLRs, distinguishing strict, equal and contained matches.',
         ('recall',), 'pre-coding', 'Published curated maize gene cohorts'),
    )
    for key, name, path, populations, features, description, metrics, component, label in diagnostics:
        is_dir = path in ('d18_single_isoform', 'rnaseq_support')
        base = GC.replace('/blob/', '/tree/') if is_dir else GC
        e = document(c, 'genecad-'+key+'-results', 'GeneCAD revision: '+name, base+metrics_root+path,
                     description, revision=GC_REV)
        t = task(c, suite, 'genecad-'+key, name, name.lower(), e, features, populations,
                 description=description, label=label, inputs='Released whole-genome GeneCAD predictions and reference evidence',
                 output='Separate scores per named protocol or cohort', form='diagnostic', unit='species / evaluated group',
                 kind='diagnostic', limit=limits, status='artifact-audited')
        p = protocol(c, t, 'released', suite, e, name, 'released annotation diagnostic',
                     description, 'Source-defined held-out or separately reported species cohorts.',
                     'species / evaluated group', metrics, component,
                     fitted='Use the cited trained or ablation conditions', selection='Use the named released runs.')
        c.use(t, 'genecad', 'genecad', e, p, provenance='original-release')
        result_resource(c, t, e, 'huggingface', 'Released per-organism comparison results.')
        if key == 'locus-strata':
            paired = document(c, 'genecad-locus-paired-tests', 'GeneCAD paired CDS locus tests',
                              GC+metrics_root+'d17_mcnemar.tsv',
                              'McNemar tests compare same-reference-locus recovery; they measure sensitivity differences.',
                              revision=GC_REV)
            result_resource(c, t, paired, 'huggingface', 'Paired locus recovery counts.')
        if key == 'maize-curated-genes':
            for name, n in (('classical genes', 417), ('NLR genes', 119)):
                c.count(t, n, name, e)
    e = document(c, 'genecad-historical-ablation-results', 'GeneCAD 2025 annotation ablations',
                 'https://pmc.ncbi.nlm.nih.gov/articles/PMC12637538/',
                 'Figure 4a scores coding annotation across the original held-out cohorts including separately reported maize.',
                 'paper', locator='Figure 4a')
    t = task(c, suite, 'genecad-historical-ablation', 'Historical coding annotation ablations',
             'CDS annotation accuracy across original adaptation conditions', e, ('cds',), GENECAD_ORIGINAL+('maize',),
             description='Historical paper evaluates model and pipeline conditions with the original coding scorer.',
             label='Original reference CDS annotations', inputs='Historical GeneCAD coding predictions',
             output='CDS structure metrics by ablation', form='diagnostic', unit='species / coding structure',
             kind='diagnostic', limit='Historical frozen backbone and fit/evaluation differ from the revised release.')
    p = protocol(c, t, 'figure4a', suite, e, 'Historical paper ablation', 'annotation diagnostic',
                 'Compare original GeneCAD conditions with the source CDS scoring procedure',
                 'Five historical held-out species plus separate maize comparison.', 'species / coding structure',
                 ANNOTATION, 'pre-coding', fitted='Adaptation conditions in the 2025 paper',
                 selection='Paper-defined ablation conditions.')
    c.use(t, 'genecad', 'genecad', e, p)
    e = document(c, 'genecad-mmlr-support', 'GeneCAD revision MMLR curation readout',
                 GC+'analysis/source_data/03_mmlr/fit_v1/mmlr_fit_report.json',
                 'Arabidopsis and rice are cross-fitted against peptide support; source also evaluates maize, soybean and tomato separately.',
                 revision=GC_REV)
    t = task(c, suite, 'genecad-mmlr-support', 'Peptide support for transcript curation',
             'transcript support ranking under motif and model likelihood features', e, ('gene', 'transcript'),
             ('arabidopsis', 'rice', 'maize', 'soybean', 'tomato'),
             description='Assess MMLR reference curation on cross-fitted and external peptide evidence.',
             label='Positive/unlabeled proteomic support', inputs='Transcript models and sequence-derived curation features',
             output='Transcript-level support score', form='diagnostic', unit='transcript', kind='diagnostic',
             limit='Unlabeled transcripts are not verified negatives. This diagnostic assesses label support.')
    for pop in ('arabidopsis', 'rice', 'maize', 'soybean', 'tomato'):
        cohort(c, t, pop, e, 'Cross-fitted transcript support.' if pop in ('arabidopsis', 'rice') else 'External peptide support validation.')
    p = protocol(c, t, 'cross-fit', suite, e, 'MMLR cross-fit and external peptide checks', 'fitted label curation',
                 'Motif and sequence likelihood features → positive/unlabeled transcript support',
                 'Cross-fit Arabidopsis and rice; assess maize, soybean and tomato using independent support evidence.',
                 'transcript / species', ('auroc', 'ap'), 'pre-genes',
                 fitted='MMLR curation model', selection='Release-defined folds and external support tables.')
    c.use(t, 'genecad', 'genecad', e, p, provenance='original-release')
    result_resource(c, t, e, 'huggingface', 'Cross-fitted fit report.')
    for key, path in (('maize', 'validation_maize/Zmays_mmlr_validation.json'),
                      ('soybean-tomato', 'validation_pride/pride_mmlr_validation.json')):
        e = document(c, 'genecad-mmlr-'+key, 'GeneCAD MMLR external peptide check: '+key,
                     GC+'analysis/source_data/03_mmlr/'+path,
                     'Released analysis of transcript support outside the fitted species.', revision=GC_REV)
        result_resource(c, t, e, 'huggingface', 'External proteomics evidence and results.')


def split_designs(c):
    design = 'design-plantcad1-transfer'
    sites = 'plantcad1-gene-sites'
    constraint = 'plantcad1-constraint'
    c.put('split_designs', dict(id=design, name='PlantCaduceus: chromosome and species transfer',
          layer='supervised', sort_order=1202,
          partition_rule='Site readouts fit on Arabidopsis chromosomes 1–4 and test on chromosome 5 and five transfer species. Constraint readouts fit on sorghum chromosomes 1–9, test on chromosome 10, and transfer to maize.',
          selection_rule='Compare the reported frozen-embedding readouts. Fit PlantCaduceus readouts using the designated training chromosomes.',
          interpretation='Downstream chromosome/species separation does not establish absence from model pretraining. Both assays use source-defined positive and negative candidates.'))
    c.put('split_design_evaluations', dict(design_id=design, evaluation_id='plantcad1'),
          ('design_id', 'evaluation_id'))
    for field in ('partition_rule', 'selection_rule', 'interpretation'):
        for evidence in (sites, constraint):
            c.put('split_design_evidence', dict(design_id=design, field=field, evidence_id=evidence),
                  ('design_id', 'field', 'evidence_id'))
    for strategy in ('chromosome', 'taxon'):
        key = 'split-strategy-'+strategy
        c.put('split_design_strategies', dict(design_id=design, strategy_id=key), ('design_id','strategy_id'))
        evaluated = ['plantcad1-'+site+'-'+readout for site in ('tis', 'tts', 'donor', 'acceptor')
                     for readout in ('xgboost', 'linear')]
        for p in evaluated+['plantcad1-constraint-xgboost']:
            c.put('split_design_protocols', dict(design_id=design, protocol_id=p),
                  ('design_id', 'protocol_id'))
            c.put('split_protocol_strategies', dict(protocol_id=p, strategy_id=key,
                  note='Within-species chromosome holdout and separate cross-species transfer tests.',
                  evidence_id=constraint if p.startswith('plantcad1-constraint') else sites),
                  ('protocol_id', 'strategy_id'))


def populate(data):
    previous = common.DATE
    common.DATE = '2026-12-07'
    try:
        c = Catalogue(data)
        plantcaduceus(c)
        plantcad2(c)
        genecad(c)
        split_designs(c)
    finally:
        common.DATE = previous
    return data
