"""Approved policy scope, reproducible authoring and invalid scope rejection."""
import copy
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'scripts/curation'))
from build import load_catalogue
from evaluation_policy import populate

ID={'generator-recovery','carbon-clinvar-coding','deepstarr-dev','deepstarr-hk',
    'mrna-mrl-sample-egfp','mrna-rnahl-human','carbon-niah'}
OD={'traitgym-mendelian','rnagym-li-2016-trna','evo-brca2'}
RETIRED={'policy_collections','policy_task_decisions','policy_tasks','policy_constructions','policy_protocols'}


class EvaluationPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.authoring=json.loads((ROOT/'data/catalogue.json').read_text())
        cls.d=json.loads((ROOT/'data/site-data.json').read_text())
        cls.selections={s['task_id']:s for s in cls.d['policy_selections']}

    def test_exact_approved_set_and_uses(self):
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='ID'},ID)
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='OD'},OD)
        self.assertEqual(len(self.selections),10)
        self.assertTrue(RETIRED.isdisjoint(self.authoring))
        self.assertTrue(RETIRED.isdisjoint(self.d))
        self.assertNotIn('mrna-mrl-sample-designed',self.selections)
        self.assertNotIn('dnafoundation-tad',self.selections)

    def test_task_reuse_does_not_select_other_protocols_or_chemistries(self):
        self.assertEqual(self.selections['traitgym-mendelian']['protocol_id'],'carbon-traitgym-mendelian')
        self.assertEqual(self.selections['evo-brca2']['protocol_id'],'carbon-evo-brca2')
        self.assertEqual(self.selections['carbon-niah']['protocol_id'],'carbon-niah-protocol')
        self.assertEqual(self.selections['rnagym-li-2016-trna']['protocol_id'],'rnagym-li-2016-trna-rnagym')
        egfp=self.selections['mrna-mrl-sample-egfp']
        self.assertEqual(egfp['variant_id'],'mrna-mrl-sample-egfp-native-target-mrl-egfp-unmod')
        self.assertIn('sequence-only',egfp['scope'])
        self.assertIn('Sequence-only',self.selections['mrna-rnahl-human']['scope'])

    def test_brca2_is_od_with_input_preparation_not_another_category(self):
        preparation=[s for s in self.selections.values() if s['requires_preparation']]
        self.assertEqual([s['task_id'] for s in preparation],['evo-brca2'])
        self.assertEqual(preparation[0]['distribution'],'OD')
        self.assertIn('not asserted identical',preparation[0]['scope'])
        for s in self.selections.values():
            self.assertTrue(json.loads(s['evidence_urls_json']))
            self.assertTrue(s['preparation'])

    def test_policy_authoring_is_idempotent_and_does_not_edit_the_catalogue(self):
        reviewed=populate(copy.deepcopy(self.authoring))
        self.assertEqual(reviewed,self.authoring)
        # All edits are policy records and the catalogue review date.
        clean=copy.deepcopy(self.authoring)
        clean['policy_selections']=[]
        rebuilt=populate(clean)
        for table in set(rebuilt)-{'plan_steps','evaluation_policies','policy_selections','metadata'}:
            self.assertEqual(rebuilt[table],self.authoring[table],table)

    def test_builder_rejects_a_protocol_from_another_task_in_the_same_collection(self):
        bad=copy.deepcopy(self.authoring)
        next(s for s in bad['policy_selections'] if s['task_id']=='evo-brca2')['protocol_id']='carbon-traitgym-mendelian'
        with sqlite3.connect(':memory:') as db:
            db.execute('PRAGMA foreign_keys=ON')
            with self.assertRaisesRegex(ValueError,'Policy protocol or variant belongs to another task'):
                load_catalogue(bad,db)


if __name__=='__main__':unittest.main()
