"""Add the two reviewed RNA structural tasks; preserve the evaluation policy.

This is a bounded source import, not an import of every task in either paper.
Builds consume the committed catalogue and never rerun this authoring helper.
"""
import copy
import json

import common
from common import Catalogue, ROOT

DATE = '2026-12-01'
AIDO = 'https://www.cs.cmu.edu/~epxing/papers/2025/AIDO.RNA.pdf'
BEACON = 'https://papers.nips.cc/paper_files/paper/2024/file/a8ea503d91320fcfe12cba61c8a6d285-Paper-Datasets_and_Benchmarks_Track.pdf'
MG_REV = 'bda6f2da297ba886e3662b49eea9928feacbfd98'
BEACON_REV = 'da7f9c7ac3f39605af27e1dfcdf879adba963d79'
AIDO_REV = '3e3433d19bed39e4f680961f3a84e7fb1e44f57c'
POLICY_TABLES = ['plan_steps', 'evaluation_policies', 'policy_selections']


def curate(d):
    before = {t: copy.deepcopy(d[t]) for t in POLICY_TABLES}
    old_date = common.DATE
    common.DATE = DATE
    try:
        _populate(d)
    finally:
        common.DATE = old_date
    assert before == {t: d[t] for t in POLICY_TABLES}
    return d


