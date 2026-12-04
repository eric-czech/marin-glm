"""Separate UTR targets from mature-transcript inputs without reselecting tasks.

This updates the shared curriculum definitions and the 42 reviewed task
identities affected by the former combined column. Other assignments and source
participation are retained. Routine builds do not rerun authoring operations.
"""
import copy
import json

from common import Catalogue, ROOT
from training_data_review import populate_hierarchy

DATE='2026-11-29'
SAMPLES={'mrna-mrl-sample-'+x for x in ['egfp','mcherry','designed','varying']}
VARIANTS={'mrna-'+x for x in ['utr-variants-bohn-utr5','utr-variants-bohn-utr3','vep-traitgym-complex','vep-traitgym-mendelian']}
MATURE={'evo-mrna-decay','pgb-lncrna',*VARIANTS,*{'mrna-'+x for x in [
    'eclip-binding-k562','eclip-binding-hepg2','go-bp','go-cc','go-mf',
    'rnahl-human','rnahl-mouse','rna-loc-fazal','rna-lifecycle-ietswaart',
    'prot-loc','mirna-target','mrl-sugimoto','mrl-hl-lbkwk-hl','mrl-hl-lbkwk-mrl',
    'translation-efficiency-human','translation-efficiency-mouse']}}
UTRS={*SAMPLES,*VARIANTS,'traitgym-mendelian','traitgym-complex','carbon-clinvar-noncoding',
    'botanic1-regions','aido2-human-elements','genecad-legacy-nucleotide','genecad-legacy-exon',
    'genecad-legacy-transcript','bend1-expression-variant','bend1-disease-variant','evo1-kosuri-protein',
    'deepd-maize-routing-utr','evo-euk-mutation-preferences','botanic1-sae-region-concepts'}
EXONS={'rnagym-julien-2016-mrna':'completion-julien','rnagym-ke-2017-mrna':'completion-ke'}
REVIEWED=MATURE|UTRS|set(EXONS)
POLICY_TABLES=['plan_steps','evaluation_policies','policy_selections']


