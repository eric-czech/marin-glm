"""Record usable source releases separately from paper-specific retained cohorts."""
import json
from common import Catalogue, ROOT


def populate(d):
    c = Catalogue(d)
    inspected = json.loads((ROOT/'data/support/research/catalog/public-task-release-inspections.json').read_text())
    repos = {r['repo']: r for r in inspected['repositories']}

    def release(key, repo, statement, paths=None, model=False):
        r = (inspected['generation_components'][repo] if model else repos[repo])
        prefix = 'https://huggingface.co/' + ('' if model else 'datasets/') + repo
        url = prefix+'/tree/'+r['sha']
        if model:url = prefix+'/blob/'+r['sha']+'/backbone_metadata.json'
        sid = 'release-inputs-'+key
        c.source(sid, repo+' released files', url, kind='dataset', version=r['sha'],
            notes='Public manifest and card inspected; gated payload access is not inferred from anonymous download errors.')
        ev = c.evidence(sid+'-manifest', sid,
            'HF API revision, gated status and complete file inventory; public card; '+('; '.join(paths) if paths else 'release inventory'),
            statement, basis='data')
        rid = c.resource(sid+'-data', sid, repo, 'dataset', 'huggingface', url, ev,
            revision=r['sha'], availability='restricted' if r['gated'] else 'public', notes=statement)
        return ev, rid, url

    def variant(task, name, ev, note, revision, suffix='released-inputs'):
        vid = task+'-'+suffix
        c.put('variants', dict(id=vid, task_id=task, name=name, evidence_id=ev,
            context='Released source-data variant; original-paper cohort/protocol retained separately.',
            input_length=None, dataset_revision=revision, target_count=None,
            target_unit=None, notes=note))
        c.field('tasks', task, 'released-data-scope', ev, note)
        return vid

    note = ('All 17 held-out test assemblies are released with soft-masked bgzip FASTA plus FAI/GZI, '
        'reference_longest_isoform.gff3.gz, reference_all_isoforms.gff3.gz and pseudogenes.bed. '
        'References are coding-only gene/mRNA/CDS records, not UTR annotations. The full file manifest and card were inspected; '
        'one insect reference GFF3, FAI and pseudogene BED were read. Whole genomes were not downloaded. '
        'Released reference counts differ from paper tables; these are a separately versioned reference, not proof of the paper’s exact retained rows. '
        'Gated model predictions/weights are separate from these public evaluation inputs.')
    ev, rid, _ = release('ntv3-annotation', 'InstaDeepAI/NTv3_annot_dataset', note)
    rev = repos['InstaDeepAI/NTv3_annot_dataset']['sha']
    for task in ['ntv3-annotation-exon','ntv3-annotation-gene','ntv3-annotation-runtime',
                 'ntv3-annotation-intron-chain','ntv3-annotation-protein-identity',
                 'ntv3-annotation-valid-orf','ntv3-annotation-busco']:
        n = note
        if task in {'ntv3-annotation-intron-chain','ntv3-annotation-protein-identity','ntv3-annotation-valid-orf','ntv3-annotation-busco'}:
            n += (' Released variant: the complete cow and beluga assemblies. Translate the supplied CDS reference and the new caller’s GFF3 on the same contigs; '
                  'this does not reconstruct the paper’s staged-contig subset or establish the paper’s reported denominator.')
        vid = variant(task, 'Released whole-assembly annotation inputs and coding references', ev, n, rev)
        c.task_resource(task, rid, ev, variant=vid, note=n)
        c.count(task, 2 if task in {'ntv3-annotation-intron-chain','ntv3-annotation-protein-identity','ntv3-annotation-valid-orf','ntv3-annotation-busco'} else 17,
            'released test assemblies', ev, variant=vid, method='measured', qualifier=n)
    c.collection_resource('ntv3-evals', rid, ev, note=note)
    for row in inspected['annotation_test_species']:
        sid = 'release-inputs-ntv3-annotation'
        url = 'https://huggingface.co/datasets/InstaDeepAI/NTv3_annot_dataset/tree/'+rev+'/'+row['clade']+'/test_species/'+row['assembly']
        rs = c.resource('ntv3-reference-'+row['assembly'], sid,
            row['species']+': genome and coding references', 'dataset', 'huggingface', url, ev,
            revision=rev, notes=f"Released card: {row['contigs']:,} contigs, {row['genes']:,} genes, {row['transcripts']:,} coding transcripts. {row['annotation']}. Whole-assembly release counts; not paper-filtered counts.")
        for task in ['ntv3-annotation-exon','ntv3-annotation-gene']:
            c.task_resource(task,rs,ev,variant=task+'-released-inputs',note='Species-specific released inputs/reference; card counts are versioned separately from paper scoring denominators.')

    note = ('Gated processed DeepSTARR input/label release: full_sequence (4,096 bp), enhancer_sequence (249 bp), '
        'promoter (DSCP/RpS12), discrete_label and measured activity, in train/validation/test Parquet files, with backbone metadata. '
        'Card reports approximately 804,592 / 81,140 / 82,372 reporter records (two contexts per enhancer). '
        'This supports computational conditional generation using measured natural-sequence reference/conditioning data. '
        'It is not the newly synthesized NTv3 design library or its wet-lab measurements. '
        'File inventory/card verified; gated rows were not read. The card’s fixed bin edges [-2.5,0,2.5,5] differ from the paper’s per-promoter range-based binning.')
    ev,rid,_ = release('ntv3-fly-generation','InstaDeepAI/NTv3_enhancer_generation',note)
    for task in ['ntv3-design-fly','ntv3-design-fly-specificity']:
        vid=variant(task,'Released natural-enhancer conditioning/reference data; computational evaluation',ev,note,repos['InstaDeepAI/NTv3_enhancer_generation']['sha'])
        c.task_resource(task,rid,ev,variant=vid,note=note)
    oracle=inspected['generation_components']['anonymous-3E42/DeepSTARR_oracle']
    sid='release-inputs-deepstarr-oracle';url='https://huggingface.co/anonymous-3E42/DeepSTARR_oracle/tree/'+oracle['sha']
    c.source(sid,'D3 DeepSTARR oracle checkpoint',url,kind='model',version=oracle['sha'])
    oe=c.evidence(sid+'-manifest',sid,'Public HF model inventory and D3 README Oracle Models links',
        'Public oracle_DeepSTARR_DeepSTARR_data.ckpt is released. The D3 evaluation code loads this independent predictor; generated sequences are outputs of the new model, not missing benchmark inputs.',basis='data')
    rr=c.resource(sid+'-resource',sid,'D3 DeepSTARR scoring oracle','evaluation-code','huggingface',url,oe,revision=oracle['sha'])
    for task in ['ntv3-design-fly','ntv3-design-fly-specificity']:c.task_resource(task,rr,oe,relation='evaluation-code',note='Computational oracle arm only; new wet-lab measurements remain a distinct, unreleased design validation cohort.')

    note = ('The released NTv3 plant-promoter model includes backbone_metadata.json containing reporter templates and promoter slots; '
        'the public 06_plant_promoter_generation notebook defines activity bins, two assay systems, seeded sampling and scoring with the two released Jores 2021 CNNs. '
        'Backbone/model files require manual HF approval and remain eligible as released resources. '
        'This is an oracle-based promoter design protocol; it does not release the plant enhancer task or experimentally validate new designs. '
        'Generation conditioning is assay system and activity, not source-species identity.')
    ev,rid,_=release('ntv3-plant-promoter','InstaDeepAI/NTv3_generative_plant_promoter',note,model=True)
    task='ntv3-design-plant-promoter';vid=variant(task,'Released reporter templates and computational promoter design protocol',ev,note,inspected['generation_components']['InstaDeepAI/NTv3_generative_plant_promoter']['sha'])
    c.task_resource(task,rid,ev,variant=vid,note=note)
    url='https://huggingface.co/spaces/InstaDeepAI/ntv3/blob/'+inspected['space_revisions']['InstaDeepAI/ntv3']+'/notebooks_tutorials/06_plant_promoter_generation.ipynb'
    c.source('release-inputs-ntv3-promoter-notebook','NTv3 promoter sampling and scoring notebook',url,kind='code',version=inspected['space_revisions']['InstaDeepAI/ntv3'])
    ne=c.evidence('release-inputs-ntv3-promoter-notebook-code','release-inputs-ntv3-promoter-notebook','load_backbones, generate_promoters, load_jores_oracles and Experiments 1–2',note,basis='code')
    rr=c.resource('release-inputs-ntv3-promoter-code','release-inputs-ntv3-promoter-notebook','Promoter templates, sampling and Jores oracle scoring','evaluation-code','huggingface',url,ne,revision=inspected['space_revisions']['InstaDeepAI/ntv3'])
    c.task_resource(task,rr,ne,relation='evaluation-code',variant=vid,note=note)

    b=inspected['requester_pays'];sid='release-inputs-borzoi';note=(
        'Borzoi releases processed training/evaluation data at gs://borzoi-paper/data/, with checked-in sequence folds and human target identities. '
        'GCS is Requester Pays: a billable project is required; an anonymous 400 is not evidence of a missing release. '
        'Usable selection is the human Borzoi target-resolution comparison (32 bp), not NTv3’s unreleased native 1-bp post-training target bundle or matched context sweep. '
        'Author release documentation and fold/target files inspected; multi-TB objects were not downloaded.')
    c.source(sid,'Borzoi released processed data and access instructions',b['url'],kind='dataset',version='f10f8c799639dd2cfc0c1eb09499bfc47ab9cf8a')
    ev=c.evidence(sid+'-access',sid,'README Training Data Availability; examples/targets_human.txt; data/sequences_human.bed.gz',note,basis='documentation')
    rid=c.resource(sid+'-resource',sid,'Borzoi processed data (Requester Pays GCS)','dataset','other',b['data'],ev,availability='restricted',notes=note)
    for task in ['ntv3-borzoi-atac','ntv3-borzoi-chip','aido2-coverage-cage','aido2-coverage-dnase','aido2-coverage-histone-chip','aido2-coverage-rna','aido2-coverage-tf-chip']:
        vid=variant(task,'Released human Borzoi target-resolution evaluation',ev,note,'Borzoi paper release',suffix='released-borzoi')
        c.task_resource(task,rid,ev,variant=vid,note=note)

    row=inspected['re2g'];url=row['url'].replace('raw.githubusercontent.com/','github.com/').replace('/b6acebfb8a32d9be93430766196ace8d94e39efe/','/blob/b6acebfb8a32d9be93430766196ace8d94e39efe/')
    sid='release-inputs-re2g';note=(
        'The public processed GRCh38 K562 table contains 10,412 element–gene pairs with enhancer/TSS coordinates, measured gene, effect, significance and Regulated labels. '
        '487 Regulated=TRUE, 9,924 FALSE and one NA; 569 have Significant=TRUE, so significance and regulatory-effect labels must not be conflated. '
        'This is a released source-table variant, not NTv3’s 10,356-pair retained panel or 3,826-pair common-coverage subset. '
        'Apply the supplied labels to new-model scores; no raw-screen processing or cohort reconstruction is needed.')
    c.source(sid,'ENCODE-rE2G processed K562 element–gene inputs and labels',url,kind='dataset',version='b6acebfb8a32d9be93430766196ace8d94e39efe')
    ev=c.evidence(sid+'-table',sid,'Complete TSV read; every row, columns, counts and SHA-256 in data/support/research/catalog/public-task-release-inspections.json',note,basis='data')
    task='ntv3-re2g';vid=variant(task,'Released processed K562 source table',ev,note,'b6acebfb8a32d9be93430766196ace8d94e39efe')
    rr=c.resource(sid+'-resource',sid,'K562 element–gene coordinates, effects and regulatory labels','dataset','github',url,ev,revision='b6acebfb8a32d9be93430766196ace8d94e39efe',notes=note)
    c.task_resource(task,rr,ev,variant=vid,note=note)
    c.count(task,10412,'released element–gene rows',ev,variant=vid,method='measured',qualifier=note)

    abi=inspected['abi5'];rev=inspected['space_revisions']['living-models/botanic1-report'];sid='release-inputs-botanic-abi5'
    url='https://huggingface.co/spaces/living-models/botanic1-report/blob/'+rev+'/data/abi5-locus.json'
    note=('The ABI5 example releases all 5,948 candidate SNP positions, reference/alternate alleles and causal flags in a specified TAIR10 100-kb locus. '
        'The single causal SNP is chr2:15,205,931 G>C. Fixed alleles plus TAIR10 permit new-model input loading; precomputed abs_llr is not the label. '
        'This is one Arabidopsis locus, not the complete 545-study/14-species background-candidate release; study ranks alone do not provide the latter.')
    c.source(sid,'BOTANIC-1 ABI5 candidate/causal panel',url,kind='dataset',version=rev)
    ev=c.evidence(sid+'-rows',sid,'Every variants[] row; species, assembly, chrom, start/end and causal fields',note,basis='data')
    task='botanic1-causal';vid=variant(task,'Released ABI5 candidate ranking panel (Arabidopsis only)',ev,note,rev)
    rr=c.resource(sid+'-resource',sid,'ABI5: 5,948 SNPs, alleles and causal label','dataset','huggingface',url,ev,revision=rev,notes=note)
    c.task_resource(task,rr,ev,variant=vid,note=note);c.count(task,5948,'released candidate SNPs',ev,variant=vid,method='measured',qualifier=note)
    note=('The gated BOTANIC-1 pretraining release has eight 8-kb test shards, eight training shards and provenance files. '
        'These are released data despite the gate. They do not contain the paper’s matched masked-position 8–128-kb context-length evaluation or retrieval queries. '
        'The card states that the 16–128-kb corpora are not in this release. A fixed 8-kb test corpus does not establish a released context-extension benchmark.')
    ev,rr,_=release('botanic-pretraining','living-models/Botanic1-pretraining',note)
    c.task_resource('botanic1-pseudo-perplexity',rr,ev,relation='upstream-data',note=note)
    c.field('tasks','botanic1-pseudo-perplexity','released-data-scope',ev,note)

    note=('ClinVar_VEP_results.parquet is usable evaluation data, not only predictions: 40,976 fixed chrom/pos/ref/alt rows have label and coding/noncoding type fields, '
        'alongside baseline scores. hg38.parquet supplies the 24 reference chromosomes. The official viewer schema and 100 input/label rows were inspected; full chromosome strings were not downloaded. '
        'Use labels and alleles to evaluate a new model; do not treat baseline score columns as targets. Retained rows need not equal another paper’s ClinVar cohort.')
    ev,rr,_=release('generator-clinvar','GenerTeam/variant-effect-prediction',note,paths=['ClinVar_VEP_results.parquet','hg38.parquet'])
    for task in ['generator-clinvar','generator2-clinvar']:
        vid=variant(task,'Released GENERator ClinVar alleles and labels',ev,note,repos['GenerTeam/variant-effect-prediction']['sha'])
        c.task_resource(task,rr,ev,variant=vid,note=note);c.count(task,40976,'released variant rows',ev,variant=vid,method='measured',qualifier='Official dataset viewer metadata; 100 rows inspected, not full payload scan.')

    for task,repo,n in [('generator-family-p450','GenerTeam/cytochrome-p450-cds',293721),('generator-family-histone','GenerTeam/histone-cds',156480)]:
        note=(f'The public train split has {n:,} paired protein_id/dna_sequence/protein_sequence records (viewer metadata; 100 rows inspected). '
            'This is the fine-tuning and natural-reference corpus for computational family generation, not a labeled held-out prediction set. '
            'It supports coding integrity, reference-length and novelty comparisons without recreating protein-to-DNA mappings. '
            'The release size differs from the paper’s approximately 400,000 entries per family. Original generated libraries and structural-evaluation subset identities are not supplied; '
            'selection of this released variant does not claim reproduction of the full AlphaFold3/FoldSeek analysis. New-model designs are outputs, not required released inputs.')
        ev,rr,_=release(task,repo,note)
        vid=variant(task,'Released paired CDS/protein training and natural-reference corpus',ev,note,repos[repo]['sha'])
        c.task_resource(task,rr,ev,variant=vid,note=note);c.count(task,n,'released natural-reference pairs',ev,variant=vid,method='measured',qualifier='Official viewer row count; payload sampled, not fully scanned.')
    # Preserve existing gated benchmark links and their restrictions. Confirmed
    # release manifests must never be relabeled missing because download needs login.
    for r in d['data_resources']:
        if 'illumina-ai/SpliceAI2-data/' in r['url']:
            r['notes'] = r['notes'].split(' Release rechecked 2026-11-28:')[0] + (' Release rechecked 2026-11-28: auto-gated HF manifest contains this benchmark TSV; accepting terms/access is required, but the dataset is released. No gated payload scan is claimed.')
    for s in d['sources']:
        if s['id'].startswith('release-inputs-'):s['retrieved']='2026-11-28'
    for e in d['evidence']:
        if e['id'].startswith('release-inputs-'):e['inspected']='2026-11-28'
    return d
