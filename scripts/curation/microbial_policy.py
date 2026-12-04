"""Select released microbial tasks without selecting unreleased Genos-m panels."""
import copy
import hashlib
import json

from common import Catalogue, ROOT
from organism_views import curate as organism_views

DATE='2026-11-29'
POLICY='initial-evaluation-policy'
IPRO='4266b521bc6617db939c5871cb1b6850dff63fdb'
GENER='6c682a709c8bc801e942a8c410dca165d8f4c199'
GENER_CODE='29a93db37ec8b9a44e41502de5dbb4e5cf630830'
BAC_CODE='64b7d45823b2ff2ef88458e3aa235caa461a12aa'
LABELS='84c24cb24c19fb795fa0be96fa68cbaf4a19e3f0'
INSPECTION='data/support/research/catalog/microbial-public-eval-inspections.json'
PROMOTER='genosm-promoter'
TRAITS=['genosm-phenotype-'+x for x in ['gram','anaerobe','motile','spores','hemolysis']]


def curate(d):
    c=Catalogue(d);inspection=json.loads((ROOT/INSPECTION).read_text())
    taxonomy=json.loads((ROOT/'data/support/research/catalog/taxonomy-inspections.json').read_text())

    def evidence(id,title,url,locator,statement,basis='data',version=None):
        sid=id+'-source';c.source(sid,title,url,'inspection' if basis=='data' else 'code' if basis=='code' else 'documentation',version,INSPECTION if basis=='data' else None)
        return c.evidence(id,sid,locator,statement,basis)

    def review(table,id,scope,evs,limits=''):
        c.review(table,id,scope,evs,limits)
        next(r for r in d['source_reviews'] if r['entity_table']==table and r['entity_id']==id)['reviewed']=DATE

    def variant(id,task,name,ev,context=None,length=None,notes=None,revision=None):
        c.put('variants',dict(id=id,task_id=task,name=name,evidence_id=ev,context=context,input_length=length,
            notes=notes,dataset_revision=revision,target_count=None,target_unit=None))

    def collection(id,name,description,ev,paper=None):
        c.put('evaluations',dict(id=id,name=name,description=description,paper_id=paper,
            source_id=c.get('evidence',ev)['source_id'],status='audited',scope_note='Selection uses the pinned released inputs and targets; Genos-m-specific variants remain separate.',evidence_id=ev,notes=None))
        review('evaluations',id,'Public input/target files and native evaluator checked; independent benchmark-project status is not asserted.',[ev])
        c.put('policy_collections',dict(policy_id=POLICY,evaluation_id=id,selected=True,
            note='User-selected public microbial tasks; only the explicitly listed target/protocol variants qualify.'),('policy_id','evaluation_id'))
        rid='microbial-policy-project-review-'+id
        c.put('project_reviews',dict(id=rid,name=name,decision='outside-definition',dedicated=False,reviewed=DATE,
            search_scope='Source model paper/repository, released dataset and Genos-m reuse inspected.',
            rationale='A released evaluation associated with a model-development paper; not a primarily dedicated standardized benchmarking project. Public usability and independent reuse do not alone satisfy the Project definition.',evidence_id=ev))
        c.put('project_review_evaluations',dict(review_id=rid,evaluation_id=id,relation='associated-collection',
            note='Model-associated public evaluation source; not promoted to a dedicated Project.',evidence_id=ev),('review_id','evaluation_id'))

    def membership(task,eid,ev,vid=None):
        c.member(task,eid,ev,variant=vid,note='Same dataset–target identity; native released protocol is separate from Genos-m reporting.')

    def assignment(pid,task,eid,ev):
        c.put('protocol_collections',dict(protocol_id=pid,evaluation_id=eid,evidence_id=ev),('protocol_id','evaluation_id'))
        templates=[a for a in d['protocol_training_components'] if a['protocol_id'].startswith(task+'-') and a['protocol_id']!=pid]
        components={a['component_id'] for a in templates}
        for comp in components:
            c.put('protocol_training_components',dict(id=pid+'--'+comp+'--all',protocol_id=pid,component_id=comp,population_id=None,
                rationale='Released native dataset and target; downstream readout fitting does not change the sequence-pretraining evaluation category.',evidence_id=ev,attribution='curatorial'))

    def decision(eid,task,ev,pid=None,yes=True,note='Released native inputs, targets and protocol selected.'):
        c.put('policy_task_decisions',dict(policy_id=POLICY,evaluation_id=eid,task_id=task,eligible=yes,note=note,
            rows_json=None,features_json=None,evidence_urls_json=json.dumps([c.get('evidence',ev)['url']])),('policy_id','evaluation_id','task_id'))
        if pid:
            c.put('policy_protocols',dict(policy_id=POLICY,evaluation_id=eid,task_id=task,protocol_id=pid,note=note,evidence_id=ev),
                ('policy_id','evaluation_id','protocol_id'))

    def resource(task,rid,sid,title,url,ev,host,revision,kind='dataset',relation='evaluation-data',vid=None,note=''):
        c.resource(rid,sid,title,kind,host,url,ev,revision=revision,notes=note)
        c.task_resource(task,rid,ev,relation=relation,variant=vid,note=note)

    # iPro-MP supplies FASTA records; labels are encoded in the header prefix.
    # The checked-in trainer expects CSV, so deterministic parsing is input
    # loading, not reconstruction of an unreleased assay or sampled cohort.
    ipro_url=f'https://github.com/Jackie-Suv/iPro-MP/tree/{IPRO}/Benchmark%20Dataset'
    ipro_ev=evidence('microbial-policy-ipro-release','iPro-MP released promoter train/test files',ipro_url,
        'All 46 FASTA files; Train/Test × organism IDs 1–23; full row/header/length counts',
        'The release contains 321,858 labeled 81-bp sequences in 23 strain datasets. Header prefixes without a CDS/Convergent suffix are promoters; CDS and Convergent prefixes are two negative sources. Four Campylobacter jejuni strains share a species, so 23 datasets are not 23 distinct species.',version=IPRO)
    ipro_code=evidence('microbial-policy-ipro-scorer','iPro-MP training and metrics',
        f'https://github.com/Jackie-Suv/iPro-MP/blob/{IPRO}/iPro-MP_train.py',
        'cross_validate: shuffled 5-fold KFold(seed=42) within Train; train_model: validation AUC selection; validate_model: metrics',
        'The released trainer fine-tunes DNABERT and selects the epoch by validation AUROC within each training fold. It expects CSV text/label columns, while released data are FASTA; the existing headers supply labels directly. Independent Test files are separate from the training CV.',basis='code',version=IPRO)
    c.source('microbial-policy-ipro-paper','iPro-MP: a BERT-based model to predict multiple prokaryotic promoters',
        'https://pmc.ncbi.nlm.nih.gov/articles/PMC12516880/','paper', 'Genome Biology 26,353 (2025)')
    c.put('papers',dict(id='ipro-mp',title='iPro-MP: a BERT-based model to predict multiple prokaryotic promoters',
        source_id='microbial-policy-ipro-paper',year=2025,publication_date='2025-10-13',doi='10.1186/s13059-025-03819-9',
        status='published',scope='benchmark-source',notes='Promoter dataset source; no dedicated benchmark-project status is asserted.'))
    review('papers','ipro-mp','Full article methods, public strain inventory, negative construction and independent test release checked.',[ipro_ev,ipro_code])
    collection('ipro-mp-evals','iPro-MP promoter benchmark','Binary promoter recognition across 23 bacterial/archaeal strain datasets; source species and strains are linked variants.',ipro_ev,'ipro-mp')
    membership(PROMOTER,'ipro-mp-evals',ipro_ev)
    pid='ipro-mp-native';c.protocol(pid,PROMOTER,'iPro-MP released train/test and training CV','fine-tune',
        'Native DNABERT sequence classifier; another backbone must supply its own sequence classification interface',
        'Released organism-specific 80/20 Train/Test files. Five shuffled training folds (seed 42) select epochs by validation AUROC; keep the independent Test files untouched.',
        'sequence within strain dataset',ipro_code,embeddings=False,fitted='Backbone and classification head',
        selection='Highest validation AUROC epoch within each training CV fold.',
        metrics=[('auroc','Independent test; report each strain dataset separately'),('accuracy','Per strain dataset'),('f1','Per strain dataset'),('mcc','Per strain dataset')],
        notes='FASTA→text/label CSV conversion is required by the released trainer. Positive header has organism name; negative headers add CDS or Convergent. No species, chromosome or homology holdout is established.')
    assignment(pid,PROMOTER,'ipro-mp-evals',ipro_ev)
    decision('ipro-mp-evals',PROMOTER,ipro_ev,pid,note='Select released promoter sequences and labels; preserve independent test and per-strain reporting. Genos-m classifier scores are a different protocol.')
    review('protocols',pid,'Public files, label decoding, native training CV and independent test separation checked.',[ipro_ev,ipro_code],
        'The repository trainer expects CSV input; supplied FASTA has sufficient sequence and header-label information. Model integration is required for a new backbone.')
    for r in inspection['ipro_files']:
        vid=f'ipro-mp-{r["index"]}-{r["split"]}'
        variant(vid,PROMOTER,f'{r["index"]}: {r["organism"]} / {r["split"]}',ipro_ev,r['organism'],'81 bp',
            'Promoter=1; CDS-negative and convergent-negative=0. Source strain name is retained.',IPRO)
        c.count(PROMOTER,r['rows'],'sequences',ipro_ev,r['split'],pid,vid,method='measured')
        for label,n in r['class_counts'].items():
            c.count(PROMOTER,n,'sequences',ipro_ev,r['split']+'/'+label,pid,vid,method='measured')
        url=f'https://github.com/Jackie-Suv/iPro-MP/blob/{IPRO}/'+r['path'].replace(' ','%20')
        resource(PROMOTER,'microbial-policy-ipro-'+str(r['index'])+'-'+r['split'],c.get('evidence',ipro_ev)['source_id'],
            r['organism']+' / '+r['split']+' FASTA',url,ipro_ev,'github',IPRO,vid=vid,
            note='Released labeled 81-bp sequences; negative source is encoded in the FASTA header.')
    task=c.get('tasks',PROMOTER);task.update(name='Prokaryotic promoter recognition',status='artifact-audited',evidence_id=ipro_ev,
        description='Classify supplied 81-bp promoter versus CDS/convergent-intergenic negative sequences. Released Train/Test partitions cover 23 strain datasets, including four C. jejuni strains; native iPro-MP and Genos-m readouts are separate protocols.',
        limitations='Random partition within each strain dataset; no species holdout. Native trainer expects CSV, while released FASTA headers supply binary labels. Taxonomic coverage follows the released organism inventory.')
    review('tasks',PROMOTER,'All 46 files, encoded labels, strain inventory and primary methods/code audited.',[ipro_ev,ipro_code],task['limitations'])

    # Resolve the promoter inventory; taxonomy is not used to infer a cohort.
    nodes={n['id']:n for n in d['coverage_nodes']};rec=taxonomy['Campylobacterota']
    c.put('populations',dict(id='campylobacterota',name='Campylobacterota',rank='phylum',parent_id='bacteria',ncbi_taxid=rec['tax_id'],notes='Named iPro-MP sequence lineage.'))
    n=dict(id='campylobacterota',parent_id='bacteria',population_id='campylobacterota',label='Campylobacterota',scientific='Campylobacterota',rank='Phylum',note='',section='cellular',jump=None,
        sources_json=json.dumps(['https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(rec['tax_id'])]))
    c.put('coverage_nodes',n);nodes[n['id']]=n
    d['coverage_mappings']=[m for m in d['coverage_mappings'] if not (m['task_id']==PROMOTER and not json.loads(m['metadata_json']).get('speciesId'))]
    d['task_populations']=[m for m in d['task_populations'] if not (m['task_id']==PROMOTER and m['relation']=='sequence-origin' and m['population_id']=='bacteria')]
    popmap={p['id']:p for p in d['populations']}
    for r in inspection['ipro_taxonomy']:
        if r['source_query']=='Campylobacterota':continue
        name=r['name'];tid=r['tax_id'];rec=taxonomy[name];lineage=set(rec['parents'])|{tid}
        choices=[n for n in nodes.values() if n['population_id'] in popmap and popmap[n['population_id']]['ncbi_taxid'] in lineage and n['id'] not in {'humans','monocots-other','other-euk'}]
        def depth(n):
            v=0
            while n['parent_id']:v+=1;n=nodes[n['parent_id']]
            return v
        node=max(choices,key=depth);gid=node['id']
        previous=next((m for m in d['coverage_mappings'] if json.loads(m['metadata_json']).get('speciesId')==tid),None)
        pop=next((p for p in d['populations'] if p['ncbi_taxid']==tid and p['rank'].lower()=='species'),None)
        popid=pop['id'] if pop else 'taxon-'+str(tid)
        if not pop:c.put('populations',dict(id=popid,name=name,rank='species',parent_id=node['population_id'],ncbi_taxid=tid,notes='iPro-MP released organism; source strain names remain linked variants.'))
        popmap={p['id']:p for p in d['populations']}
        key=previous['all_species_row'].split(':',1)[1] if previous else gid+'-sp-'+str(tid)
        if not any(x['id']=='allSpecies:'+key for x in d['coverage_rows']):
            c.put('coverage_rows',dict(id='allSpecies:'+key,view='allSpecies',row_key=key,node_id=gid,population_ids_json=json.dumps([popid]),
                metadata_json=json.dumps(dict(id=key,label=name,displayLabel=name,displayParent=gid,common=''))))
        taxurl='https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id='+str(tid)
        tev=evidence('microbial-policy-taxonomy-'+str(tid),'NCBI taxonomy: '+name,taxurl,
            'Taxon identity, species classification and parent IDs',f'{r["source_query"]} maps to species-level taxon {tid}: {name}. Source strain names are retained; taxonomy does not establish evaluation membership.',basis='documentation')
        c.put('task_populations',dict(task_id=PROMOTER,population_id=popid,variant_id=None,relation='sequence-origin',coverage='Organism identified in the released promoter inventory; source strain datasets remain distinct.',evidence_id=ipro_ev),('task_id','population_id','relation'))
        c.put('coverage_mappings',dict(id=PROMOTER+'-mapping-'+popid,task_id=PROMOTER,population_id=popid,basis='Released organism inventory and reviewed taxonomy',evidence_id=ipro_ev,supporting_json=json.dumps([ipro_ev,tev]),
            clade_row='clade:'+gid,species_row='species:'+key,all_species_row='allSpecies:'+key,
            metadata_json=json.dumps(dict(row=key,clade=gid,allSpeciesRow=key,name=name,species=name,speciesId=tid,taxonomy=taxurl,
                url=c.get('evidence',ipro_ev)['url'],basis='Released organism inventory and reviewed taxonomy',note='23 strain datasets include four Campylobacter jejuni strains; genus/species holdout is not claimed.'))))

    # Native GENERanno release: use its fixed HF test and create validation only
    # within the supplied train rows. Do not select Genos-m's unspecified folds.
    gener_url=f'https://huggingface.co/datasets/GenerTeam/prokaryotic-gener-tasks/tree/{GENER}'
    gener_ev=evidence('microbial-policy-gener-release','GENERanno Prokaryotic Gener Tasks: released targets',gener_url,
        'Ten configurations × train/test; full test reads and validated train Parquet footers',
        'All ten discussed targets have released sequence and label fields with fixed train/test files. Test labels are complete. Gene classification has 27,000/3,000 rows; resistance-gene classification has 14,538/1,600, so its native release is approximately 90/10 rather than Genos-m’s stated 80/20.',version=GENER)
    code_url=f'https://github.com/GenerTeam/GENERanno/blob/{GENER_CODE}/src/tasks/downstream/sequence_understanding.py'
    gener_code=evidence('microbial-policy-gener-scorer','GENERanno sequence-understanding evaluator',code_url,
        'Lines 136–161,255–275,410–427,449–604,722–781',
        'The native code preserves dataset test. If validation is absent, shuffled KFold(seed42,default10 folds) partitions train into fit/validation. Native model adaptation fine-tunes AutoModelForSequenceClassification. Classification metrics are accuracy, weighted F1 and MCC; regression reports MSE, MAE, R² and Pearson.',basis='code',version=GENER_CODE)
    c.source('microbial-policy-gener-paper','GENERanno: A Genomic Foundation Model for Metagenomic Annotation',
        f'https://github.com/GenerTeam/GENERanno/blob/{GENER_CODE}/README.md#-citation','paper-metadata',GENER_CODE,
        notes='Bibliographic citation in the official model release. Dataset and split statements use the inspected release/evaluator, not an abstract or inferred paper content.')
    c.put('papers',dict(id='generanno',title='GENERanno: A Genomic Foundation Model for Metagenomic Annotation',
        source_id='microbial-policy-gener-paper',year=2025,publication_date='2025-06-05',doi='10.1101/2025.06.04.656517',
        status='bioRxiv preprint',scope='benchmark-source',notes='Official release citation verified; native task data and code are the primary evidence for this catalogue entry.'))
    review('papers','generanno','Bibliographic title, DOI, year and first-posted date verified in the official release citation. No paper-only performance or protocol claim is inferred.',[gener_ev,gener_code])
    collection('prokaryotic-gener-tasks','GENERanno Prokaryotic Gener Tasks','Released bacterial gene-type, resistance-gene and nutrient/stress fitness targets; selected configurations are explicit.',gener_ev,'generanno')
    gener_tasks=sorted({r['task'] for r in inspection['gener_files']})
    for t in gener_tasks:
        pid='public-gener-'+t.removeprefix('genosm-');vid=pid+'-release'
        config=next(r['config'] for r in inspection['gener_files'] if r['task']==t)
        variant(vid,t,'GENERanno released train/test: '+config,gener_ev,'Released bacterial sequence cohort',notes='Native HF partitions and native validation-within-train protocol; not a reconstruction of Genos-m folds.',revision=GENER)
        membership(t,'prokaryotic-gener-tasks',gener_ev,vid)
        regression='fitness-' in t
        metrics=[('pearson','Held-out native test'),('mse','Held-out native test'),('mae','Held-out native test'),('r2','Held-out native test')] if regression else [('accuracy','Held-out native test'),('f1','Weighted F1 on held-out native test'),('mcc','Held-out native test')]
        c.protocol(pid,t,'GENERanno native released-split evaluation','fine-tune','Sequence classification/regression backbone and head; native Hugging Face Trainer',
            'Keep released HF test fixed. Partition supplied train with shuffled 10-fold KFold(seed42); selected fold is validation and all other train rows fit the model. No species, chromosome or homology separation is asserted.',
            'sequence / gene',gener_code,metrics=metrics,embeddings=False,fitted='Backbone and classification/regression head',
            selection='Validation-selected checkpoint/early stopping; default main metric MCC for classification, MSE for regression.',
            notes='This is native GENERanno data/evaluator use. Genos-m frozen MLP and conflicting/source-specific fold descriptions remain separate.',variant=vid)
        assignment(pid,t,'prokaryotic-gener-tasks',gener_ev)
        decision('prokaryotic-gener-tasks',t,gener_ev,pid,note='Select the pinned public GENERanno cohort and native test split; exclude Genos-m-specific partition claims from this selection.')
        for r in inspection['gener_files']:
            if r['task']!=t:continue
            c.count(t,r['rows'],'sequences',gener_ev,r['split'],pid,vid,method='measured',qualifier=r['method'])
            resource(t,'microbial-policy-gener-'+config+'-'+r['split'],c.get('evidence',gener_ev)['source_id'],
                config+' / '+r['split']+'.parquet',r['url'].replace('/resolve/','/blob/'),gener_ev,'huggingface',GENER,vid=vid,
                note='Fixed native sequence/label release; not a Genos-m-generated cohort.')
        resource(t,'microbial-policy-gener-code',c.get('evidence',gener_code)['source_id'],'GENERanno sequence-understanding evaluator',code_url,gener_code,
            'github',GENER_CODE,'evaluation-code','evaluation-code')
        task=c.get('tasks',t);task.update(status='artifact-audited',evidence_id=gener_ev,
            limitations='Native released train/test inputs and labels are available. Genos-m model-specific folds and score reproduction remain separate; no species/chromosome/homology holdout is established by these files.')
        if t=='genosm-gene-class':task['description']='Classify supplied bacterial fragments as CDS, pseudogene, tRNA, rRNA, ncRNA or intergenic sequence. Native GENERanno has 27,000 train and 3,000 test rows; validation is drawn within train. Genos-m reporting is a separate protocol.'
        review('protocols',pid,'Native loader, validation selection, scorer and target files inspected.',[gener_ev,gener_code],task['limitations'])
        review('tasks',t,'Public native target files checked; Genos-m reporting retained as separate model/protocol use.',[gener_ev,gener_code],task['limitations'])

    # The shared phenotype CSV exposes exactly the five reported GIDEON targets,
    # with the same observed-label counts and 1,175-genome union as Genos-m.
    ph=inspection['phenotypes'];ph_url=ph['url'].replace('/resolve/','/blob/')
    ph_ev=evidence('microbial-policy-bacbench-gideon','BacBench public GIDEON phenotype targets',ph_url,
        'Full labels.csv scan: genome_name/species/genus and five named gideon_* columns',
        'The public 24,462-row label file contains all five Genos-m phenotype targets. Positive/negative counts match: Gram550/602, anaerobe322/789, motile292/746, spore95/1074, beta-hemolysis52/631. Their union is 1,175 genome IDs. Labels join released DNA by genome_name; no new phenotype labels need to be constructed.',version=LABELS)
    dna_api=inspection['phenotype_dna']
    dna_revision=dna_api['revision'];dna_url=f'https://huggingface.co/datasets/macwiatrak/bacbench-phenotypic-traits-dna/tree/{dna_revision}'
    dna_ev=evidence('microbial-policy-bacbench-dna','BacBench released whole-genome DNA',dna_url,
        'All 50 pinned Parquet shards: complete genome_name-column projection; 24,462 genome IDs joined to observed GIDEON labels',
        'All 1,175 genome IDs needed by the five selected GIDEON targets occur in the public DNA release; zero labeled genomes lack a matching input ID. The complete genome_name columns were read using bounded HTTP ranges (3,449,723 bytes); dna_sequence columns were not read. Whole-genome storage and inference cost remains material.',version=dna_revision)
    c.put('policy_collections',dict(policy_id=POLICY,evaluation_id='bacbench',selected=True,
        note='Select native essentiality and the five released GIDEON phenotype targets; other BacBench tasks are outside this addition.'),('policy_id','evaluation_id'))
    wanted={'bacbench-essential',*TRAITS}
    for m in d['evaluation_tasks']:
        if m['evaluation_id']=='bacbench':decision('bacbench',m['task_id'],ph_ev,yes=m['task_id'] in wanted,
            note='Selected native essentiality / named GIDEON targets only.' if m['task_id'] in wanted else 'Outside the requested essentiality and five-phenotype addition.')
    decision('bacbench','bacbench-essential','final-bacbench-essential-scorer','bacbench-essential-protocol',
        note='Select the released 55-genome BacBench cohort and native validation-selected protocol; exclude Genos-m’s 51-genome cohort and LOAM test-layer selection.')
    native=c.get('protocols','bacbench-phenotype-protocol')
    for t in TRAITS:
        key=t.removeprefix('genosm-phenotype-');record=ph['traits'][key];pid='public-bacbench-gideon-'+key;vid=pid+'-labels'
        variant(vid,t,'Public BacBench '+record['column'],ph_ev,record['column'],notes='Use nonmissing +/- labels; + is positive. Match released DNA by genome_name. Counts match the Genos-m phenotype table; exact historical fitted split manifests are not asserted.',revision=LABELS)
        p=copy.deepcopy(native);p.update(id=pid,task_id=t,variant_id=vid,name='BacBench public '+record['column'],source_evidence_id=ph_ev,
            notes='Use the named GIDEON label column from released labels.csv. The native scorer fits per-target readouts on provided genome embeddings; model-specific chunk pooling is an integration choice, not a context-length benchmark.')
        c.put('protocols',p)
        for metric in [x for x in d['protocol_metrics'] if x['protocol_id']==native['id']]:
            x=dict(metric);x['protocol_id']=pid;c.put('protocol_metrics',x,('protocol_id','metric_id'))
        assignment(pid,t,'bacbench',ph_ev)
        decision('bacbench',t,ph_ev,pid,note='Select public GIDEON labels joined to released BacBench DNA and evaluated with the native BacBench readout/split procedure; no Genos-m-only cohort construction.')
        c.count(t,record['rows'],'genomes with observed label',ph_ev,'evaluation',pid,vid,method='measured')
        for label,n in record['class_counts'].items():c.count(t,n,'genomes with observed label',ph_ev,'positive' if label=='+' else 'negative',pid,vid,method='measured')
        resource(t,'microbial-policy-gideon-labels',c.get('evidence',ph_ev)['source_id'],'BacBench GIDEON phenotype labels',ph_url,ph_ev,'huggingface',LABELS,vid=vid,note='Select '+record['column']+'; join by genome_name.')
        resource(t,'microbial-policy-bacbench-genome-dna',c.get('evidence',dna_ev)['source_id'],'BacBench whole-genome DNA',dna_url,dna_ev,'huggingface',dna_revision,vid=vid,note='Large released genome corpus; stream/select matching genome_name values.')
        task=c.get('tasks',t);task.update(status='artifact-audited',evidence_id=ph_ev,
            input_description='Bacterial genome DNA; pooled frozen representations (model-specific chunking recorded by protocol)',
            description='Predict the named GIDEON binary phenotype using publicly released BacBench genome inputs and observed labels. Native BacBench and Genos-m protocols remain distinct.',
            limitations='Public observed-label counts match Genos-m’s phenotype table. Exact historical fitted Genos-m split/checkpoint manifests are not supplied; use the linked native BacBench split/readout procedure. All required genome IDs match the released DNA; full DNA payload was not downloaded.')
        review('tasks',t,'All public label rows and exact target columns inspected; all DNA genome IDs projected and joined, and native readout checked.',[ph_ev,dna_ev,'final-bacbench-phenotype-scorer'],task['limitations'])
        review('protocols',pid,'Named target, genome-ID join and native scorer/grouped split reviewed.',[ph_ev,dna_ev,'final-bacbench-phenotype-scorer'],task['limitations'])

    # A global missing-cohort note cannot describe the native released variants.
    # Keep its actual Genos-m-only scope on the original model protocol instead.
    target_set={PROMOTER,*gener_tasks,*TRAITS}
    for limit in d['source_limits']:
        if limit['entity_table']=='tasks' and limit['entity_id'] in target_set and limit['field'] in {'processed_cohort','model_specific_processed_cohort'}:
            task=limit['entity_id'];protocol=task+'-linear' if task in TRAITS else task+'-mlp'
            limit.update(entity_table='protocols',entity_id=protocol,field='historical_genosm_run_manifest',reason='not-reported',
                detail='Public native inputs/labels are linked separately. Genos-m’s exact fitted run/fold manifest is not supplied by its official repository.')

    # New native protocols belong in the splitting-strategy survey too.
    def split_design(id,name,rule,selection,interpretation,eid,protocols,strategies,ev):
        c.put('split_designs',dict(id=id,name=name,layer='supervised',partition_rule=rule,selection_rule=selection,
            interpretation=interpretation,sort_order=1000+len(d['split_designs']) if not any(x['id']==id for x in d['split_designs']) else c.get('split_designs',id)['sort_order']))
        c.put('split_design_evaluations',dict(design_id=id,evaluation_id=eid),('design_id','evaluation_id'))
        for field in ['partition_rule','selection_rule','interpretation']:
            c.put('split_design_evidence',dict(design_id=id,field=field,evidence_id=ev),('design_id','field','evidence_id'))
        for pid in protocols:
            c.put('split_design_protocols',dict(design_id=id,protocol_id=pid),('design_id','protocol_id'))
            for s in strategies:c.put('split_protocol_strategies',dict(protocol_id=pid,strategy_id='split-strategy-'+s,note=rule,evidence_id=ev),('protocol_id','strategy_id'))
        for s in strategies:c.put('split_design_strategies',dict(design_id=id,strategy_id='split-strategy-'+s),('design_id','strategy_id'))
    split_design('design-ipro-native','iPro-MP: released strain-specific test',c.get('protocols','ipro-mp-native')['split_rule'],
        'Select epochs only within training CV by validation AUROC.',
        'Tests new short windows within the same strain datasets; the 23 filesets do not establish 23 distinct species or taxonomic transfer.',
        'ipro-mp-evals',['ipro-mp-native'],['random','released'],ipro_code)
    split_design('design-prok-gener-native','GENERanno: fixed test and train-only validation',
        'Fixed native HF train/test files; 27,000/3,000 gene-type rows and 14,538/1,600 AMR-gene rows. Random 10-fold seed42 validation is drawn only within train.',
        'Validation-selected checkpoint; native classification MCC and regression MSE defaults.',
        'No biological identity holdout established. These native splits do not adopt Genos-m’s conflicting 80/20 or unspecified whole-cohort folds.',
        'prokaryotic-gener-tasks',['public-gener-'+t.removeprefix('genosm-') for t in gener_tasks],['released','random'],gener_code)
    for pid in ['public-bacbench-gideon-'+t.removeprefix('genosm-phenotype-') for t in TRAITS]:
        existing=next(r['design_id'] for r in d['split_design_protocols'] if r['protocol_id']=='bacbench-phenotype-protocol')
        c.put('split_design_protocols',dict(design_id=existing,protocol_id=pid),('design_id','protocol_id'))
        c.put('split_protocol_strategies',dict(protocol_id=pid,strategy_id='split-strategy-taxon',note=native['split_rule'],evidence_id='final-bacbench-phenotype-scorer'),('protocol_id','strategy_id'))

    for s in d['sources']:
        if s['id'].startswith('microbial-policy-'):s['retrieved']=DATE
        if s['local_path']=='data/support/research/catalog/taxonomy-inspections.json':s['sha256']=hashlib.sha256((ROOT/'data/support/research/catalog/taxonomy-inspections.json').read_bytes()).hexdigest()
    for e in d['evidence']:
        if e['id'].startswith('microbial-policy-'):e['inspected']=DATE
    return organism_views(d)


if __name__=='__main__':
    file=ROOT/'data/support/cache/catalogue.json';data=curate(json.loads(file.read_text()))
    file.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    print('Selected public microbial targets; Genos-m collection remains unselected.')
