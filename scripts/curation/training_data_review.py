"""Author the reviewed curriculum/data hierarchy and explicit CENO-P protocols.

Assignments are materialized, cited records, not browser keyword guesses. The
source model's own training-stage vocabulary is independent of our curriculum.
"""
import collections
import json
from common import Catalogue

DATE = '2026-11-29'
CENO = 'https://cladeteam.github.io/ceno.github.io/assets/paper/CENO_Technical_Report_Version.pdf'

# Stage -> data group -> leaf column. Ordering is shared by both heatmaps.
HIERARCHY = [
 ('pretraining', 'Pretraining', 'Sequence content and diversity; conventional downstream probes and fine-tunes evaluate the sequence-pretrained backbone.', [
  ('pre-gene-rna', 'Gene and RNA sequence', [
   ('pre-coding', 'Coding sequences (CDS)', 'Protein-coding nucleotide sequence, coding variation and coding-sequence generation, supplied in DNA or RNA alphabet. CDS-only tasks remain separate from mixed gene annotation.', 'Vary the share and diversity of CDS sequences; preserve complete coding regions when the target requires them and record DNA/RNA alphabet conversion.'),
   ('pre-genes', 'Gene bodies / splice boundaries', 'Genomic gene sequence retaining introns, exon and splice boundaries, and translation boundaries; includes dense annotation and complete gene-structure recovery.', 'Vary gene-body and boundary-containing sequence, rather than replacing it with extracted CDS alone.'),
   ('pre-utr', 'UTR sequences', '5′/3′ untranslated-region sequence, variants and annotations. Includes variable UTR reporter libraries with fixed backbones; a supplied reporter backbone does not establish evaluation across complete transcripts.', 'Vary natural and synthetic UTR sequence and its relevant flanks. Preserve whether a UTR is an input, a perturbed region or an annotation target.'),
   ('pre-mrna', 'Mature mRNA', 'Assembled mature transcripts and variable transcript constructs, preserving CDS–UTR relationships where supplied. Sequence-based stability, translation, localization and binding probes remain pretraining evaluations. Short isolated exons and UTR-only reporter variation are separate.', 'Vary mature-transcript content and preserved regional relationships. Record truncation, region selection and auxiliary CDS/splice input annotations; supplying a transcript does not test its reconstruction from genomic DNA.'),
   ('pre-ncrna', 'Noncoding RNA', 'Functional noncoding RNA, including rRNA, tRNA, ribozymes, aptamers, lncRNA and other ncRNA classes.', 'Vary functional RNA families and sequence diversity without equating RNA fitness labels with functional-track posttraining.'),
  ]),
  ('pre-regulatory', 'Regulatory and chromatin-associated sequence', [
   ('pre-promoters', 'Promoters / terminators', 'Transcription initiation and termination sequence, including promoter, terminator and polyadenylation-region tasks.', 'Vary natural or synthetic transcription-boundary sequence; translation start/stop belongs with gene bodies.'),
   ('pre-enhancers', 'Enhancers / silencers / TF binding', 'Enhancers, silencers and transcription-factor-binding regions evaluated through sequence scores, ordinary probes, downstream fine-tuning or sequence generation.', 'Vary enhancer, silencer and binding-site-containing sequence with source-appropriate genomic backgrounds.'),
   ('pre-chromatin', 'Chromatin-associated DNA', 'Sequence associated with accessibility, histone marks, methylation or chromatin boundaries. Conventional classification/regression probes and unfitted attention diagnostics remain here.', 'Vary sequence sampled from chromatin-associated regions; this is distinct from training a native functional-profile predictor.'),
  ]),
  ('pre-genomic', 'Genomic loci and background', [
   ('pre-loci', 'Operons / gene clusters / CRISPR loci', 'Functional multi-component loci: operons, biosynthetic gene clusters and CRISPR arrays/Cas systems.', 'Vary intact loci preserving relationships among genes, spacers, repeats and other components.'),
   ('pre-repeats', 'Repeats / mobile elements', 'Repetitive DNA, transposable elements and mobile-element systems.', 'Vary repeat and mobile-element content; controlled synthetic retrieval is a separate midtraining component.'),
   ('pre-genome', 'Genome-wide sequence', 'Broad, mixed-region or intergenic genomic sequence; includes organellar genomes, microbial/metagenomic representations and general sequence modeling. Does not imply coverage of every functional element.', 'Vary genome-wide/background sequence and taxonomic, strain or population diversity. Runtime and source diagnostics do not establish a biological training benefit.'),
  ]),
 ]),
 ('midtraining', 'Midtraining', 'Context extension: explicit comparisons of context use or controlled long-range dependencies. These evaluations remain monitored after posttraining.', [
  ('mid-natural', 'Natural sequence context', [
   ('mid-gene', 'Long genes / transcripts', 'Qualifying context comparisons on genomic gene-centered sequence or assembled transcripts, with the source target/readout and architecture/checkpoint confounds retained. Genomic and mature-transcript inputs remain distinct protocols.', 'Vary gene-centered windows or transcript context while preserving the scored target and internal relationships. Long input, continuation or infilling alone is insufficient.'),
   ('mid-genomic', 'Long contiguous genomic sequence', 'Matched-target sequence prediction/conservation or chromatin-context comparisons using increasingly wide natural genomic windows.', 'Vary longer natural genomic intervals and preserved continuity across loci; distinguish a length intervention from changing checkpoints or architectures.'),
  ]),
  ('mid-synthetic', 'Synthetic sequence context', [
   ('mid-synthetic', 'Synthetic long-range dependencies', 'Controlled repeated patterns, key/value associations, distractors and dependency distances. Decoded retrieval, masked reconstruction and perturbation influence remain distinct protocols.', 'Synthetic training examples are an optional mixture experiment; benchmark examples are evaluation inputs, not a proposed training corpus.'),
  ]),
 ]),
 ('posttraining', 'Posttraining', 'Additional aligned context, structural data, functional measurements or conditioning interfaces used to train the intended system. This does not reclassify ordinary backbone benchmarks as posttraining.', [
  ('post-evolution', 'Evolutionary context', [
   ('post-msa', 'Sequence + homologous alignments (MSAs)', 'Target sequences processed together with aligned homologous rows. Includes CENO-P adaptation and alignment-native GPN-Star reference protocols; GPN-Star is not described as a posttrained single-sequence model.', 'Vary alignment depth, evolutionary distance, genomic coverage and row/column processing. Independently sampled homologs are pretraining diversity, not this interface.'),
  ]),
  ('post-structure', 'Structural information', [
   ('post-rna-structure', 'RNA sequence + structural data', 'RNA sequence paired with secondary structure, reactivity measurements or 3D coordinates for dedicated structural adaptation or conditioning, including inverse folding and imputation with observed structural inputs. Ordinary sequence-only structure probes or benchmark fine-tunes remain with their sequence component.', 'Vary paired RNA–structure data and structural input coverage. Record measured versus predicted annotations, 2D versus 3D targets, and which structural information is supplied at inference. An external folding score alone does not establish this interface.'),
  ]),
  ('post-measurements', 'Functional measurements', [
   ('post-expression', 'DNA + expression profiles', 'Native prediction of quantitative transcription/expression profiles and effects derived from those functional predictors.', 'Pair DNA with measured RNA-seq, CAGE, PRO-cap, GRO-seq or related expression targets and their assay/context metadata.'),
   ('post-chromatin', 'DNA + chromatin / binding measurements', 'Native functional prediction from DNA paired with accessibility, binding, histone, methylation or chromatin-conformation measurements.', 'Vary paired assay modalities and conditions. An ordinary benchmark probe on a sequence-pretrained backbone remains pretraining.'),
   ('post-splicing', 'DNA + splice / transcript usage', 'Joint splice/junction/transcript reconstruction and quantitative usage prediction, including corresponding native functional variant scores.', 'Pair genomic DNA with measured splice-junction connections and transcript usage, including long-read support where available.'),
  ]),
  ('post-conditions', 'Conditions and instructions', [
   ('post-cell', 'Sequence + cell-state information', 'Additional cellular-state information conditions functional predictions, such as single-cell or RBP-expression signatures. Auxiliary cell-encoder-only diagnostics do not use DNA.', 'Vary matched cellular conditions and expression/signature inputs; fixed cell labels used only for an ordinary probe do not qualify.'),
   ('post-activity', 'Sequence + design conditions', 'Generation trained with requested activity, selectivity, RNA-class or taxonomic conditions. Record whether controls are functional measurements or biological identity labels; a label-prediction probe is not conditional design.', 'Vary sequence paired with learned design conditions and record the actual condition type. Requested activity requires functional evidence. External-oracle ranking or inference-only optimization alone does not qualify; structural, cell-state and text interfaces retain separate columns.'),
   ('post-text', 'Sequence + text instructions', 'DNA-containing instructions/questions and trained textual or sequence responses, including Carbon-X task protocols.', 'Vary sequence/text instruction examples and response objectives rather than treating chat-form answers as ordinary likelihood scores.'),
  ]),
 ]),
]


