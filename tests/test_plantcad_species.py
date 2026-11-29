"""Source-resolved PlantCAD origins and protocol-specific release boundaries."""
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
MLM='plantcad2-pretraining-mlm'
LEAF=['plantcad2-ft-cross_species_leaf_on_off_expression',
      'plantcad2-ft-cross_species_leaf_absolute_expression']


class PlantCADSpecies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=json.loads((ROOT/'data/site-data.json').read_text())
        cls.tasks={t['id']:t for t in cls.d['coverage']['tasks']}
        cls.inspection=json.loads((ROOT/'data/plantcad-organism-inspections.json').read_text())

    def test_mlm_species_are_test_members_not_just_pretraining_members(self):
        task=self.tasks[MLM]
        expected={r['Species']:int(r['Test Nucleotides (bp)']) for r in self.inspection['mlm_species']}
        self.assertEqual(len(expected),65)
        self.assertEqual({m['name'] for m in task['mappings']},set(expected))
        self.assertTrue(all(m.get('speciesId') for m in task['mappings']))
        variants={v['id']:v for v in self.d['variants'] if v['task_id']==MLM}
        counts={variants[c['variant_id']]['context']:c['value'] for c in self.d['counts']
                if c['task_id']==MLM and c['variant_id'] in variants and c['split']=='test'}
        self.assertEqual(counts,expected)
        for m in task['mappings']:
            protocols={a['protocol'] for a in m['trainingAssignments']}
            self.assertEqual(protocols,{MLM+'-random',MLM+'-central'})
        central=next(q for q in self.d['protocols'] if q['id']==MLM+'-central')
        self.assertIn('pooled metric',central['notes'])
        self.assertTrue(any(l['entity_id']==MLM+'-central' and l['field']=='historical_partition_identity'
                            for l in self.d['source_limits']))

    def test_plant_lineages_are_not_flattened_into_grasses_or_eudicots(self):
        placements={m['name']:m['clade'] for m in self.tasks[MLM]['mappings']}
        for name in ['Ananas comosus','Asparagus officinalis','Dioscorea alata',
                     'Musa acuminata','Spirodela polyrhiza','Zostera marina']:
            self.assertEqual(placements[name],'monocots-other')
        self.assertEqual(placements['Cinnamomum kanehirae'],'magnoliids')
        self.assertEqual(placements['Nymphaea colorata'],'nymphaeales')
        self.assertEqual(placements['Aquilegia coerulea'],'eudicots')
        self.assertEqual(placements['Zea mays'],'poaceae')

    def test_conservation_input_is_assembly_resolved_pharus(self):
        for suffix in ['non_tis','tis']:
            task=self.tasks['plantcad2-conservation_within_poaceae_'+suffix]
            self.assertEqual([(m['name'],m['speciesId']) for m in task['mappings']],
                             [('Pharus latifolius',38686)])
            self.assertIn('plantcad2-pharus-assembly-identity',task['mappings'][0]['supporting'])
        for t in self.tasks.values():
            if t['id'].startswith(('plantcad2-','genecad-')):
                self.assertTrue(all(m.get('speciesId') for m in t['mappings']),t['id'])

    def test_expression_evaluation_origins_exclude_adaptation_and_validation_taxa(self):
        for tid in LEAF:
            self.assertEqual({m['name'] for m in self.tasks[tid]['mappings']},
                {'Zea mays','Oryza sativa','Solanum lycopersicum'})
            for m in self.tasks[tid]['mappings']:
                expected={tid+'-lora'} if m['name']=='Zea mays' else {tid+'-external-'+
                    ('osa' if m['name']=='Oryza sativa' else 'sly')+'-transfer'}
                self.assertEqual({a['protocol'] for a in m['trainingAssignments']},expected)
                if m['name']!='Zea mays':self.assertNotIn('context-retrieval',m['features'])
        maximum=self.tasks['plantcad2-ft-maximum-expression']
        self.assertEqual({m['name'] for m in maximum['mappings']},{'Zea mays'})
        self.assertTrue(any(p['relation']=='validation-origin' and p['task_id'] in LEAF
                            for p in self.d['task_populations']))

    def test_external_expression_labels_and_policy_do_not_inherit_nam_defaults(self):
        for tid in LEAF:
            for short in ['osa','sly']:
                pid=tid+'-external-'+short+'-transfer'
                p=next(p for p in self.d['protocols'] if p['id']==pid)
                if tid==LEAF[0]:self.assertIn('versus zero',p['notes'])
                else:self.assertIn('log10(TPM+1)',p['notes'])
                self.assertTrue(any(l['entity_id']==pid and l['reason']=='not-released'
                                    for l in self.d['source_limits']))
            decision=next(s for s in self.d['policy_task_decisions']
                          if s['evaluation_id']=='plantcad2-ft' and s['task_id']==tid)
            self.assertEqual(json.loads(decision['rows_json']),['poaceae-sp-4577'])
        maximum='plantcad2-ft-maximum-expression'
        self.assertFalse(next(s for s in self.d['policy_task_decisions'] if s['task_id']==maximum)['eligible'])
        links=[r for r in self.d['task_resources'] if r['task_id']==maximum]
        self.assertFalse(any(r['relation']=='evaluation-data' for r in links))
        self.assertTrue(any(r['relation']=='results' for r in links))

    def test_unidentified_labels_describe_catalogue_resolution(self):
        for view in self.d['coverage']['presentation']['views'].values():
            labels=[r['label'] for r in view['rows']]
            self.assertNotIn('Species not specified',labels)
            self.assertNotIn('Organism not specified',labels)
            self.assertIn('Species not identified',labels)
        self.assertNotIn('angiosperms-unresolved',
            {r['id'] for r in self.d['coverage']['presentation']['views']['clade']['rows']})


if __name__=='__main__':unittest.main()
