"""Protocol-specific retrieval/context assignments, independent of draft selection.

Primary sequence diagnostics move out of Broad / unspecified. Biological
comparisons retain their feature columns and gain a cited context protocol.
"""
import json
from common import Catalogue

FEATURE='context-retrieval'
DEFINITION=('Retrieve information from earlier in the same input sequence, measure a distant '
    'perturbation response, or explicitly compare evaluation outcomes across input context lengths. '
    'Only the cited protocol arms qualify. Long inputs, model size or checkpoint training context alone '
    'do not qualify. Biological context comparisons also retain their target-feature classifications.')


def populate(d):
    c=Catalogue(d)
    c.put('categories',dict(id=FEATURE,dimension='region',name='Retrieval / context length',
        definition=DEFINITION,accommodation=None))
    settings={r['key']:json.loads(r['value_json']) for r in d['coverage_settings']}
    for key in ['features','groupedFeatures']:
        specs=settings[key]
        if not any(r['id']==FEATURE for r in specs):
            before='genome' if key=='features' else 'broad-context'
            i=next(i for i,r in enumerate(specs) if r['id']==before)
            specs.insert(i,dict(id=FEATURE,label='Retrieval / context length',
                group=specs[i]['group'],definition=DEFINITION))
    settings['featureGroups']=[dict(label=g,ids=[r['id'] for r in settings['features'] if r['group']==g])
        for g in dict.fromkeys(r['group'] for r in settings['features'])]
    for row in settings['groupedFeatures']:
        if row['id']=='chromatin-organization':
            row['definition']='Predict, design or analyze sequences at boundaries between chromatin domains, including topologically associating domains (TADs). Attention enrichment is a diagnostic, not boundary detection.'
    for key in ['features','featureGroups','groupedFeatures']:
        c.put('coverage_settings',dict(key=key,value_json=json.dumps(settings[key],ensure_ascii=False)),('key',))

    # Full Methods 4.4 resolves the old unplaced origin: both strings are random
    # DNA, rather than an unspecified biological genome or a plant cohort.
    d['coverage_mappings']=[m for m in d['coverage_mappings'] if m['task_id']!='ceno-niah']
    c.population('ceno-niah','synthetic','final-ceno-niah-protocol',
        'Random DNA needle and random DNA haystack; no biological source species (Methods 4.4).')
    c.get('tasks','ceno-niah').update(
        description='Measure how mutations in an inserted random-DNA needle influence an identical terminal query in random DNA; this is not exact generated key/value recovery.',
        input_description='Random 100-bp needle inserted into random DNA at controlled depths; identical 100-bp terminal query; 32k/64k/131k/1M-bp contexts.')
    c.get('protocols','ceno-niah-protocol')['name']='CENO needle/query perturbation diagnostic'
    for field in ['description','input_description']:
        c.field('tasks','ceno-niah',field,'final-ceno-niah-protocol')

    # Distinct target/readout: attention enrichment is not the fitted boundary probe.
    attention=c.evidence('context-ceno-tad-attention','ceno-paper','Methods 4.5, pp24–25',
        'At matched human/mouse TAD loci, compare 8192 and 131072 token contexts. '
        'Mean-pool Q/K within 128-bp bins, compute causal QK softmax attention, average heads/layers '
        'and score log2(mean within-boundary attention / mean across-boundary attention). '
        'Five human cell types and five mouse cell/tissue settings; report species means and SEM. '
        'Retain Strong 4DN boundaries with score >=0.5; sample up to 128 positive windows per source, not a reported actual retained total. '
        'CENO 300M/600M/1B and Evo 2 7B have base/extended checkpoint controls. Both checkpoint and '
        'input context vary, so this is not an isolated inference-context intervention.',
        url=c.get('sources','ceno-paper')['url']+'#page=25')
    c.put('tasks',dict(id='ceno-tad-attention',name='TAD attention enrichment by context length',
        dataset_name='Human/mouse Hi-C TAD panels',
        target='Within-boundary versus across-boundary attention enrichment',
        description='Compare matched-locus attention enrichment across short and extended contexts. '
                    'This is an attention diagnostic, distinct from boundary-centered sequence classification.',
        task_type='attention diagnostic analysis',label_basis='Source Hi-C boundary intervals and within/across masks',
        status='paper-audited',evidence_id=attention,
        limitations='The report supplies processing and model/context comparisons but not a frozen '
            'complete locus list, input windows or score table. Input length and checkpoint training '
            'stage vary together; attention enrichment does not establish boundary detection or causality.',
        input_description='Matched boundary-centered genomic loci; 8192/131072 token model contexts',
        output_description='Log2 within/across-boundary mean-attention ratio per locus; species means and SEM'))
    c.output('ceno-tad-attention','diagnostic',attention,'Log2 within/across attention enrichment',
        'TAD locus; species aggregate',rationale='Attention-derived region statistic, not a predicted boundary label.')
    c.category('ceno-tad-attention','chromatin-boundary',attention,'Source-defined TAD intervals.','target')
    c.category('ceno-tad-attention','long-context',attention,'Explicit matched-locus context comparison.','relevance')
    c.category('ceno-tad-attention','interpretability',attention,'Attention enrichment diagnostic.','relevance')
    c.category('ceno-tad-attention','model-development',attention,'Assess sequence-context use.','relevance')
    c.member('ceno-tad-attention','ceno-evals',attention)
    for pop in ['human','mouse']:
        c.population('ceno-tad-attention',pop,attention,'Five source-defined cell/tissue conditions per species.')
    c.put('metrics',dict(id='attention-log-enrichment',name='Log2 attention enrichment',
        definition='Log2 ratio of mean within-boundary attention to mean across-boundary attention.',direction='higher'))
    cp=c.protocol('ceno-tad-attention-context','ceno-tad-attention','Matched-locus TAD attention context comparison',
        'zero-shot attention diagnostic','128-bp pooled Q/K; causal attention averaged over selected heads/layers',
        'Matched loci across source cell/tissue conditions and model/context settings; no fitted readout.',
        'TAD locus',attention,metrics=[('attention-log-enrichment','Species mean and standard error over loci/conditions')],
        fitted='No fitted downstream component',selection='Source-selected layers/heads and TAD loci; no independent selection cohort is released.',
        notes='8k and 131k input contexts use different training-stage checkpoints; distinguish from a same-checkpoint context ablation.')
    c.count('ceno-tad-attention',128,'positive windows per source (upper cap)',attention,
        split='sampling cap',protocol=cp,qualifier='At most 128 positives per source; five human and five mouse sources. Actual retained counts and full windows are not released; do not treat this cap as a measured denominator.')
    for model in ['ceno','evo2']:
        c.use('ceno-tad-attention',model,'ceno',attention,protocol=cp,
            provenance='original-paper' if model=='ceno' else 'external-evaluation')
    c.review('tasks','ceno-tad-attention','Full Methods 4.5; distinct attention target, species, metric and context/checkpoint qualifications.',[attention],
        'Original full locus manifest and numerical score table are not released.')
    c.review('protocols',cp,'Matched-locus attention computation and reported aggregation.',[attention],
        'Context and checkpoint stage vary together; published model inference was not rerun.')
    c.limit('tasks','ceno-tad-attention','evaluation-data','not-released',
        'Complete retained locus/input/score manifest is absent from the inspected release.',attention)

    def assign(protocol,evidence,rationale,relation='additional',populations=(None,)):
        for pop in populations:
            c.put('protocol_categories',dict(id=protocol+'-'+FEATURE+('-'+pop if pop else ''),
                protocol_id=protocol,category_id=FEATURE,population_id=pop,relation=relation,
                rationale=rationale,evidence_id=evidence))

    for protocol,eid,reason in [
        ('carbon-niah-protocol','carbon-final-niah-code','Generated exact key/value retrieval across length, depth and distractors.'),
        ('carbon-niah-likelihood-diagnostic','carbon-final-niah-code','Auxiliary positive/negative likelihood preference on the same retrieval inputs; not exact generated recovery.'),
        ('botanic1-niah-protocol','botanic-final-niah','Parallel masked-value recovery across sequence lengths and insertion depths.'),
        ('evo-needle-haystack-protocol','evo2-needle-diagnostic-method','Categorical-Jacobian repeated-pattern influence across length and insertion depth; not decoded accuracy.'),
        ('ceno-niah-protocol','final-ceno-niah-protocol','Distant needle/query perturbation response across length and insertion depth; not exact key/value recovery.'),
        ('botanic1-pseudo-perplexity-protocol','botanic-final-pppl','Matched masked positions and nested contexts; the source also reports fixed-length checkpoint comparisons.'),
    ]:assign(protocol,eid,reason,'primary')
    assign('plantcad2-pretraining-mlm-central','plantcad2-mlm-diagnostic',
        'Fixed central masked target; contexts 512/1024/2048/4096/8192 bp. Random-mask protocol is excluded.')
    assign('evo-genetic-code-preferences-protocol','evo2-genetic-code-figure-contexts',
        'Codon-likelihood comparisons across input lengths; plotted ciliate contexts include 50 bp. '
        'Source taxon/code and 50 versus 100 bp minimum discrepancies remain in the task evidence.')
    # Evo 1 comparisons do not extend the added Evo 2 archaeal cohort.
    pops={p['id']:p for p in d['populations']}
    def is_archaea(pop):
        while pop:
            if pop=='archaea':return True
            pop=pops[pop]['parent_id']
        return False
    bac=sorted({m['population_id'] for m in d['coverage_mappings'] if m['task_id']=='evo-deg'
                and m['population_id'] and not is_archaea(m['population_id'])})
    assign('evo1-evo-deg-score','evo1-essentiality','Gene-only versus 8192/65536-bp context; original Evo 1 bacterial cohorts only.',populations=bac)
    assign('evo1-evo-phage-essential-score','evo1-essentiality','Gene-only versus 8192/65536-bp context in the two original phage cohorts.')
    for target in ['conservation_within_andropogoneae','conservation_within_poaceae_non_tis','conservation_within_poaceae_tis']:
        assign('plantcad2-'+target+'-mlm','plantcad2-context',
            'Fixed central conservation target scored after 512–8192-bp centered input crops.')
    for target in ['cross_species_acr_train_on_nine_species','cell_type_specific_acr']:
        assign('plantcad2-ft-'+target+'-lora','plantcad2-context',
            '600–4600-bp context comparison with the central 600-bp accessibility target retained.')
    for target in ['cross_species_leaf_on_off_expression','cross_species_leaf_absolute_expression']:
        assign('plantcad2-ft-'+target+'-lora','plantcad2-context',
            'Source expression context comparison increases upstream/downstream sequence from 1 to 4 kb while retaining the gene target.')
    for protocol in ['botanic1-long-atac-protocol','botanic1-long-atac-central-lora','botanic1-long-atac-frozen-fixed','botanic1-long-atac-frozen-learned']:
        assign(protocol,'botanic-final-long-atac',
            'Context-length sweep on matched maize accessibility targets. Pooling/adaptation differ by arm; '
            'effective LoRA learning rate changes with context in the reported recipe, so length is not the only intervention.')
    for target in ['ntv3-agro-expression','ntv3-agro-translation']:
        assign(target+'-protocol','ntv3-final-agro',
            'Matched gene cohorts across TSS-centered input lengths; labels and homology-based partitions retained. '
            'Ribo-seq TPM is a translation proxy, not measured protein abundance.')
    # Native profile tasks retain their dataset × assay target identity. Add
    # the length-comparison arm instead of relabeling ordinary 1-Mb prediction.
    native=c.evidence('context-ntv3-native-lengths','ntv3-paper','Methods 4.3.9; Supplementary Fig. A.4a; Data availability',
        'Single-length and mixed-length NTv3 checkpoints evaluated at seven input lengths, 16 kb–1 Mb. '
        'Identical scored regions are 393216-bp supervised centers of 1-Mb inputs. At shorter lengths, '
        'abut the supervised 37.5% centers of consecutive tiles, scoring the same bases at every length. '
        'Pearson correlation of predicted/observed log1p tracks at 1-bp resolution, pooled over regions, '
        'averaged over tracks/species. Select the mixed-length checkpoint after 5B tokens by validation '
        'accuracy averaged over six shorter lengths; test performance is separate. The reported curve '
        'is aggregated, not a released modality-by-species curve for each task. '
        'This uses the native fifteen-species post-training corpus. Data availability supplies upstream '
        'track accessions and a distinct released eleven-species NTv3 Benchmark; the latter uses '
        '32-kb matched inputs and is not the native context-length experiment. The inspected releases '
        'provide native track identities and results, not a packaged input/target bundle for this experiment.',
        url=c.get('sources','ntv3-paper')['url'])
    for task in [t for t in d['tasks'] if t['id'].startswith('ntv3-tracks-')]:
        pid=task['id']+'-context-length'
        c.protocol(pid,task['id'],'Matched-region functional-track context comparison',
            'pretrained functional-track inference','Native track outputs; seven input lengths 16 kb–1 Mb; same scored bases',
            'Native validation regions select the checkpoint; test regions report accuracy. '
            'Each shorter context tiles the same scored centers; regions follow the native genome partitions.',
            'scored nucleotide / assay track',native,metrics=[('pearson','Pearson(log1p predicted, log1p observed), pooled over regions; published curve averages tracks/species')],
            fitted='A fitted functional-track prediction head is required. NTv3 uses its native post-trained head; a new base model requires functional-track adaptation before this comparison.',
            selection='Mixed-length checkpoint selected on validation accuracy averaged across six lengths below 1 Mb.',
            notes='Seven context conditions: 16384,32768,65536,131072,262144,524288,1048576 bp. '
                  'Score correlation against the same measured targets at every length. '
                  'The source reports a pooled fifteen-species curve, not a separate context curve for every assay target/species. '
                  'Native track identities and results are available, but the inspected releases do not package this experiment’s exact input/target evaluation bundle. '
                  'The released eleven-species NTv3 Benchmark uses 32-kb inputs and is a different experiment.')
        c.review('protocols',pid,'Full Methods 4.3.9 matched-base tiling, checkpoint selection and aggregation.',[native],
            'Exact sampled regions and assay-specific context curves are not released as a processed benchmark table.')
        c.use(task['id'],'ntv3','ntv3',native,protocol=pid)
        assign(pid,native,'Test whether prediction improves with more context: score the same genomic positions at seven input lengths, 16 kb–1 Mb. Requires a fitted functional-track head; this experiment’s exact input/target evaluation bundle is not packaged in the inspected releases.')
    assign(cp,attention,'Matched TAD loci under 8k/131k input and checkpoint settings; retain the checkpoint confounding qualification.')

    splice=c.evidence('context-spliceai-flanks','spliceai-paper','Fig. 1E; STAR Methods, model architecture and model training/testing, PDF p17',
        'On the same held-out coding transcripts, compare SpliceAI predictors with 80, 400, 2000 and 10000 total flanking nucleotides, half on each side of each predicted position. '
        'Score top-k splice-site accuracy and precision–recall AUC. Predictors are separately trained with different receptive-field architectures; this is a context/architecture comparison, not same-checkpoint input cropping.',
        url=c.get('sources','spliceai-paper')['url']+'#page=17')
    pid='spliceai-sites-context-comparison'
    base=c.get('protocols','spliceai-spliceai-sites-coding-protocol')
    c.protocol(pid,'spliceai-sites-coding','SpliceAI flanking-context architecture comparison',
        'separately supervised context architectures','Native dense donor/acceptor/neither probabilities; 80/400/2000/10000 total flanking nt',
        base['split_rule'],'gene / chromosome',splice,
        fitted='All predictor weights trained separately at each context/architecture setting.',
        selection='Original training-gene early-stopping partition; test genes and paralog exclusions held fixed.',
        notes='Same held-out targets; network architecture and training differ with context. This arm is distinct from the linked GenBench fine-tuning protocol.')
    for metric,aggregation in [('top-k-site-accuracy','Known true-site count fixes k; average donor/acceptor accuracy'),('auprc','Area under donor/acceptor precision–recall curves')]:
        c.put('protocol_metrics',dict(protocol_id=pid,metric_id=metric,evidence_id=splice,aggregation=aggregation,is_primary=True),('protocol_id','metric_id'))
    c.review('protocols',pid,'Full Fig. 1E and STAR Methods; actual flanking input and architecture conditions, fixed test cohort and site metrics.',[splice],
        'Context and architecture are changed together; not an isolated inference-context effect.')
    c.use('spliceai-sites-coding','spliceai','spliceai',splice,protocol=pid)
    assign(pid,splice,'Same held-out coding transcripts under 80/400/2000/10000 total flanking nt; separately trained receptive fields, not same-checkpoint cropping.')
    assign('spliceai-native-length-response-protocol','spliceai-length-response-method',
        'Native boundary-score response on unedited held-out exon/intron intervals under 80-nt and 10-kb flanking architectures. Context and architecture vary together; this is not a length-edit outcome.')

    linc=c.evidence('context-spliceai-linc-flanks','spliceai-paper','Supplementary Fig. S2A, PDF p33; STAR Methods lincRNA evaluation',
        'On the lincRNA evaluation cohort, SpliceAI-80nt/400nt/2k/10k top-k accuracies are 0.51/0.70/0.82/0.84 and PR-AUC values 0.52/0.77/0.89/0.90. '
        'These compare the separately trained coding-gene architectures on noncoding transcripts, not a lincRNA-specific training-context ablation.',
        url=c.get('sources','spliceai-paper')['url']+'#page=33')
    pid='spliceai-linc-context-comparison'
    c.protocol(pid,'spliceai-sites-linc','SpliceAI lincRNA flanking-context architecture comparison',
        'coding-gene-trained supervised predictors; no lincRNA adaptation',
        'Native dense splice-site probabilities; 80/400/2000/10000 total flanking nt',
        c.get('protocols','spliceai-spliceai-sites-linc-protocol')['split_rule'],'lincRNA gene',linc,
        metrics=[('top-k-site-accuracy','Known true-site count fixes k'),('auprc','LincRNA donor/acceptor site PR-AUC')],
        fitted='No additional lincRNA component fitted; use separately trained coding-gene architectures.',
        selection='Original lincRNA eligibility filters; no lincRNA checkpoint tuning described.',
        notes='Context and receptive-field architecture vary together; lincRNA cohort is not independently chromosome-held out.')
    c.review('protocols',pid,'Visual inspection of Supplementary Fig. S2A confirms all four context conditions and metrics; lincRNA methods define cohort.',[linc,'spliceai-linc-eval'],
        'Architecture and training differ with context; no isolated inference-context intervention.')
    c.use('spliceai-sites-linc','spliceai','spliceai',linc,protocol=pid)
    assign(pid,linc,'Same lincRNA cohort under 80/400/2000/10000 total flanking nt; coding-trained architecture comparison with no lincRNA adaptation.')

    for r in d['evidence']:
        if r['id'] in {attention,native,splice,linc}:r['inspected']='2026-11-28'
    for r in d['source_reviews']:
        if r['entity_id']=='ceno-tad-attention' or r['entity_id'] in {cp,pid,'spliceai-sites-context-comparison'} or r['entity_id'].endswith('-context-length'):
            r['reviewed']='2026-11-28'
    return d