def add_ceno_p(c, d):
    c.evidence('ceno-p-architecture', 'ceno-paper', 'Methods 4.9–4.11, pp.27–28; Table S4',
        'CENO-P modifies the single-stream backbone with row identities, row-local layers and causal cross-row fusion. Weighted next-token prediction on real packed MSAs excludes padding and row-boundary transitions; no supervised variant classifier is introduced. Ref/alt target rows are scored with fixed homologous context.', url=CENO+'#page=27')
    c.evidence('ceno-p-evaluations', 'ceno-paper', 'Results 2.5, Fig.5, pp.15–16; Methods 4.12, p.28',
        'CENO-P evaluates BRCA1/2, COSMIC, OMIM/TraitGym Mendelian and coding/noncoding GWAS panels, plus five nonhuman rare-variant enrichment panels: Arabidopsis 1001GP, CaeNDR, fly, chicken and wild mouse. Human metrics are AUPRC. Cross-species odds ratios use a cutoff at the 1st percentile of negative/common scores; exact CENO-P retained row manifests and alignment tensors are not supplied by the report.', url=CENO+'#page=15')
    c.put('models', dict(id='ceno-p', name='CENO-P', scope='primary', paper_id='ceno',
        description='CENO backbones adapted to target-plus-homologous MSA contexts with row-local and cross-row fusion layers.', evidence_id='ceno-p-architecture',
        notes='This is a distinct checkpoint/input interface. It is not the sequence-only CENO likelihood protocol, and its zero-shot VEP does not fit phenotype labels.'))
    summary=dict(id='ceno-p',architecture='0.3/0.6/1B CENO hybrid backbones; row-local / cross-row fusion',
        tokenization='Nucleotide vocabulary retained; explicit MSA row identities',
        training_data='Posttraining: target and homologous rows from real multispecies alignments; weighted causal next-token loss.',
        context='Packed target + homologous rows; architecture schedules differ by scale. Exact evaluation alignment tensors are not released.')
    c.put('model_summaries',summary)
    for field in ('architecture','tokenization','training_data','context'):
        c.field('model_summaries','ceno-p',field,'ceno-p-architecture')
    c.review('models','ceno-p','Checked MSA architecture, objective, zero-shot scoring and source-specific panels in report Methods 4.9–4.12 and Fig.5.',
        ['ceno-p-architecture','ceno-p-evaluations'],'Exact score/cohort/alignment manifests are not established by the paper; do not inherit another model’s scored subset.')
    c.put('model_properties',dict(id='ceno-p-interface',model_id='ceno-p',category='training',name='MSA adaptation and scoring',variant='CENO-P 300M/600M/1B',
        value='Real MSA target/homolog rows; row-local and fusion schedules; causal loss excluding row-boundary transitions. Mean ref/alt target-row likelihoods share fixed homologous rows.',
        status='reported',evidence_id='ceno-p-architecture',notes='Architecture and inference conditioning change together with posttraining; gains do not isolate corpus reweighting alone.'))
    # These dataset × target identities already exist. Their CENO-P cohorts and
    # scoring arms are new variants, never inferred copies of GPN score tables.
    tids=['evo-brca1','evo-brca2','gpn-cosmic','traitgym-mendelian','gpn-gwas-coding','traitgym-complex',
          'gpn-rare-arabidopsis','gpn-rare-worm','gpn-rare-fly','gpn-rare-chicken','gpn-rare-mouse']
    for tid in tids:
        vid='ceno-p-'+tid+'-cohort';pid='ceno-p-'+tid
        c.put('variants',dict(id=vid,task_id=tid,name='CENO-P Fig.5 source-specific cohort',
            context='CENO-P target row with real homologous MSA rows; ref/alt contexts keep homologs fixed.',
            input_length=None,target_count=None,target_unit=None,dataset_revision=None,
            evidence_id='ceno-p-evaluations',notes='Source-specific score eligibility and alignment packaging are not given; upstream benchmark counts are not asserted to be the CENO-P scored count.'))
        c.protocol(pid,tid,'CENO-P: MSA-conditioned variant likelihood',
            'MSA posttraining; zero-shot phenotype scoring','Mean causal target-row log likelihood delta: mutant minus reference, with identical homologous rows.',
            'External source benchmark labels; no fitted phenotype classifier. Report does not provide a separate CENO-P row-ID/split manifest. Rare/common enrichment is not a train/test split.',
            'supplied variant', 'ceno-p-architecture',
            metrics=[('enrichment','One-sided Fisher odds ratio in the bottom score tier at 1% negative/common cutoff')]
                if tid.startswith('gpn-rare-') else [('auprc','Source-specific CENO-P Fig.5 cohort')],
            fitted='CENO backbone and row-local/fusion implementation adapted on real MSAs; no benchmark-label head.',
            selection='Paper-selected checkpoints; matched pre/post backbone comparisons for BRCA1/2.',
            notes='Distinct from sequence-only CENO. CENO-P data/score manifests and exact homologous row tensors are not established as released. GPN-Star’s released score cohort is not substituted.',variant=vid)
        c.review('protocols',pid,'Reviewed Fig.5 and Methods 4.9–4.12; separated alignment-conditioned inference from single-sequence scoring.',
            ['ceno-p-architecture','ceno-p-evaluations'],'Exact CENO-P retained cohort/alignment manifests are not released by the inspected report.')
        c.member(tid,'ceno-evals','ceno-p-evaluations',variant=vid,note='CENO-P MSA-conditioned arm; source cohort and checkpoint/interface differ from single-sequence CENO and GPN-Star.')
        c.use(tid,'ceno-p','ceno','ceno-p-evaluations',pid)
        c.limit('protocols',pid,'evaluation_inputs','not-released','The inspected report does not supply the exact scored target/homolog row tensors or a CENO-P retained row-ID manifest.','ceno-p-evaluations')
    for q in d['protocols']:
        if q['id'].startswith('ceno-') and not q['id'].startswith('ceno-p-') and 'CENO-P adds MSA' in (q['notes'] or ''):
            q['notes']='Single-sequence CENO likelihood arm. CENO-P uses separate explicitly recorded MSA-conditioned protocols; Fig.5 membership is not inferred for other tasks.'
    c.get('model_summaries','ceno')['training_data']='OpenGenome2 sequence pretraining; CENO-P separately adapts target/homolog MSA contexts.'
    c.field('model_summaries','ceno','training_data','ceno-p-architecture')
    c.get('evaluations','ceno-evals')['description']='CENO sequence likelihood, representation, context and design evaluations, with distinct CENO-P MSA-conditioned variants and scoring protocols.'
    c.review('evaluations','ceno-evals','Completed task decomposition including CENO-P Fig.5 MSA-conditioned BRCA, disease/GWAS and five-species enrichment panels.',
        ['ceno-eval-methods','ceno-p-evaluations','ceno-p-architecture'],'MSA score/alignment manifests and other source-specific cohorts remain explicitly unreleased; a shared task does not establish a shared scored subset.')