def _populate(d):
    c = Catalogue(d)
    receipt = json.loads((ROOT/'data/support/research/catalog/rna-structure-inspections.json').read_text())
    updated = next(row['value'] for row in d['metadata'] if row['key'] == 'updated')
    c.put('metadata', dict(key='updated', value=max(updated, DATE)), ('key',))

    def ev(key, source, locator, statement, basis='paper', url=None):
        return c.evidence('rna-structure-'+key, source, locator, statement, basis, url)

    def source(key, title, url, kind='paper', revision=None):
        return c.source('rna-structure-'+key, title, url, kind, revision)

    aido_source = source('aido-paper', 'A Large-Scale Foundation Model for RNA Function and Structure Prediction', AIDO,
                         revision='bioRxiv v1, 2024-11-29; author-hosted full text')
    beacon_source = source('beacon-paper', 'BEACON: Benchmark for Comprehensive RNA Tasks and Language Models', BEACON,
                           revision='NeurIPS 2024 Datasets and Benchmarks proceedings')
    for id, title, sid, date, doi, status, scope in [
        ('aido-rna', 'A Large-Scale Foundation Model for RNA Function and Structure Prediction', aido_source,
         '2024-11-29', '10.1101/2024.11.28.625345', 'bioRxiv preprint', 'primary'),
        ('beacon', 'BEACON: Benchmark for Comprehensive RNA Tasks and Language Models', beacon_source,
         None, None, 'NeurIPS 2024 Datasets and Benchmarks', 'benchmark-source'),
    ]:
        c.put('papers', dict(id=id, title=title, source_id=sid, year=2024, publication_date=date,
            doi=doi, status=status, scope=scope,
            notes='Bounded import: the structural evaluation identified in the collection is catalogued; other paper tasks are outside this import.'))

    aido_model = ev('aido-model', aido_source, 'Section 2, pp.3–4; Appendix A, Tables 12–13, p.15',
        'The 1.6B masked encoder has 32 layers/heads, width 2048, RoPE and SwiGLU. Single-base tokens map U to T, with N and special tokens (vocabulary 16). RNAcentral v24 active/inactive sequences are deduplicated: approximately 42M sequences/30B unique nucleotides, trained six epochs at maximum sequence length 1024.', url=AIDO+'#page=4')
    aido_task = ev('aido-task', aido_source, 'Section 3.4, Table 10, p.9; Appendix C.1.2, p.21',
        'Given a 3D RNA backbone, conditional diffusion refines a gRNAde sequence using both gRNAde structural embeddings and AIDO.RNA sequence representations. The adapted system is scored by average native-sequence recovery. The reported Das split has 4025/100/98 samples. Frozen sequence refinement in C.1.3 is a separate arm without the structural adapter.', url=AIDO+'#page=21')
    beacon_task = ev('beacon-task', beacon_source, 'Section 3.1, p.4; Table 1, p.5; Appendix A.1.1, p.17 and A.2.4, pp.19–20',
        'SSI uses 100-nt fragments of HEK293 icSHAPE transcript profiles, combining nucleotide representations with projected observed scores to regress missing scores. Table 1 reports 14049/1756/3095 fragments. Appendix A.2.4 describes random fragment splitting, BLAST filtering of similar test fragments and lower-depth test missingness; it does not establish transcript holdout.', url=BEACON+'#page=17')
    beacon_model = ev('beacon-model', beacon_source, 'Section 4.2; Appendix A.3.7, Table 14, p.26',
        'BEACON-B uses a 12-layer BERT-base encoder with single-nucleotide tokenization and ALiBi, pretrained on 523934 human RNAcentral ncRNA sequences. Table 14 reports 80000 steps and length 1026; BEACON-B512 is a distinct shorter-context configuration. The structural imputation experiment fine-tunes the model with additional structural-score inputs.', url=BEACON+'#page=26')

    doc_path = 'docs/docs/tutorials/rna_inverse_folding.md'
    mg = 'https://github.com/genbio-ai/ModelGenerator/blob/'+MG_REV+'/'
    doc_source = source('aido-release', 'ModelGenerator: RNA inverse-folding release instructions', mg+doc_path, 'code', MG_REV)
    aido_release = ev('aido-release', doc_source, 'RNA inverse folding: inputs, data download and inference commands, lines 2–98',
        'The release identifies the gRNAde single-state Das split, public processed RNA structure data and a GB.RNAIF checkpoint. It provides structure encoding and inference commands; the documentation does not package the full historical training experiment. Current GB.RNA naming is retained as release provenance, not silently substituted for the 2024 paper.', 'code', mg+doc_path+'#L2-L98')
    dataset_source = source('aido-dataset-code', 'ModelGenerator inverse-folding input dataset', mg+'modelgenerator/rna_inv_fold/data_inverse_folding/dataset.py', 'code', MG_REV)
    aido_filter = ev('aido-filter', dataset_source, 'InverseFoldingDataset, lines 108–145',
        'The released loader consumes gRNAde logits and structural encodings and filters training examples to at most 200 nucleotides. Validation/test retain their source partitions. This release-specific filter is distinct from the paper’s reported raw 4025 training samples.', 'code', mg+'modelgenerator/rna_inv_fold/data_inverse_folding/dataset.py#L108-L145')
    recovery_source = source('aido-scorer', 'ModelGenerator inverse-folding scoring', mg+'modelgenerator/rna_inv_fold/rif_task.py', 'code', MG_REV)
    aido_score = ev('aido-scorer', recovery_source, '_eval_step and _on_eval_epoch_end, lines 334–358 and 434–448',
        'Per-sequence recovery divides correctly recovered target nucleotides by the sequence target-mask count; the evaluator averages these per-sequence accuracies. Recovery of the native sequence is not a direct experimental folding or activity measurement.', 'code', mg+'modelgenerator/rna_inv_fold/rif_task.py#L334-L358')
    code = 'https://github.com/terry-r123/RNABenchmark/blob/'+BEACON_REV+'/'
    beacon_code_source = source('beacon-code', 'BEACON structural-score-imputation trainer', code+'downstream/train_structural_score_imputation.py', 'code', BEACON_REV)
    beacon_code = ev('beacon-code', beacon_code_source, 'SupervisedDataset, DataCollatorForSupervisedDataset, calculate_metric_with_sklearn and train',
        'The trainer reads sequence/struct/struct_true CSV columns, supplies structural scores to the model, and scores only struct == -1 positions. Its metric named r^2 is scipy.stats.pearsonr(labels, logits)[0]**2; MSE is also returned. The backbone is fine-tuned, with validation-selected checkpoints and early stopping; no offline embedding export is needed.', 'code', code+'downstream/train_structural_score_imputation.py#L153-L271')
    beacon_head_source = source('beacon-head', 'BEACON structural-input regression head', code+'model/rnalm/modeling_rnalm.py', 'code', BEACON_REV)
    beacon_head = ev('beacon-head', beacon_head_source, 'RnaLmForStructuralimputation, lines 2058–2189',
        'A learned scalar-to-hidden structural projection is concatenated with nucleotide-level sequence representations before regression. Thus observed experimental structure scores are inference inputs, not just training targets or a folding-based diagnostic.', 'code', code+'model/rnalm/modeling_rnalm.py#L2058-L2189')

    inspection_source = source('inspection', 'RNA structural release inspection receipts',
        'https://github.com/eric-czech/marin-glm/blob/cdb4bb85f9e48ec1e8c1ac4ceb587b4759bb779f/data/rna-structure-inspections.json', 'inspection', DATE)
    c.get('sources', inspection_source).update(local_path='data/support/research/catalog/rna-structure-inspections.json',
        sha256=common.hashlib.sha256((ROOT/'data/support/research/catalog/rna-structure-inspections.json').read_bytes()).hexdigest())
    aido_data = ev('aido-data', inspection_source, 'aido; files aido-processed_df.csv and aido-das_split.pt',
        'Complete pinned sequence metadata and integer split manifest inspected: 4223 rows partition into 4025/100/98, with no shared indices or exact sequences. Train/test share 12 released 80%-identity cluster IDs; the manifest therefore is not a disjoint holdout of those clusters. Of raw training rows, 2660 have length at most 200. The 2.02GB coordinate archive was not downloaded; no coordinate validity or chain-level organism audit is claimed.', 'data')
    beacon_data = ev('beacon-data', inspection_source, 'beacon; complete train/val/test CSVs, hashes and comparison examples',
        'Official files contain 14049/1756/3095 rows, all 100 nt with matching score-track lengths. Their missing-position targets total 463314/57804/123314. Test has 1780 fragments with missing positions, including 714 entirely missing; 1315 test fragments contribute no missing-position targets. Seven exact sequence strings cross train/validation; none cross either fitting partition and test. No approximate-similarity or pretraining comparison was run.', 'data')
    conflict = ev('beacon-counts', beacon_source, 'Table 1, p.5 versus Appendix A.2.4, p.19',
        'Table 1 and the released CSVs agree on 14049/1756/3095. Appendix A.2.4 instead states an initial 15085/6774 train/test split; its training count does not reconcile with the released 15805 train-plus-validation rows. Preserve the release counts and qualify the historical construction narrative.', url=BEACON+'#page=19')

    for model, name, paper, evidence, desc, summary in [
        ('aido-rna', 'AIDO.RNA', 'aido-rna', aido_model,
         'RNA masked encoder; the indexed structural task adapts its 1.6B backbone within a gRNAde-conditioned inverse-folding system.',
         dict(architecture='1.6B encoder; 32 layers / 32 heads; RoPE, SwiGLU.', tokenization='Single bases; U→T, N; vocabulary 16 including special tokens.',
              training_data='RNAcentral v24: approximately 42M deduplicated ncRNA sequences / 30B nt; six epochs.', context='Pretraining maximum 1024 nt. Inverse-folding release uses the Das split and a ≤200-nt training filter; no context-extension comparison.')),
        ('beacon-b', 'BEACON-B', 'beacon', beacon_model,
         'RNA encoder baseline introduced with BEACON; the indexed imputation task supplies experimental structural-reactivity inputs.',
         dict(architecture='12-layer BERT-base encoder; ALiBi.', tokenization='Single-nucleotide tokens.',
              training_data='523,934 human RNAcentral ncRNA sequences; 80,000 pretraining steps.', context='Pretraining length 1026; the imputation task uses 100-nt fragments. BEACON-B512 is a separate configuration.')),
    ]:
        c.put('models', dict(id=model, name=name, scope='evaluation-source', paper_id=paper,
            description=desc, evidence_id=evidence, notes='The catalogue entry covers the structural task named in the associated collection.'))
        c.put('model_summaries', dict(id=model, **summary))
        for field in summary: c.field('model_summaries', model, field, evidence)
        if model == 'aido-rna': c.field('model_summaries', model, 'context', aido_filter)
        c.review('models', model, 'Primary architecture/tokenization/training/context description and the indexed structural evaluation interface.', [evidence, aido_task if model=='aido-rna' else beacon_task])
    c.review('papers', 'aido-rna', 'Full primary text; bibliography, pretraining description and inverse-folding experiment/appendix checked. This import is limited to inverse folding.', [aido_model, aido_task])
    c.review('papers', 'beacon', 'Full proceedings text; bibliographic identity, baseline model, SSI methods, split narrative and table checked. This import is limited to SSI.', [beacon_model, beacon_task, conflict])

    # A broad RNA tag avoids asserting that every transcript fragment or PDB
    # chain is either protein-coding mRNA or noncoding RNA.
    c.put('categories', dict(id='rna', dimension='region', name='RNA sequence',
        definition='RNA sequence or transcript fragments whose coding/noncoding class is not resolved for the complete evaluation cohort.', accommodation=None))
    for setting in d['coverage_settings']:
        if setting['key']=='features':
            values=json.loads(setting['value_json'])
            if not any(v['id']=='rna' for v in values):
                values.insert(next(i for i,v in enumerate(values) if v['id']=='mrna'),
                    dict(id='rna', label='RNA sequence', group='RNA', definition=c.get('categories','rna')['definition']))
            else:
                next(v for v in values if v['id']=='rna')['label']='RNA sequence'
            setting['value_json']=json.dumps(values, ensure_ascii=False)
        if setting['key']=='featureGroups':
            values=json.loads(setting['value_json'])
            group=next(v for v in values if v['label']=='RNA')
            if 'rna' not in group['ids']:group['ids'].insert(0,'rna')
            setting['value_json']=json.dumps(values, ensure_ascii=False)
    c.put('metrics', dict(id='pearson-squared', name='Squared Pearson correlation',
        definition='Pearson correlation squared. This is not the residual-based coefficient of determination, 1 − SSE/SST.', direction='higher'))

    entries = [
        ('aido-rna-inverse-folding', 'AIDO.RNA: 3D structure-conditioned inverse folding', 'aido-rna-structure',
         'AIDO.RNA structural generation', 'aido-rna', aido_task, aido_data,
         'Das / gRNAde single-state RNA structures', 'Native RNA sequence conditioned on a target 3D backbone',
         'Generate an RNA sequence from a given 3D backbone using gRNAde initialization/structure embeddings and the adapted AIDO.RNA model. Score recovery of the native sequence.',
         'structure-conditioned sequence generation', 'Native RNA sequence associated with each structure',
         '3D RNA backbone, gRNAde initial sequence and structural embeddings; RNA sequence representations',
         'Generated RNA sequence; mean per-RNA nucleotide recovery',
         'This entry covers conditional-diffusion adaptation. Native-sequence recovery does not establish physical folding, function or design diversity. The paper’s frozen refinement is a distinct arm without the adapter. Sequence/split metadata were inspected; the coordinate archive and checkpoints were not executed.'),
        ('beacon-structural-imputation', 'BEACON: experimental structural-score imputation', 'beacon-structure',
         'BEACON structural-score imputation', 'beacon', beacon_task, beacon_data,
         'BEACON / StructureImpute HEK293 icSHAPE fragments', 'Missing nucleotide-level icSHAPE reactivity scores',
         'Predict unobserved experimental reactivity values from a 100-nt human transcript fragment plus the observed scores at other positions. Only positions with input score −1 are scored.',
         'position-level regression / structural imputation', 'Experimental icSHAPE reactivity; complete structural-score target track',
         '100-nt RNA fragment plus a 100-position observed/missing structural-score track (−1 indicates missing)',
         'Continuous reactivity predictions evaluated at missing positions; squared Pearson correlation and MSE',
         'Imputation of chemical probing signals is not 3D folding or de novo structure prediction. The released scorer uses squared Pearson correlation under the name r^2. Test has 1315 fragments without missing targets; train/validation share seven exact strings. No transcript-held-out or pretraining-clean interpretation is established.'),
    ]
    for tid, name, collection, collection_name, paper, definition, inspected, dataset, target, description, typ, labels, inputs, outputs, limits in entries:
        c.put('evaluations', dict(id=collection, name=collection_name, description=description,
            paper_id=paper, source_id=aido_source if paper=='aido-rna' else beacon_source,
            status='audited', evidence_id=definition, scope_note='Only the named structural task/protocol is indexed in this bounded collection.', notes=limits))
        c.put('tasks', dict(id=tid, name=name, dataset_name=dataset, target=target,
            description=description, task_type=typ, label_basis=labels, status='artifact-audited',
            evidence_id=definition, limitations=limits, input_description=inputs, output_description=outputs))
        c.member(tid, collection, definition)
        for field in ['target','description','input_description','output_description','task_type']:
            c.field('tasks', tid, field, definition)
        c.category(tid, 'rna', definition, 'The task uses RNA; the reviewed cohort is not exhaustively typed as coding/noncoding RNA.')
        c.category(tid, 'rna-engineering', definition, 'Structure-conditioned RNA design or reconstruction of experimental RNA structural profiles.')
        capabilities = ['generation','conditional-generation'] if paper=='aido-rna' else ['structure-prediction','functional-prediction']
        for capability in capabilities:c.category(tid, capability, definition, 'The source protocol explicitly assesses this output/interface.')
        c.review('tasks', tid, 'Primary task/methods and complete selected released sequence/split or structural-score artifacts inspected; explicit output and structural-input classification.', [definition, inspected], limits)
        c.review('evaluations', collection, 'Bounded collection of the named structural evaluation; primary methods and selected public artifacts checked.', [definition, inspected], limits)
    a = 'aido-rna-inverse-folding'; b = 'beacon-structural-imputation'
    c.unknown_origin(a, aido_data, receipt['aido']['taxonomy'])
    c.population(b, 'human', beacon_task, 'Human HEK293 transcript fragments; a cell-line assay context, not a separate species.')
    c.limit('tasks', a, 'organism_inventory', 'not-reported', receipt['aido']['taxonomy'], aido_data)
    c.limit('tasks', a, 'coordinate_archive_inspection', 'size-excluded', 'The public coordinate archive is 2,019,929,047 bytes. Only complete sequence metadata and split indices were downloaded/inspected; coordinates and checkpoint execution are outside this source inspection.', aido_data)
    c.limit('tasks', b, 'construction_counts', 'conflicting', 'Appendix A.2.4 does not reconcile with Table 1 and released files. Catalogue counts use the measured release: 14049/1756/3095.', conflict)
    c.output(a, 'sequence', aido_task, 'RNA sequence conditioned on a 3D backbone', 'One RNA; mean nucleotide identity within each RNA', axis='none',
        rationale='Inverse folding generates sequence; native-sequence recovery is not a fold-validity or activity experiment.', limitations='No experimental functional/folding validation is implied by this metric.')
    c.output(b, 'sampled-positions', beacon_code, 'Continuous values at masked positions', 'Nucleotide with observed-input score −1', axis='sampled',
        rationale='The model has a per-position regression head, but only missing positions are evaluated. This is sampled-position imputation, not dense annotation of every base.', limitations='A complete 100-position target array does not mean that all positions contribute to the score.')
    p_a = 'aido-rna-inverse-folding-conditional-diffusion'
    p_b = 'beacon-structural-imputation-finetune'
    c.protocol(p_a, a, 'AIDO.RNA + gRNAde conditional diffusion', 'full fine-tune with structural adapter',
        '3D backbone → gRNAde initial sequence/structural embedding → adapted AIDO.RNA sequence encoder and attention adapter',
        'Fixed Das/gRNAde train/validation/test index lists: 4025/100/98. Current released AIDO loader retains training sequences ≤200 nt (2660 metadata rows); this is separate from the paper’s raw split counts.',
        'RNA sequence / structural target', aido_release, metrics=[('accuracy','Mean of per-RNA nucleotide recovery fractions, not pooled nucleotide accuracy')],
        embeddings=False, fitted='AIDO.RNA backbone and structural adapter; pretrained gRNAde supplies structure features',
        selection='Use the provided validation partition; the paper does not specify a full checkpoint-selection/hyperparameter-search rule.',
        notes='Structural embeddings are generated inside the released pipeline; a generic frozen sequence embedding export is insufficient. No inference or retraining was performed during this catalogue audit.')
    c.field('protocols', p_a, 'split_rule', aido_data)
    c.field('protocols', p_a, 'split_rule', aido_filter)
    c.field('protocols', p_a, 'metrics', aido_score)
    c.limit('protocols', p_a, 'selection', 'not-reported', 'The inspected inverse-folding paper/appendix does not supply the complete checkpoint-selection search or a frozen historical training configuration.', aido_task)
    c.protocol(p_b, b, 'BEACON structural-input imputation fine-tune', 'full fine-tune',
        'RNA sequence representations concatenated with projected observed icSHAPE scores; regression evaluated only at struct == −1',
        'Use released 14049/1756/3095 fragment files. Paper describes random 100-nt fragment partitioning plus BLAST-based test filtering and lower-read-depth test missingness. It does not establish transcript/gene/chromosome holdout.',
        '100-nt transcript fragment; missing nucleotides are scored', beacon_code,
        metrics=[('pearson-squared','Global squared Pearson correlation over missing-position predictions'),('mse','MSE over missing-position predictions')],
        embeddings=False, fitted='Sequence backbone, structural-score projection and per-position regression head',
        selection='Validation metric r^2 (squared Pearson in released code), best-checkpoint loading and early stopping; preserve the source model/tokenization configuration.',
        notes='Missing score = −1. Test has 123314 scored positions across 1780 fragments; 1315 fragments have no scored positions. Do not replace this with a sequence-only structural probe or evaluate observed positions.')
    next(r for r in d['protocol_metrics'] if r['protocol_id']==p_b and r['metric_id']=='mse')['is_primary']=False
    c.field('protocols', p_b, 'model_interface', beacon_head)
    c.field('protocols', p_b, 'split_rule', beacon_task)
    c.field('protocols', p_b, 'metrics', beacon_code)
    c.field('tasks', b, 'output_description', beacon_code,
        'The released r^2 implementation is squared Pearson, rather than residual-based R².')
    for pid, tid, collection, evidence in [(p_a,a,'aido-rna-structure',aido_task),(p_b,b,'beacon-structure',beacon_head)]:
        c.put('protocol_collections', dict(protocol_id=pid, evaluation_id=collection, evidence_id=evidence), ('protocol_id','evaluation_id'))
        c.put('protocol_training_components', dict(id=pid+'--post-rna-structure--all', protocol_id=pid,
            component_id='post-rna-structure', population_id=None, evidence_id=evidence, attribution='curatorial',
            rationale='Structural information is an explicit inference input: a 3D backbone-derived representation for inverse folding, or observed experimental reactivity scores for imputation. This is additional structural conditioning, not a sequence-only probe or external folding diagnostic.'))
        c.review('protocols', pid, 'Read primary methods and released interface, scorer, selected data and split artifacts; distinguish reported original counts from release-specific filtering.', [evidence, aido_data if tid==a else beacon_data])
    c.use(a, 'aido-rna', 'aido-rna', aido_task, p_a)
    c.use(b, 'beacon-b', 'beacon', beacon_task, p_b)
    for split, n in [('train',4025),('validation',100),('test',98)]:
        c.count(a, n, 'manifest sequence rows', aido_data, split=split, protocol=p_a, method='measured',
            qualifier='Pinned integer partition manifest over processed_df.csv, before the current loader’s ≤200-nt training filter; no coordinate tensor scan.')
    c.count(a, 2660, 'sequence metadata rows ≤200 nt', aido_data, split='train-filter-eligible', protocol=p_a, method='measured',
        qualifier='Sequence-metadata eligibility for the pinned loader; not an executed training run or a correction of the paper’s historical count.')
    for split in ['train','val','test']:
        r=receipt['beacon'][split]
        for n, unit in [(r['rows'],'100-nt fragments'), (r['scored_missing_positions'],'scored missing nucleotide positions')]:
            c.count(b, n, unit, beacon_data, split='validation' if split=='val' else split, protocol=p_b, method='measured',
                qualifier='Complete official released CSV. Only positions with structural input −1 contribute to the released scorer.')
    c.count(b, 1780, 'fragments with missing positions', beacon_data, split='test', protocol=p_b, method='measured',
        qualifier='Of 3095 test rows, 1315 have no missing-position targets and contribute no scalar targets to the released metric.')

    resources=[]
    for split, file_id in dict(train='1vUaLgZifmzWzu3oshvIOOqnJGoarLvMP', validation='1wB1BHDk4No_Fr3Qaf9JToy3rYePMpULP', test='19ZENmgtgaEHIAV0UtHaClQ5YvjpS4vIx').items():
        resources.append((b,'beacon-structure','beacon-ssi-'+split,inspection_source,'BEACON SSI '+split+'.csv','dataset','other',
            'https://drive.google.com/file/d/'+file_id+'/view',beacon_data,None,'evaluation-data',
            'Official public CSV; sequence, observed structural-score track and complete target track. File hash and measured row/position counts retained in inspection receipt.'))
    hf='https://huggingface.co/datasets/genbio-ai/rna-inverse-folding/blob/'+AIDO_REV+'/'
    for id,title,path,kind,relation,note in [
        ('aido-rna-structure-data','AIDO / gRNAde processed 3D RNA structures','processed.pt.zip','dataset','evaluation-data','Public 2.02GB coordinate archive; release metadata inspected, archive not downloaded.'),
        ('aido-rna-structure-metadata','AIDO RNA sequences and PDB/Rfam metadata','processed_df.csv','manifest','identity-manifest','All 4223 sequence/metadata rows inspected; no organism-ID column.'),
        ('aido-rna-structure-split','AIDO Das train / validation / test indices','das_split.pt','manifest','split-manifest','Complete 4025/100/98 integer index lists inspected; interpreted against pinned processed_df.csv.'),
    ]:
        resources.append((a,'aido-rna-structure',id,inspection_source,title,kind,'huggingface',hf+path,aido_data,AIDO_REV,relation,note))
    resources += [
        (a,'aido-rna-structure','aido-rna-structure-code',doc_source,'AIDO RNA inverse-folding setup and evaluator','evaluation-code','github',mg+doc_path,aido_release,MG_REV,'evaluation-code','Public structure-encoding and inference commands; current GB.RNA naming and historical training limitations remain explicit.'),
        (b,'beacon-structure','beacon-ssi-code',beacon_code_source,'BEACON structural-input imputation trainer and metrics','evaluation-code','github',code+'downstream/train_structural_score_imputation.py',beacon_code,BEACON_REV,'evaluation-code','Fine-tuning, masked-position selection and metric implementation; structural-input model head is linked separately as evidence.'),
    ]
    for tid,collection,id,sid,title,kind,host,url,evidence,revision,relation,note in resources:
        c.resource(id,sid,title,kind,host,url,evidence,revision,notes=note)
        c.task_resource(tid,id,evidence,relation,note=note)
        c.collection_resource(collection,id,evidence,relation,note=note)

    for id,name,dedicated,decision,collection,paper,evidence,rationale in [
        ('aido-rna-structure-review','AIDO.RNA structural generation',False,'outside-definition','aido-rna-structure','aido-rna',aido_task,
         'Model-associated evaluation, not primarily a dedicated standardized evaluation framework.'),
        ('beacon-structure-review','BEACON',True,'adoption-not-established','beacon-structure','beacon',beacon_task,
         'A dedicated benchmark suite; this bounded import verifies SSI and its official release, but does not establish two independent adopter groups. It is retained as an evaluation collection without claiming Project qualification.'),
    ]:
        c.put('project_reviews',dict(id=id,name=name,dedicated=dedicated,decision=decision,reviewed=DATE,
            search_scope='Primary paper and official released methods/data for the two requested structural tasks; this is not a general adoption survey.',rationale=rationale,evidence_id=evidence))
        c.put('project_review_evaluations',dict(review_id=id,evaluation_id=collection,relation='associated-collection',note=rationale,evidence_id=evidence),('review_id','evaluation_id'))
        c.put('project_review_papers',dict(review_id=id,paper_id=paper,relation='introducing',evidence_id=evidence),('review_id','paper_id'))

    _split_records(c,d,receipt,a,b,p_a,p_b,aido_data,beacon_data,beacon_task,aido_release)
    for design, evidence in [('design-aido-rna-das',aido_data),('design-beacon-ssi',beacon_data)]:
        for field in ['partition_rule','interpretation']:
            c.put('split_design_evidence',dict(design_id=design,field=field,evidence_id=evidence),('design_id','field','evidence_id'))
    for design,evidence in [('design-aido-rna-das',aido_filter),('design-beacon-ssi',beacon_code)]:
        c.put('split_design_evidence',dict(design_id=design,field='partition_rule' if design=='design-aido-rna-das' else 'selection_rule',evidence_id=evidence),('design_id','field','evidence_id'))


