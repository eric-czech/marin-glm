"""Public microbial selections are target- and protocol-specific."""
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NEW={'genosm-promoter','genosm-gene-class','genosm-amr','bacbench-essential',
     *{'genosm-fitness-'+s for s in ['glucose','arabinose','pyruvate','alanine','ammonium','histidine','cisplatin','perchlorate']},
     *{'genosm-phenotype-'+s for s in ['gram','anaerobe','motile','spores','hemolysis']}}


def selected_tasks(d):
    sources={x['evaluation_id'] for x in d['policy_collections'] if x['selected']}
    decisions={}
    for r in d['policy_task_decisions']:decisions.setdefault(r['evaluation_id'],{})[r['task_id']]=r
    protocols={}
    for r in d['policy_protocols']:protocols.setdefault((r['evaluation_id'],r['task_id']),set()).add(r['protocol_id'])
    selected={x['task_id'] for x in d['policy_tasks']}
    for t in d['coverage']['tasks']:
        for m in t['mappings']:
            for a in m['trainingAssignments']:
                for source in set(a['collections'])&sources:
                    r=decisions.get(source,{}).get(t['id'])
                    if source in decisions and not r:continue
                    if r and (not r['eligible'] or
                        (r['rows_json'] and m['allSpeciesRow'] not in json.loads(r['rows_json'])) or
                        (r['features_json'] and a['component'] not in json.loads(r['features_json']))):continue
                    if (source,t['id']) in protocols and a['protocol'] not in protocols[source,t['id']]:continue
                    selected.add(t['id'])
    return selected


class MicrobialPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=json.loads((ROOT/'data/site-data.json').read_text())
        cls.inspection=json.loads((ROOT/'data/microbial-public-eval-inspections.json').read_text())
        cls.protocols={p['id']:p for p in cls.d['protocols']}

    def test_addition_is_seventeen_distinct_targets(self):
        selected=selected_tasks(self.d)
        self.assertEqual(len(NEW),17)
        self.assertLessEqual(NEW,selected)
        self.assertEqual(len(selected),398)
        self.assertEqual(selected&{t['id'] for t in self.d['tasks'] if t['id'].startswith('genosm-')},NEW-{'bacbench-essential'})
        self.assertFalse(next(s for s in self.d['policy_collections'] if s['evaluation_id']=='genosm-evals')['selected'])

    def test_protocol_allowlists_exclude_genosm_and_unrequested_bacbench_tasks(self):
        bac={r['task_id']:r for r in self.d['policy_task_decisions'] if r['evaluation_id']=='bacbench'}
        self.assertEqual({tid for tid,r in bac.items() if r['eligible']},
                         {'bacbench-essential',*{tid for tid in NEW if tid.startswith('genosm-phenotype-')}})
        for source in ['ipro-mp-evals','prokaryotic-gener-tasks','bacbench']:
            scopes=[r for r in self.d['policy_protocols'] if r['evaluation_id']==source]
            self.assertTrue(scopes)
            self.assertTrue(all(not r['protocol_id'].startswith(('genosm-','loam-')) for r in scopes))

    def test_promoter_files_supply_labels_and_identified_organisms(self):
        files=self.inspection['ipro_files']
        self.assertEqual(len(files),46)
        self.assertEqual(sum(f['rows'] for f in files),321858)
        self.assertTrue(all(set(f['class_counts'])=={'promoter','cds-negative','convergent-negative'} for f in files))
        task=next(t for t in self.d['coverage']['tasks'] if t['id']=='genosm-promoter')
        self.assertEqual(len(task['mappings']),20)
        self.assertTrue(all(m.get('speciesId') for m in task['mappings']))
        self.assertEqual({m['name'] for m in task['mappings'] if m['clade']=='campylobacterota'},
                         {'Campylobacter jejuni','Helicobacter pylori'})
        self.assertIn('Haloferax volcanii',{m['name'] for m in task['mappings']})

    def test_native_gener_splits_are_fixed_and_validation_is_train_only(self):
        files=self.inspection['gener_files'];self.assertEqual(len(files),20)
        counts={(r['task'],r['split']):r['rows'] for r in files}
        self.assertEqual((counts['genosm-gene-class','train'],counts['genosm-gene-class','test']),(27000,3000))
        self.assertEqual((counts['genosm-amr','train'],counts['genosm-amr','test']),(14538,1600))
        for r in files:
            if r['split']=='test':
                self.assertEqual(r['missing_sequence'],0);self.assertEqual(r['missing_label'],0)
        for p in self.protocols.values():
            if p['id'].startswith('public-gener-'):
                self.assertIn('Keep released HF test fixed',p['split_rule'])
                self.assertIn('all other train rows',p['split_rule'])

    def test_public_gideon_labels_match_reported_target_counts(self):
        ph=self.inspection['phenotypes'];self.assertEqual(ph['rows'],24462);self.assertEqual(ph['union_genomes'],1175)
        expected={'gram':(550,602),'anaerobe':(322,789),'motile':(292,746),'spores':(95,1074),'hemolysis':(52,631)}
        for target,(pos,neg) in expected.items():
            record=ph['traits'][target]
            counts=record['class_counts'];self.assertEqual((counts['+'],counts['-']),(pos,neg))
            self.assertEqual(record['dna_genome_matches'],pos+neg)
            self.assertEqual(record['dna_missing_genomes'],[])
            pid='public-bacbench-gideon-'+target
            self.assertIn('genus-grouped',self.protocols[pid]['split_rule'])
        self.assertTrue(self.inspection['phenotype_dna']['files'])
        dna=self.inspection['phenotype_dna']
        self.assertEqual(len(dna['column_scans']),50)
        self.assertEqual(dna['unique_genome_ids'],24462)
        self.assertLess(dna['bytes_read'],4_000_000)

    def test_unreleased_custom_panels_remain_outside_selection(self):
        selected=selected_tasks(self.d)
        self.assertTrue(selected.isdisjoint({'genosm-virulence','genosm-bgc-binary','genosm-bgc-types','genosm-crc',
            *{t['id'] for t in self.d['tasks'] if t['id'].startswith(('genosm-lowdepth-','genosm-sae-'))}}))


if __name__=='__main__':unittest.main()