def populate_hierarchy(d):
    """Update shared definitions independently of protocol and policy authoring."""
    c=Catalogue(d)
    d['training_stages']=[];d['training_groups']=[];d['training_components']=[]
    for si,(sid,name,description,groups) in enumerate(HIERARCHY):
        c.put('training_stages',dict(id=sid,name=name,sort_order=si,description=description))
        for gi,(gid,label,components) in enumerate(groups):
            c.put('training_groups',dict(id=gid,stage_id=sid,label=label,sort_order=gi))
            for fi,(fid,flabel,definition,sampling) in enumerate(components):
                c.put('training_components',dict(id=fid,group_id=gid,label=flabel,definition=definition,sampling_note=sampling,sort_order=fi))
    return d


def populate(d):
    c=Catalogue(d)
    add_ceno_p(c,d)
    populate_hierarchy(d)
    tasks={t['id']:t for t in d['tasks']};cats=collections.defaultdict(set)
    for r in d['task_categories']:cats[r['task_id']].add(r['category_id'])
    cds={r['task_id']:r['scope'] for r in d['task_feature_scopes'] if r['feature_id']=='cds'}
    outputs={r['task_id']:r for r in d['task_outputs']}
    context=collections.defaultdict(list)
    for r in d['protocol_categories']:
        if r['category_id']=='context-retrieval':context[r['protocol_id']].append(r)
    uses=collections.defaultdict(set)
    for r in d['model_evaluations']:
        if r['protocol_id']:uses[r['protocol_id']].add(r['paper_id'])
    evidence={r['id']:r for r in d['evidence']}
    source_papers=collections.defaultdict(set)
    for r in d['papers']:source_papers[r['source_id']].add(r['id'])
    memberships=collections.defaultdict(set)
    for r in d['evaluation_tasks']:memberships[r['task_id']].add(r['evaluation_id'])
    evaluations={r['id']:r for r in d['evaluations']}
    variants={r['id']:r for r in d['variants']}
    populations={r['id']:r for r in d['populations']}
    mapped_populations=collections.defaultdict(set)
    for r in d['coverage_mappings']:
        if r['population_id']:mapped_populations[r['task_id']].add(r['population_id'])
    native_adaptations={'functional post-training; all backbone/head weights updated','pretrained functional-track inference',
        'native functional predictor; no benchmark fitting','zero-shot existing functional head','zero-shot native RNA attribution',
        'zero-shot native prediction and attribution','native attribution; unsupervised motif aggregation'}
    def base(t):
        cs=cats[t['id']];out=[]
        if outputs[t['id']]['category_id']=='output-linked-structure':out.append('pre-genes')
        elif cds.get(t['id']) in ('restricted-target','protein-reference'):out.append('pre-coding')
        elif cs&{'gene','cds','exon','intron','splice','transcript','splice-junction','translation-start','translation-stop'}:out.append('pre-genes')
        if cs&{'utr','utr5','utr3'}:out.append('pre-utr')
        if 'mrna' in cs:out.append('pre-mrna')
        if cs&{'ncrna','lncrna','rrna','trna','snrna','snorna','ribozyme','aptamer'}:out.append('pre-ncrna')
        if cs&{'promoter','terminator','polya'}:out.append('pre-promoters')
        if cs&{'enhancer','silencer','tfbs'}:out.append('pre-enhancers')
        if cs&{'bgc','operon','crispr-array'}:out.append('pre-loci')
        if cs&{'repeat'} or t['id'].startswith(('evo1-transposon-',)):out.append('pre-repeats')
        # These source targets concern chromatin-associated sequence, not a
        # guessed enhancer/promoter subset of a broad histone/methylation panel.
        text=(t['name']+' '+t['target']).lower()
        if cs&{'regulatory','chromatin-boundary'} and not cs&{'promoter','enhancer','tfbs'} or any(x in text for x in ['histone','methyl','h3k','h4k','h2afz','h3 annotation','h4 annotation','atac','dnase','chromatin contact','accessibility']):out.append('pre-chromatin')
        if cs&{'genome','intergenic','prophage'} and not any(x in text for x in ['histone','methyl','h3k','h4k','h2afz','h3 annotation','h4 annotation']):out.append('pre-genome')
        if t['id'].startswith('genosm-lowdepth-'):out=['pre-genome']
        return list(dict.fromkeys(out)) or ['pre-genome']
    def functional(t):
        tid=t['id'];text=(t['name']+' '+t['target']).lower()
        if cats[tid]&{'splice','splice-junction'}:return 'post-splicing'
        if any(s in text for s in ['rna','expression','cage','pro-cap','procap','gro-seq','eqtl','polyadenyl','paqtl','enhancer–gene','enhancer-to-gene']):return 'post-expression'
        return 'post-chromatin'
    d['protocol_training_components']=[];d['protocol_collections']=[]
    for q in d['protocols']:
        t=tasks[q['task_id']];tid=t['id'];pid=q['id'];adapt=q['adaptation'].lower();paper_ids=uses[pid]|source_papers[evidence[q['source_evidence_id']]['source_id']]
        eids={eid for eid in memberships[tid] if evaluations[eid]['paper_id'] in paper_ids}
        if pid.startswith('ceno-p-'):eids={'ceno-evals'}
        elif pid.startswith('gpn-') or 'GPN-Star' in q['name']:eids={'gpn-evals'}
        # Source-defined dataset-interface protocols are reusable by all named
        # collections. Native/MSA interfaces always retain their source below.
        if not eids:eids=set(memberships[tid])
        for eid in sorted(eids):c.put('protocol_collections',dict(protocol_id=pid,evaluation_id=eid,evidence_id=q['source_evidence_id']),('protocol_id','evaluation_id'))
        note='Conventional sequence-pretrained-backbone evaluation; labels/probes, dense outputs or downstream fine-tuning alone do not imply posttraining.'
        components=base(t);scopes=[None];eid=q['source_evidence_id']
        variant=variants.get(q['variant_id'])
        if variant:
            named=[pop for pop in mapped_populations[tid] if variant['name'].startswith(populations[pop]['name']+':')]
            if named:scopes=named
        if pid.startswith('ceno-p-') or pid.startswith('gpn-') or 'GPN-Star' in q['name']:
            components=['post-msa'];note='Explicit homologous alignment context is part of the model input/objective. GPN-Star is alignment-native; posttraining names this project’s intended curriculum, not its original training history.'
        elif tid.startswith('carbonx-'):
            components=['post-text'];note='The source evaluates a posttrained DNA/text question-answering interface, not an ordinary sequence likelihood or embedding probe.'
        elif tid.startswith('ntv3-design-') or tid=='deepd-maize-promoter' or tid=='ceno-enhancer-design':
            components=['post-activity'];note='The generator is trained/adapted with functional activity or selectivity conditions. This is distinct from inference-only external-oracle ranking.'
        elif tid.startswith('spliceai2-') or ('spliceai2' in paper_ids and 'native' in adapt):
            components=['post-splicing']
            if tid in {'spliceai2-tissue-junction','spliceai2-tissue-variant','spliceai2-sf3b1','spliceai2-dm1','spliceai2-rbp-ism'}:components.append('post-cell')
            note='Native joint splicing/transcript-usage predictor; associated variant, population and validation readouts inherit that functional predictor. Tissue-conditioned arms additionally use a biological signature.'
        elif paper_ids&{'alphagenome','alphagenome2','cerberus'} or q['adaptation'] in native_adaptations or (tid.startswith('ntv3-') and tid in {'ntv3-hbe1-restoration','ntv3-checkpoint-agreement-tracks','ntv3-checkpoint-agreement-attributions','ntv3-checkpoint-agreement-attention'}):
            components=[functional(t)]
            if tid.startswith('ag2-cell-encoder-'):components=['post-cell']
            elif 'alphagenome2' in paper_ids or 'expression-conditioned' in pid or tid.startswith(('ag2-gtex-lfc','ag2-encode-rna','ag2-scrna','ag2-scatac','ag2-cellxgene','ag2-vaccine','ag2-impute-','ag2-pbmc')):components.append('post-cell')
            note='Native functional/conditioned predictor or its derived readout; an ordinary task-specific adaptation of a sequence-only backbone remains a separate pretraining protocol.'
        elif pid in context and tid!='evo-genetic-code-preferences':
            if tid in {'carbon-niah','botanic1-niah','evo-needle-haystack','ceno-niah'}:components=['mid-synthetic']
            elif tid in {'evo-deg','evo-phage-essential'} or any(s in tid for s in ['-expression','-translation','specific_acr','species_acr']) or tid.startswith('spliceai-'):components=['mid-gene']
            else:components=['mid-genomic']
            note='Explicit context-use/length arm only; this assignment does not propagate to fixed-length protocols or descendant species. '+context[pid][0]['rationale']
            scopes=list(dict.fromkeys(r['population_id'] for r in context[pid]));eid=context[pid][0]['evidence_id']
        for comp in dict.fromkeys(components):
            for pop in scopes:
                c.put('protocol_training_components',dict(id=pid+'--'+comp+'--'+(pop or 'all'),protocol_id=pid,component_id=comp,
                    population_id=pop,rationale=note,evidence_id=eid,attribution='curatorial'))
    # Preserve the exact approved release selection; translate its two old
    # feature-scoped decisions rather than broadening them to every new column.
    for r in d['policy_task_decisions']:
        if r['features_json']:
            old=json.loads(r['features_json'])
            if old==['gene-elements']:r['features_json']=json.dumps(['pre-genes'])
            elif old==['regulatory-elements']:r['features_json']=json.dumps(['pre-chromatin'])
    for r in d['policy_constructions']:
        if r['id']=='chromatin-boundary-context':r['feature_id']='mid-genomic'
    d['policy_protocols']=[]
    for q in d['protocols']:
        if q['id'].startswith('ntv3-borzoi-') and q['id'].endswith('-matched-32bp'):
            c.put('policy_protocols',dict(policy_id='initial-evaluation-policy',evaluation_id='ntv3-evals',task_id=q['task_id'],protocol_id=q['id'],
                note='Only the released human Borzoi 32-bp target/fold protocol is selected. Native NTv3 1-bp targets are a different, unselected protocol.',
                evidence_id=q['source_evidence_id']),('policy_id','evaluation_id','protocol_id'))
    for row in d['metadata']:
        if row['key']=='updated':row['value']=DATE
    for table in ('evidence','source_reviews'):
        for r in d[table]:
            if r.get('id','').startswith(('ceno-p','models-ceno-p','protocols-ceno-p')):
                r['inspected' if table=='evidence' else 'reviewed']=DATE
    return d
