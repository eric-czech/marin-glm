"""Link existing public assay inputs without claiming original Evo cohort identity."""
import json
from common import Catalogue, ROOT


DNA = {
    'evo-dms-blat-firnberg': ['BLAT_ECOLX_Firnberg_2014'],
    'evo-dms-blat-jacquier': ['BLAT_ECOLX_Jacquier_2013'],
    'evo-dms-ccdb': ['CCDB_ECOLI_Adkar_2012'],
    'evo-dms-if1': ['IF1_ECOLI_Kelsic_2016'],
    'evo-dms-rnc': ['RNC_ECOLI_Weeks_2023'],
    'evo-dms-cbs': ['CBS_HUMAN_Sun_2020'],
    'evo-dms-p53-kotler': ['P53_HUMAN_Kotler_2018'],
    'evo-dms-brca1-dms': ['BRCA1_HUMAN_Findlay_2018'],
    # The original task maps prokaryotic proteins. Do not project human, mouse,
    # chicken or viral domains in the same archive onto this association.
    'evo-dms-thermostability': ['BCHB_CHLTE_Tsuboyama_2023_2KRU', 'PSAE_PICP2_Tsuboyama_2023_1PSE'],
    'evo-viral-starr-rbd': ['SPIKE_SARS2_Starr_2020_binding'],
    'rnagym-tat-hv1br-fernandes-2016': ['TAT_HV1BR_Fernandes_2016'],
    'rnagym-c6knh7-9infa-lee-2018': ['C6KNH7_9INFA_Lee_2018'],
    'rnagym-capsd-aav2s-sinai-2021': ['CAPSD_AAV2S_Sinai_2021'],
    'rnagym-r1ab-sars2-flynn-2022': ['R1AB_SARS2_Flynn_2022'],
    'rnagym-polg-den26-suphatrakul-2023': ['POLG_DEN26_Suphatrakul_2023'],
    'rnagym-rdrp-i33a0-li-2023': ['RDRP_I33A0_Li_2023'],
}
RNA = {
    'evo-ncrna-kobori': ['Kobori_2015_ribozyme_tw', 'Kobori_2015_ribozyme_j12', 'Kobori_2015_ribozyme_p4'],
    'evo-ncrna-andreasson': ['Andreasson_2020_ribozyme'],
    'evo-ncrna-domingo': ['Domingo_2018_tRNA'],
    'evo-ncrna-guy': ['Guy_2014_tRNA'],
    'evo-ncrna-pitt': ['Pitt_2010_ribozyme'],
}


