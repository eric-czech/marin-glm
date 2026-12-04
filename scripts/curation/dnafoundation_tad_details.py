"""Expose the verified TAD inputs and runnable code on the task record."""
import json
from common import Catalogue


def populate(d):
    c=Catalogue(d)
    task='dnafoundation-tad';protocol='dnafoundation-tad-attention'
    revision='3f4c81ce066f3c47422a83466b085aac1a6be902'
    code='https://github.com/ChongWuLab/dna_foundation_benchmark/blob/'+revision+'/'
    archive=c.get('data_resources','dnafoundation-data')
    inspection='https://github.com/eric-czech/marin-glm/blob/810f03091d7c45dfe8caa11fbe4398e0649ee29f/data/dnafoundation-artifact-inspections.json#L3691'
    c.source('dnafoundation-tad-inspection','DNA Foundation TAD archive member inspection',
        inspection,kind='inspection',version='810f03091d7c45dfe8caa11fbe4398e0649ee29f',
        path='data/support/research/catalog/dnafoundation-artifact-inspections.json',
        notes='Retained complete archive scan: member paths, byte sizes, sequence/coordinate counts and hashes. Raw archive is not redistributed.')
    data=c.evidence('dnafoundation-tad-release-files','dnafoundation-tad-inspection',
        'files[] entries under data/TAD/; archive revision 1a3a47ef2de823de858a2e26bad510fab513648d',
        'The public 1,110,455,538-byte data_processed.zip contains tad_6kb_sequences.fa and '
        'background_6kb_sequences.fa under data/TAD/: 1500 records each, all 6000 bp. '
        'tad_6kb_intervals.bed and background_6kb_intervals.bed each contain 1500 coordinate records. '
        'The retained whole-archive SHA-256 matches the public HF LFS identity; anonymous archive access returned HTTP 200 on 2026-11-28.',
        basis='data',url=inspection)
    extraction=c.evidence('dnafoundation-tad-extraction-code','dnafoundation-code',
        'job_scripts/tad_ntv2.py: FASTA loading, tokenizer max_length=1000, output_attentions=True, mean over layers/heads/sequences',
        'The supplied runner reads one FASTA group, loads a local NT-v2 checkpoint, requests native attention, '
        'averages layers/heads and then sequences, and saves the mean matrix. '
        'Model/checkpoint, input/output paths and the NT-v2-specific 1000-token limit require adaptation for another model and for the other group.',
        basis='code',url=code+'job_scripts/tad_ntv2.py')
    c.get('tasks',task).update(
        description='Human IMR90 TAD attention diagnostic with released inputs: 1,500 TAD-centered and 1,500 background sequences, each 6,000 bp, plus corresponding BED coordinates. Compare group-averaged attention without fitting a predictor.',
        label_basis='IMR90 insulation-derived TAD cohort versus source-selected genomic background controls.',
        input_description='3,000 human 6,000-bp FASTA records in two groups of 1,500; each group has a matching 1,500-row BED file.',
        output_description='Heatmap of TAD-group mean attention minus background-group mean attention.',
        limitations='Requires accessible native attention matrices. The released analysis has no scalar benchmark score, held-out prediction metric or context-length sweep.')
    for field in ['description','input_description']:
        c.field('tasks',task,field,data)
    c.field('tasks',task,'label_basis','dnafoundation-tad-attention-method')
    c.field('tasks',task,'output_description','dnafoundation-tad-attention-code')

    # Keep the shared benchmark-wide resources for other tasks; expose exact
    # archive scope and script destinations on this task alone.
    d['task_resources']=[r for r in d['task_resources'] if not (
        r['task_id']==task and r['resource_id'] in {'dnafoundation-data','dnafoundation-code'})]
    rid=c.resource('dnafoundation-tad-data','dnafoundation-release','TAD FASTA and BED files in data_processed.zip',
        'dataset','huggingface',archive['url'],data,revision=archive['revision'],
        notes='Public 1.11-GB archive; under data/TAD/: tad_6kb_sequences.fa, background_6kb_sequences.fa, tad_6kb_intervals.bed, background_6kb_intervals.bed. Each file contains 1,500 records; FASTA sequences are 6,000 bp.')
    c.task_resource(task,rid,data)
    rid=c.resource('dnafoundation-tad-extract','dnafoundation-code','TAD attention extraction: tad_ntv2.py',
        'evaluation-code','github',code+'job_scripts/tad_ntv2.py',extraction,revision=revision,
        notes='Loads one FASTA group and saves its mean attention matrix. Set checkpoint, input FASTA and output name for each group.')
    c.task_resource(task,rid,extraction,relation='evaluation-code')
    rid=c.resource('dnafoundation-tad-plot','dnafoundation-code','TAD/background contrast: tad_interpret.py',
        'evaluation-code','github',code+'analysis/tad_interpret.py','dnafoundation-tad-attention-code',revision=revision,
        notes='Subtracts background mean attention from TAD mean attention and plots the difference.')
    c.task_resource(task,rid,'dnafoundation-tad-attention-code',relation='evaluation-code')

    c.get('protocols',protocol).update(
        fitted_component='None; use native attention without fitting a downstream predictor.',
        notes='For a new attention-based model, adapt model loading, tokenization, the NT-v2-specific 1,000-token limit and attention aggregation. Run both FASTA groups with the same model, then plot their mean-attention difference. Models without accessible attention require a different readout; defining a scalar score is additional work.')
    c.field('protocols',protocol,'notes',extraction)
    c.field('protocols',protocol,'notes','dnafoundation-tad-attention-code')
    for r in d['protocol_field_reviews']:
        if r['protocol_id']==protocol and r['field']=='selection':
            r.update(detail='No downstream fitting or tuning step; compare the fixed released TAD/background cohorts using the same model.',evidence_id=extraction)
    for r in d['counts']:
        if r['task_id']==task:
            r.update(evidence_id=data,qualifier='Complete archive scan: 1,500 FASTA records of 6,000 bp; corresponding BED has 1,500 rows. These are input groups, not train/test partitions.')
    for r in d['source_reviews']:
        if r['entity_id'] in {task,protocol}:
            ids=set(json.loads(r['evidence_ids_json']))|{data,extraction}
            r.update(reviewed='2026-11-28',evidence_ids_json=json.dumps(sorted(ids)))
    for r in d['evidence']:
        if r['id'] in {data,extraction}:r['inspected']='2026-11-28'
    c.get('sources','dnafoundation-tad-inspection')['retrieved']='2026-11-28'
    return d