def curate(d):
    before={table:copy.deepcopy(d[table]) for table in POLICY_TABLES}
    c=Catalogue(d);populate_hierarchy(d)
    tasks={t['id']:t for t in d['tasks']};protocols={p['id']:p for p in d['protocols']}
    assert REVIEWED<=set(tasks) and len(REVIEWED)==42
    sample_ev=c.evidence('rna-column-sample-construct','src-mrna-mrl-sample-egfp-data',
        'MRLSample docstring; PRIMER_SEQ/EGFP_CDS/MCHERRY_CDS; _process_raw_data',
        'Each Sample library varies a 5′ UTR while adding a fixed primer and EGFP or mCherry backbone. The released full reporter strings therefore support UTR variation, not variation across complete mature transcripts. UTR, full-reporter and model-truncated inputs must be distinguished.',
        basis='code')
    transcript_ev=c.evidence('rna-column-traitgym-transcripts','src-mrna-vep-traitgym-complex-data',
        '_generate_dataset_from_scratch; _generate_sequence_context; _convert_zero_shot_to_lp',
        'The mRNABench TraitGym adapter restricts variants to 5′/3′ UTRs but supplies assembled reference/variant transcript sequences and CDS/splice input annotations. This is UTR-target evaluation in mature-transcript context; it is distinct from the genomic-window TraitGym protocols.',basis='code')
    inspection=json.loads((ROOT/'data/support/research/catalog/rna-column-inspections.json').read_text())
    input_evidence={}
    for f in inspection['files']:
        assert all(f[k]==f['rows'] for k in ['cds_length_matches','splice_length_matches',
            'has_cds_annotation','has_splice_annotation','has_transcript_id'])
        eid='rna-column-input-'+f['file'].replace('.parquet','')
        sid=eid+'-source'
        url=f'https://huggingface.co/datasets/{f["repo"]}/blob/{f["revision"]}/{f["file"]}'
        c.source(sid,'mRNABench transcript input annotations: '+f['file'],url,'inspection',f['revision'],'data/support/research/catalog/rna-column-inspections.json')
        c.evidence(eid,sid,'Complete pinned sequence/cds/splice/transcript_id columns',
            f'All {f["rows"]:,} released rows have transcript IDs, CDS and splice annotations, with both input-track lengths equal to sequence length. The target remains UTR-specific; transcript context and auxiliary annotations are supplied inputs, not gene/splice reconstruction outputs.',basis='data')
        for slug in f['dataset_names']:input_evidence['mrna-'+slug]=eid
    categories={}
    for r in d['task_categories']:
        if r['category_id'] in {'utr','utr5','utr3'}:categories.setdefault(r['task_id'],r['evidence_id'])
    inputs={}
    for r in d['field_evidence']:
        if r['entity_table']=='tasks' and r['field']=='input_description':inputs[r['entity_id']]=r['evidence_id']
    retained=[];affected={}
    for a in d['protocol_training_components']:
        tid=protocols[a['protocol_id']]['task_id']
        if tid in EXONS and a['component_id']=='pre-genes':
            a.update(evidence_id=EXONS[tid],rationale='The source assay scores a supplied short exon/minigene fragment and its splice effect. It does not supply a complete mature transcript or assess transcript reconstruction.')
        if tid in REVIEWED and a['component_id'] in {'pre-mrna','pre-utr'}:
            affected.setdefault((a['protocol_id'],a['population_id']),a)
        else:retained.append(a)
    for (pid,pop),original in affected.items():
        tid=protocols[pid]['task_id']
        for comp,yes in [('pre-utr',tid in UTRS),('pre-mrna',tid in MATURE)]:
            if not yes:continue
            a=copy.deepcopy(original)
            if tid in SAMPLES:
                ev=sample_ev;note='Variable 5′ UTR with a fixed reporter backbone. The complete supplied reporter is not evidence of evaluation across variable mature transcripts.'
            elif tid in VARIANTS:
                ev=input_evidence[tid]
                note=('The perturbation/target is a 5′/3′ UTR variant; released rows supply assembled transcript context with CDS/splice input annotations.' if comp=='pre-utr' else
                    'Released reference/variant mature-transcript context is supplied with CDS/splice input annotations. The measured target remains a UTR variant effect; no genomic transcript reconstruction is tested.')
                if 'traitgym' in tid:c.field('protocols',pid,'training_components',transcript_ev)
            elif comp=='pre-utr':
                ev=categories[tid];note='The source identifies a UTR input, perturbed region or annotation target. Genomic windows and component annotation do not establish a complete mature-transcript input.'
            else:
                ev=inputs.get(tid,tasks[tid]['evidence_id'])
                if tid=='pgb-lncrna':ev='final-pgb-primary-methods'
                note='The evaluated input contains assembled mature-transcript sequence or variable transcript constructs. Source-specific suffix truncation and region-selecting adapters remain explicit. Ordinary downstream probes remain pretraining evaluations.'
            a.update(id=pid+'--'+comp+'--'+(pop or 'all'),component_id=comp,rationale=note,evidence_id=ev)
            retained.append(a)
    # A later import may append unrelated protocols. Preserve their document
    # order when this review makes no semantic changes to assignment records.
    original=d['protocol_training_components']
    original_by_id={a['id']:a for a in original}
    unchanged=len(original)==len(retained) and all(original_by_id.get(a['id'])==a for a in retained)
    d['protocol_training_components']=original if unchanged else retained
    for tid,ev in EXONS.items():
        for p in protocols.values():
            if p['task_id']==tid:c.field('protocols',p['id'],'training_components',ev,'Short exon assay; excluded from mature-transcript coverage.')
    for e in d['evidence']:
        if e['id'].startswith('rna-column-'):e['inspected']=DATE
    for s in d['sources']:
        if s['id'].startswith('rna-column-'):s['retrieved']=DATE
    assert before=={table:d[table] for table in POLICY_TABLES},'Column review must not alter policy selections'
    return d


if __name__=='__main__':
    path=ROOT/'data/support/cache/catalogue.json'
    path.write_text(json.dumps(curate(json.loads(path.read_text())),ensure_ascii=False,indent=2)+'\n')
    print('Updated 22 shared columns and reviewed RNA input assignments; policy choices preserved.')
