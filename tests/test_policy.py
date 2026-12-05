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

ID=OD={'evo-gen-completion','pgb-lncrna','pgb-promoter-strength'}
RETIRED={'policy_collections','policy_task_decisions','policy_tasks','policy_constructions','policy_protocols'}


class EvaluationPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.authoring=json.loads((ROOT/'data/support/cache/catalogue.json').read_text())
        cls.d=json.loads((ROOT/'data/support/cache/site-data.json').read_text())
        cls.selections={s['id']:s for s in cls.d['policy_selections']}

    def test_exact_approved_set_and_uses(self):
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='ID'},ID)
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='OD'},OD)
        self.assertEqual(len(self.selections),6)
        self.assertTrue(RETIRED.isdisjoint(self.authoring))
        self.assertTrue(RETIRED.isdisjoint(self.d))
        self.assertNotIn('mrna-mrl-sample-designed',self.selections)
        self.assertNotIn('dnafoundation-tad',self.selections)

    def test_published_coverage_and_run_list(self):
        import project
        db = project.connect()
        self.addCleanup(db.close)
        plan = project.planning(db)
        groups = {g["members"][0]: g for g in plan["tests"]}
        counts = [(t,k) for k,g in groups.items() if not g.get("reference") for t in g["species"]]
        self.assertEqual((len(counts), len({t for t,k in counts}), len({k for t,k in counts})), (81,28,32))
        self.assertEqual(sum(len(g["species"]) for g in groups.values() if g.get("reference")), 7)
        self.assertEqual(len(groups["pgb-lncrna"]["species"]["4081"]), 2)
        self.assertEqual(len(groups["genecad-cds-base"]["species"]["4577"]), 10)
        self.assertNotIn("rnagym-guy-2014-trna", plan["tasks"])
        self.assertNotIn("7029", groups["nt-original-splice_sites_donors"]["species"])
        self.assertIn("7029", groups["nt-original-splice_sites_acceptors"]["species"])
        db.execute("DELETE FROM evaluation_selections")
        self.assertEqual(plan, project.planning(db))

    def test_scoped_species_and_sources(self):
        from project_index import check_slices
        atlas=json.loads((ROOT/'data/support/cache/annotation-atlas.json').read_text())
        check_slices(self.d,atlas)
        self.assertEqual({(s['species_ncbi_taxid'],s['distribution']) for s in self.selections.values()},
                         {(4558,'ID'),(4932,'ID'),(4081,'ID'),(3702,'OD'),(3847,'OD')})
        for s in self.selections.values():
            self.assertTrue(json.loads(s['evidence_urls_json']))
            self.assertTrue(s['scope'] and s['preparation'] and s['variant_id'])
        bad=dict(self.d,policy_selections=[dict(next(iter(self.selections.values())),species_ncbi_taxid=9606)])
        with self.assertRaisesRegex(ValueError,'species role'):
            check_slices(bad,atlas)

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
        next(s for s in bad['policy_selections'] if s['task_id']=='pgb-promoter-strength')['protocol_id']='pgb-lncrna-protocol'
        with sqlite3.connect(':memory:') as db:
            db.execute('PRAGMA foreign_keys=ON')
            with self.assertRaisesRegex(ValueError,'Policy protocol or variant belongs to another task'):
                load_catalogue(bad,db)


if __name__=='__main__':unittest.main()
