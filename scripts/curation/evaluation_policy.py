"""Author the approved, protocol-specific ID/OD evaluation policy offline."""
import json
from common import ROOT

POLICY='initial-evaluation-policy'
CARBON='https://github.com/huggingface/carbon/blob/4ca3ce3e5c55e5821d6068bac5c6e3806027a26f/carbon/evaluation/'
MRNA='https://github.com/morrislab/mRNABench/blob/778d691ab91c51c03addeb9219229f2ec81d195c/mrna_bench/'


def populate(d):
    # Replace collection-wide inheritance and all historical selections. The
    # scientific catalogue, release reviews and coverage assignments stay intact.
    for table in ['policy_collections','policy_task_decisions','policy_tasks','policy_constructions','policy_protocols']:
        d.pop(table,None)
    d['plan_steps']=[dict(id='define-evaluation-policy',title='Define evaluation policy',sort_order=1)]
    d['evaluation_policies']=[dict(id=POLICY,step_id='define-evaluation-policy',reviewed='2026-11-30',
        selection_rule='ID: development monitoring. OD: task/assay holdout reserved from training decisions for primary reporting. These are policy uses, not verified pretraining sequence exclusions. Selections are specific to one source protocol and, where stated, one released target variant. Public gated releases remain eligible. BRCA2 is OD and requires preparation from upstream experimental results; no other construction is selected.')]
    rows=[]

    def add(tid,eid,pid,distribution,title,purpose,scope,preparation,urls,variant=None):
        rows.append(dict(id='policy-'+tid,policy_id=POLICY,evaluation_id=eid,task_id=tid,
            protocol_id=pid,variant_id=variant,distribution=distribution,title=title,purpose=purpose,
            scope=scope,preparation=preparation,requires_preparation=int(tid=='evo-brca2'),
            sort_order=len(rows)+1,evidence_urls_json=json.dumps(urls)))

    add('generator-recovery','carbon-evals','carbon-recovery-protocol','ID',
        'Carbon / GENERator sequence continuation','Frequent monitoring of generative sequence modeling.',
        'Carbon protocol: 6,144-bp prompt, generate 30 bases; decoded nucleotide accuracy. Use the released sequence-recovery panel, not a reconstructed historical paper cohort. Taxonomic configurations are reporting strata, not species holdouts.',
        'Released data and evaluator; adapt model generation to nucleotide output.',
        ['https://huggingface.co/datasets/GenerTeam/sequence-recovery',CARBON+'sequence_recovery.py'])
    add('carbon-clinvar-coding','carbon-evals','carbon-clinvar-coding-protocol','ID',
        'Carbon coding ClinVar','Incremental coding variant-effect monitoring.',
        'The released 39,473-variant coding cohort; terminal-base reference/alternate likelihood scoring with Carbon’s 24-kb upstream context. No noncoding ClinVar selection.',
        'Released variant table; load the matching reference-genome sequence.',
        ['https://huggingface.co/datasets/HuggingFaceBio/clinvar-vep',CARBON+'clinvar_vep_eval.py'])
    for suffix,target in [('dev','developmental'),('hk','housekeeping')]:
        add('deepstarr-'+suffix,'carbon-evals','carbon-deepstarr-'+suffix+'-protocol','ID',
            'DeepSTARR '+target+' enhancer activity','Regulatory-function evaluation with an experimental reporter target.',
            'Carbon scaled-activity regression on 249-bp constructs. Preserve the native chromosome partitions, including the untouched test partition. The two promoter targets share a dataset but are separate tasks; chromosome separation alone is not treated as strong OD.',
            'Released sequences, labels and partitions; fit the regression readout with the selected fine-tuning protocol.',
            ['https://huggingface.co/datasets/GenerTeam/DeepSTARR-enhancer-activity','https://zenodo.org/records/5502060'])
    add('mrna-mrl-sample-egfp','mrnabench','mrna-mrl-sample-egfp-protocol','ID',
        'mRNABench EGFP mean ribosome loading','Translation prediction within the reporter-library distribution.',
        'Only target_mrl_egfp_unmod from the random-UTR EGFP reporter library. Use sequence-only frozen embeddings and the benchmark regression/splitting procedure; modified-RNA conditions and other libraries are not selected.',
        'Released reporter sequences and measurements; fit the frozen-embedding regression readout.',
        ['https://huggingface.co/datasets/morrislab/mrl-sample/blob/ef67f7cf8a999bb1c412ad6551aa7d9f901cbb95/mrl-sample-egfp.parquet',MRNA+'datasets/mrl_sample.py'],
        variant='mrna-mrl-sample-egfp-native-target-mrl-egfp-unmod')
    add('mrna-rnahl-human','mrnabench','mrna-rnahl-human-protocol','ID',
        'mRNABench human transcript stability','Mature-mRNA functional prediction.',
        'Sequence-only frozen-embedding readout of the human stability-associated first principal component, not half-life in hours. Preserve source gene grouping and disclose incomplete HomoloGene mapping; this is not a strict homology-OD claim. Optional CDS/splice annotation inputs are excluded.',
        'Released mature-transcript sequences and targets; fit the regression readout.',
        ['https://huggingface.co/datasets/morrislab/rnahl-saluki-human',MRNA+'datasets/rna_hl_human.py'],
        variant='mrna-rnahl-human-native-target')
    add('carbon-niah','carbon-evals','carbon-niah-protocol','ID',
        'Carbon genomic NIAH','Context-extension development diagnostic.',
        'Decoded exact key–value retrieval on released genomic-NIAH prompts. Retain context length and difficulty in reporting; auxiliary likelihood preference is not selected and does not replace exact retrieval.',
        'Released prompts and evaluator; adapt model generation and report lengths in bases.',
        ['https://huggingface.co/datasets/HuggingFaceBio/genomic-niah',CARBON+'genome_niah_eval.py'])
    add('traitgym-mendelian','carbon-evals','carbon-traitgym-mendelian','OD',
        'TraitGym Mendelian','Primary reporting on held-out regulatory pathogenicity.',
        'Carbon’s released 8,192-bp reference/alternate windows and fixed matched-9 cohort: 3,380 variants. Zero-shot scoring with chromosome-weighted average precision. Reserve the whole task from training decisions; no fitted probe, transcript-context or MSA protocol is selected.',
        'Released sequence pairs and labels; zero-shot likelihood scoring.',
        ['https://huggingface.co/datasets/HuggingFaceBio/traitgym/blob/6eceaea880a6bc503b95fe4da5550acf4b9bf59e/mendelian_traits_vep.parquet',CARBON+'vep_eval.py'],
        variant='traitgym-mendelian-carbon-8192bp')
    add('rnagym-li-2016-trna','rnagym','rnagym-li-2016-trna-rnagym','OD',
        'RNAGym Li 2016 tRNA fitness','Primary reporting on a held-out experimental ncRNA fitness assay.',
        'The released 65,536-variant, 72-nt yeast tRNA assay; zero-shot fitness ranking. Reserve the whole assay from development and downstream fitting. Use a fixed common eligible cohort across models; no supervised random/min-similarity or NABench protocol is selected.',
        'Released sequences and growth measurements; zero-shot sequence scoring.',
        ['https://marks.hms.harvard.edu/rnagym/fitness_prediction/fitness_processed_assays.zip','https://github.com/MarksLab-DasLab/RNAGym/blob/2828cf99316d75daaa8d832a2573cbb25bbd35fe/fitness/reference_sheet_final.csv'],
        variant='rnagym-li-2016-trna-archive')
    add('evo-brca2','carbon-evals','carbon-evo-brca2','OD',
        'BRCA2 saturation genome editing','Primary reporting on experimentally measured coding variant effects.',
        'Huang et al. BRCA2 saturation genome editing, using Carbon-style centered-window likelihood scoring. Reserve the assay from training decisions in this policy, although Carbon used it for development. The prepared cohort is not asserted identical to Carbon’s inaccessible retained table or the original Evo cohort.',
        'Public upstream experimental results; prepare and verify variant labels, the scoring cohort and sequence windows. This is the only selected task requiring upstream input preparation.',
        ['https://www.nature.com/articles/s41586-024-08388-8','https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE270424',CARBON+'vep_eval.py'])
    d['policy_selections']=rows
    updated=next(r for r in d['metadata'] if r['key']=='updated')
    updated['value']=max(updated['value'],'2026-11-30')
    return d


if __name__=='__main__':
    path=ROOT/'data/catalogue.json'
    path.write_text(json.dumps(populate(json.loads(path.read_text())),ensure_ascii=False,indent=2)+'\n')
    print('Replaced policy: 7 ID tasks, 3 OD tasks; one explicitly scoped protocol per task.')
