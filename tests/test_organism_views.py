"""The three displays retain source resolution and one stable group scaffold."""
import collections
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


class OrganismViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/'data/support/cache/site-data.json').read_text())
        cls.c=cls.data['coverage'];cls.views=cls.c['presentation']['views']
        cls.groups={g['id']:g for g in cls.c['organismViews']['groups']}

    def test_three_views_share_group_scaffold_and_preserve_each_task(self):
        self.assertEqual(self.c['organismViews']['default'],'clade')
        self.assertEqual([v['label'] for v in self.c['organismViews']['views']],['Clade','Model species','Identified organisms'])
        self.assertEqual(len(self.groups),48)
        all_tasks={t['id'] for t in self.c['tasks']}
        for view,x in self.views.items():
            self.assertEqual({self.c['tasks'][i]['id'] for ids in x['rowTasks'].values() for i in ids},all_tasks)
            self.assertTrue(all(x['rowTasks'][r['id']] for r in x['rows']),view)
            self.assertTrue(all('indexDivision' in r and 'indexPath' in r for r in x['rows']))
            order=[r['clade'] for r in x['rows'] if r['clade'] in self.groups]
            order=list(dict.fromkeys(order))
            self.assertEqual(order,list(self.groups),view)
        for g in self.groups:
            self.assertIn(g,{r['id'] for r in self.views['clade']['rows']})

    def test_mammal_partitions_do_not_spread_broad_evidence(self):
        expected={9606:'mammalia-sp-9606',10090:'rodentia',10116:'rodentia',9598:'nonhuman-primates',9544:'nonhuman-primates',9483:'nonhuman-primates'}
        for t in self.c['tasks']:
            for m in t['mappings']:
                if m.get('speciesId') in expected:self.assertEqual(m['clade'],expected[m['speciesId']])
                if m['population']=='mammals':self.assertEqual(m['clade'],'mammalia-unresolved')
        for view in ['species','allSpecies']:
            rows=[r for r in self.views[view]['rows'] if r['clade']=='other-mammals']
            self.assertTrue(rows)
            self.assertTrue(all(r['indexPath'][-1]['label']=='Other mammals' for r in rows))
            self.assertTrue(all(r['indexPath'][-1]['rank']=='Display group' for r in rows))

    def test_resolved_lineages_are_not_left_at_ancestors(self):
        for t in self.c['tasks']:
            for m in t['mappings']:
                tid=m.get('speciesId')
                if tid in {3827,4232,3654,3750,3635,59689,3708,50452}:self.assertEqual(m['clade'],'eudicots')
                if tid in {5888,5911}:self.assertEqual(m['clade'],'ciliophora')
                if tid==5833:self.assertEqual(m['clade'],'apicomplexa')
                if tid==35128:self.assertEqual(m['clade'],'bacillariophyta')
                if m['population']=='angiosperms':self.assertEqual(m['clade'],'angiosperms-unresolved')
        nodes={n['id']:n for n in self.c['presentation']['nodes']}
        self.assertEqual(nodes['bacillariophyta']['parent'],'stramenopiles')
        self.assertEqual(nodes['ciliophora']['parent'],'alveolata')
        self.assertEqual(self.groups['rhodophyta']['division'],['eukaryota','other-euk'])
        self.assertNotIn('plants',self.groups['rhodophyta']['division'])

    def test_remainders_expand_to_exactly_the_identified_organisms(self):
        known=self.views['allSpecies']['rows']
        for r in self.views['species']['rows']:
            if r['kind']!='other':continue
            individuals=[x for x in known if x['clade']==r['clade'] and set(x['populations'])&set(r['populations'])]
            self.assertEqual(set(r['members']),{x['label'] for x in individuals})
            self.assertEqual(set(r['populations']),{p for x in individuals for p in x['populations']})
        # Identified includes operational taxa and subviral targets; it is not
        # described as an exhaustive inventory of formally named species.
        names={r['label'] for r in known}
        self.assertIn('Synechocystis sp. PCC 6803',names)
        self.assertIn('Hepatitis delta virus',names)
        self.assertIn('Tobacco ringspot virus satellite RNA',names)

    def test_policy_protocols_have_resolved_source_scoped_organism_assignments(self):
        known={r['id'] for r in self.views['allSpecies']['rows']}
        for s in self.data['policy_selections']:
            task=next(t for t in self.data['coverage']['tasks'] if t['id']==s['task_id'])
            mappings=[m for m in task['mappings'] if any(a['protocol']==s['protocol_id'] and
                      s['evaluation_id'] in a['collections'] for a in m['trainingAssignments'])]
            self.assertTrue(mappings,s['id'])
            self.assertLessEqual({m['allSpeciesRow'] for m in mappings},known)


if __name__=='__main__':unittest.main()