def populate(d):
    c = Catalogue(d)
    review = json.loads((ROOT/'data/support/research/catalog/evo-public-release-inspections.json').read_text())
    predictions = {r['member'].split('/')[-1][:-4]: r for r in
        json.loads((ROOT/'data/support/research/catalog/rnagym-evo2-prediction-inspections.json').read_text())}
    archive = 'https://marks.hms.harvard.edu/rnagym/fitness_prediction/model_predictions.zip'

    def variant(task, suffix, name, ev, notes, revision=None):
        vid = task+'-public-'+suffix
        c.put('variants', dict(id=vid, task_id=task, name=name, evidence_id=ev,
            context='Public input/label variant; original-paper cohort identity is tracked separately.',
            input_length=None, dataset_revision=revision, target_count=1,
            target_unit='source phenotype', notes=notes))
        return vid

    for task, members in {**DNA, **RNA}.items():
        sid = 'public-inputs-'+task
        c.source(sid, 'RNAGym released nucleotide assay inputs: '+task,
            archive, kind='dataset', version='Archive members inspected 2026-11-26; nucleotide checks 2026-11-28',
            notes='Independent benchmark processing of the cited experiment; not the original Evo retained-row manifest.')
        n = sum(predictions[m]['rows'] for m in members)
        locator = '; '.join('model_predictions/evo2/'+m+'.csv' for m in members)
        statement = (f'These released CSV members contain {n:,} rows with sequence and DMS_score columns, '
            'in addition to precomputed Evo 2 scores. Inputs and measured labels can be used with a new model. '
            'The source assay matches this task, but RNAGym processing and counts need not match original Evo filtering. '
            'Nucleotide sequences must be used; ProteinGym amino-acid tables alone are not a nucleotide release.')
        ev = c.evidence(sid+'-inspection', sid, locator, statement, basis='data')
        notes = statement
        if task == 'evo-dms-thermostability':
            notes += ' Scope is limited to the two named bacterial domains, not the full multiprotein experiment.'
        vid = variant(task, 'rnagym', 'RNAGym released nucleotide inputs', ev, notes)
        rid = c.resource(sid+'-resource', sid, 'RNAGym nucleotide CSVs: '+', '.join(members),
            'dataset', 'other', archive, ev,
            notes=locator+'; sequence = nucleotide input; DMS_score = assay label. Archive member hashes and counts are retained in data/support/research/catalog/rnagym-evo2-prediction-inspections.json.')
        c.task_resource(task, rid, ev, variant=vid, note=notes)
        c.count(task, n, 'released nucleotide rows', ev, variant=vid, method='measured', qualifier=notes)

    rev = 'f54962e82690a311c271c623c12cd22ffdd6a0a6'
    for task, row in zip(['evo1-expression-hossain','evo1-expression-urtecho','evo1-expression-yu'], review['promoter_csvs']):
        url = row['url'].replace('raw.githubusercontent.com/','github.com/').replace('/'+rev+'/', '/blob/'+rev+'/')
        sid = 'public-inputs-'+task
        c.source(sid, 'Released source-study promoter sequences and expression', url,
            kind='dataset', version=rev)
        note = (f"{row['rows']:,} actual CSV rows; seq is the nucleotide input, observed_logTxTxref is measured expression; "
            'promcalc_Tx is a model prediction and must not be treated as the measured target. '
            'The released processing selects a Promoter Calculator window; do not claim identity with Evo’s cropped input manifest. '
            'PromoterAtlas train/test assignments are a separate protocol from Evo’s source-study holdout.')
        ev = c.evidence(sid+'-inspection', sid, 'CSV headers, every row, nucleotide lengths and SHA-256', note, basis='data')
        vid = variant(task, 'promoter-csv', 'Released processed source-study promoter panel', ev, note, rev)
        rid = c.resource(sid+'-resource', sid, 'Promoter sequences and measured expression ('+str(row['rows'])+' rows)',
            'dataset', 'github', url, ev, revision=rev, notes=note)
        c.task_resource(task, rid, ev, variant=vid, note=note)
        c.count(task, row['rows'], 'released promoter rows', ev, variant=vid, method='measured', qualifier=note)

    rev = '46da9132740bce30bccd107f02808adf2215e2f0'
    url = 'https://github.com/hsalis/SalisLabCode/blob/'+rev+'/ModelTestSystem/examples/RBS/datasets/Kosuri_PNAS_2013.xls'
    sid = 'public-inputs-evo1-kosuri'
    c.source(sid, 'Kosuri 2013 construct measurements and part sequences', url, kind='dataset', version=rev)
    note = ('The public workbook has 12,656 Constructs rows with RNA and prot measurements and QC flags; '
        '112 Promoters and 111 RBSs rows supply Sequence strings keyed by part identity. '
        'Part identifiers resolve for 12,432 construct rows; 224 rows do not resolve and cannot be used as sequence inputs from these tables. '
        'Among resolved rows, 12,243 have numeric RNA labels and 12,048 have numeric prot labels. '
        'Join the supplied part tables and retain numeric target values; no sequence or phenotype is inferred. '
        'The RNA count agrees with Evo’s reported count but does not establish its exact crop/retention mask.')
    ev = c.evidence(sid+'-inspection', sid, 'Constructs, Promoters and RBSs worksheets; all sheet dimensions and headers', note, basis='data')
    rid = c.resource(sid+'-resource', sid, 'Kosuri construct RNA/protein measurements and promoter/RBS sequences',
        'dataset','github',url,ev,revision=rev,notes=note)
    for task in ['evo1-expression-kosuri','evo1-kosuri-protein']:
        target = 'prot' if task=='evo1-kosuri-protein' else 'RNA'
        n = review['kosuri_workbook']['input_label_validation']['numeric_labels'][target]
        target_note = note+f' Usable scope for this target: {n:,} resolved construct inputs with numeric {target} measurements.'
        vid = variant(task,'source-workbook','Released source-study construct/part tables',ev,target_note,rev)
        c.task_resource(task,rid,ev,variant=vid,note=target_note)
        c.count(task,12656,'released construct rows',ev,variant=vid,method='measured',qualifier=note)
        c.count(task,n,'resolved inputs with numeric '+target,ev,variant=vid,method='measured',qualifier=target_note)

    row = review['vim2_workbook']; url = row['url']; sid = 'public-inputs-vim2-codons'
    c.source(sid,'VIM-2 codon-level experimental fitness and plasmid sequence',url,kind='dataset',version='eLife version 2')
    note = ('SF2D Codon Fitness scores supplies 15,974 data rows, 15,971 with numeric fitness; '
        'index, variant codon, codon position, wt codon and fitness score specify the assayed alleles. '
        'Supplementary file 1 supplies the actual plasmid GenBank sequence, including the inserted G2 codon; '
        'apply the supplied codon allele to that reference. This is a codon-level AMP-128 assay, not the amino-acid aggregate or every antibiotic condition. '
        'The original Evo filtered-row manifest is not released.')
    ev = c.evidence(sid+'-inspection',sid,'SF2D Codon Fitness scores, rows 3–15976; supplementary plasmid GenBank',note,basis='data')
    vid = variant('evo-dms-vim2','codon-amp128','Released VIM-2 codon fitness (AMP 128 µg/mL)',ev,note,'eLife version 2')
    for label,href in [('fitness',url),('reference',row['reference_url'])]:
        rid = c.resource(sid+'-'+label,sid,'VIM-2 '+label,'dataset','other',href,ev,
            revision='eLife version 2',notes=note)
        c.task_resource('evo-dms-vim2',rid,ev,variant=vid,note=note)
    c.count('evo-dms-vim2',15971,'rows with numeric fitness',ev,variant=vid,method='measured',qualifier=note)
    for s in d['sources']:
        if s['id'].startswith('public-inputs-'):s['retrieved']='2026-11-28'
    for e in d['evidence']:
        if e['id'].startswith('public-inputs-'):e['inspected']='2026-11-28'
    return d