def _split_records(c,d,receipt,a,b,p_a,p_b,aido_data,beacon_data,beacon_task,aido_release):
    for id,name,pid,collection,strategies,partition,selection,interpretation,evidence in [
        ('design-aido-rna-das','AIDO.RNA: fixed Das structural targets',p_a,'aido-rna-structure',['released'],
         'Released integer split manifest: 4025/100/98 sequences; the pinned loader additionally filters training sequences to ≤200 nt. The 80%-sequence-cluster IDs are not disjoint across partitions.',
         'Use the provided validation set; a complete historical training/checkpoint search is not specified.',
         'Sequence indices and exact strings are disjoint. This does not establish family/organism/structural-fold or pretraining independence.',aido_release),
        ('design-beacon-ssi','BEACON SSI: fragments, similarity filtering and missingness',p_b,'beacon-structure',['random','similarity'],
         'Random 100-nt transcript fragments; paper describes BLAST filtering of similar test fragments and test missingness from read downsampling. Released files: 14049/1756/3095; the appendix’s initial counts do not fully reconcile.',
         'Validation-selected checkpoint using the released r^2 metric (squared Pearson); only missing input positions are scored.',
         'Fragment splitting does not establish transcript/gene holdout. Exact-string audit finds seven train/validation duplicates, zero train/test or validation/test duplicates; approximate-similarity filtering was not rerun.',beacon_task),
    ]:
        c.put('split_designs',dict(id=id,name=name,layer='generation' if pid==p_a else 'supervised',partition_rule=partition,selection_rule=selection,interpretation=interpretation,sort_order=1200 if pid==p_a else 1201))
        c.put('split_design_evaluations',dict(design_id=id,evaluation_id=collection),('design_id','evaluation_id'))
        c.put('split_design_protocols',dict(design_id=id,protocol_id=pid),('design_id','protocol_id'))
        for strategy in strategies:
            c.put('split_design_strategies',dict(design_id=id,strategy_id='split-strategy-'+strategy),('design_id','strategy_id'))
            c.put('split_protocol_strategies',dict(protocol_id=pid,strategy_id='split-strategy-'+strategy,note=partition,evidence_id=evidence),('protocol_id','strategy_id'))
        for field in ['partition_rule','selection_rule','interpretation']:
            c.put('split_design_evidence',dict(design_id=id,field=field,evidence_id=evidence),('design_id','field','evidence_id'))
    for key,tid,pid,collection,evidence,conclusion in [
        ('aido',a,p_a,'aido-rna-structure',aido_data,'No shared exact sequence strings or manifest indices. Train/test share 12 released 80%-identity cluster IDs; this fixed split is not a disjoint holdout of those clusters.'),
        ('beacon',b,p_b,'beacon-structure',beacon_data,'Seven distinct exact sequences cross train/validation. None cross train/test or validation/test. Only 1780 of 3095 test rows contain missing-position targets; the released scorer evaluates 123314 nucleotide values.'),
    ]:
        audit='split-rna-structure-'+key
        c.put('split_audits',dict(id=audit,title='AIDO.RNA inverse folding' if key=='aido' else 'BEACON structural-score imputation',
            release_name='Pinned sequence metadata and integer split manifest' if key=='aido' else 'Official Google Drive CSV partitions',
            evaluation_id=collection,status='measured',finding='overlap',scope='Complete selected sequence/split metadata; no model inference or coordinate archive scan.' if key=='aido' else 'Complete three official 100-nt sequence / observed-score / target CSVs.',
            method='Exact case-sensitive released sequence strings; AIDO additionally compares supplied integer cluster IDs. No sequence alignments, reverse-complement test or pretraining comparison.',
            conclusion=conclusion,limitations='Shared cluster IDs are not a fresh alignment result. No new approximate similarity, homology, physical structure or model-performance audit; sequence overlap alone does not measure score inflation.',
            checked=DATE,evidence_id=evidence,sort_order=1200 if key=='aido' else 1201))
        c.put('split_audit_tasks',dict(id=audit+'-task',audit_id=audit,task_id=tid,protocol_id=pid,variant_id=None,
            note='Only the named released partitions and inspected axes, not all historical paper cohorts or pretraining data.',evidence_id=evidence))
        for name in ['train','validation','test']:
            r=receipt[key]['val' if key=='beacon' and name=='validation' else name]
            c.put('split_partitions',dict(id=audit+'-'+name,audit_id=audit,name=name,row_count=r['rows'],unique_sequences=r['unique_sequences'],
                row_unit='RNA sequences' if key=='aido' else '100-nt fragments',detail=json.dumps(r),evidence_id=evidence))
        for r in receipt[key]['comparisons']:
            left='validation' if r['left']=='val' else r['left'];right='validation' if r['right']=='val' else r['right']
            c.put('split_comparisons',dict(id=audit+'-'+left+'-'+right+'-exact',audit_id=audit,left_partition_id=audit+'-'+left,right_partition_id=audit+'-'+right,
                overlap_type='exact-sequence',shared_count=r['shared_distinct_sequences'],unit='distinct exact RNA sequence strings',
                left_affected=r.get('left_affected'),right_affected=r.get('right_affected'),note='Exact strings only; not reverse-complement or approximate similarity.',evidence_id=evidence))
            if key=='aido':
                c.put('split_comparisons',dict(id=audit+'-'+left+'-'+right+'-cluster80',audit_id=audit,left_partition_id=audit+'-'+left,right_partition_id=audit+'-'+right,
                    overlap_type='released-sequence-cluster',shared_count=r['shared_sequence_cluster_ids_80'],unit='shared supplied 80%-identity cluster IDs',left_affected=None,right_affected=None,
                    note='Equality of cluster_seqid0.8 IDs in released metadata; clustering/alignment was not rerun.',evidence_id=evidence))
        for f in receipt['files']:
            if not f['file'].startswith(key+'-'):continue
            name=f['file'].replace('beacon-','').replace('.csv','');name='validation' if name=='val' else name
            c.put('split_audit_files',dict(id=audit+'-'+f['file'],audit_id=audit,partition_id=audit+'-'+name if key=='beacon' else None,
                url=f['url'],revision=f['revision'],sha256=f['sha256'],bytes=f['bytes'],row_count=f.get('rows'),scope=f['scope'],evidence_id=evidence))


if __name__ == '__main__':
    path=ROOT/'data/support/cache/catalogue.json'
    path.write_text(json.dumps(curate(json.loads(path.read_text())),ensure_ascii=False,indent=2)+'\n')
    print('Added two structurally conditioned RNA evaluations; policy selections preserved.')
