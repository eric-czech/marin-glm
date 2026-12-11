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
from site_payload import payload

ID=OD={'carbon-synonymous','pgb-promoter-strength','evo-gen-completion','botanic1-tis'}
RETIRED={'policy_collections','policy_task_decisions','policy_tasks','policy_constructions','policy_protocols'}


class EvaluationPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.authoring=json.loads((ROOT/'data/support/cache/catalogue.json').read_text())
        cls.d=payload('catalogue')
        cls.selections={s['id']:s for s in cls.d['policy_selections']}

    def test_exact_approved_set_and_uses(self):
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='ID'},ID)
        self.assertEqual({s['task_id'] for s in self.d['policy_selections'] if s['distribution']=='OD'},OD)
        self.assertEqual(len(self.selections),2*len(ID))
        self.assertTrue(RETIRED.isdisjoint(self.authoring))
        self.assertTrue(RETIRED.isdisjoint(self.d))
        self.assertNotIn('mrna-mrl-sample-designed',self.selections)
        self.assertNotIn('dnafoundation-tad',self.selections)

    def test_published_coverage_and_run_list(self):
        import project
        db = project.connect()
        self.addCleanup(db.close)
        coverage = self.d["coverage"]
        plan = project.planning(db, coverage)
        tasks = {t["id"]: t for t in plan["tasks"]}
        self.assertEqual(len(tasks),len(plan["tasks"]))
        # Independent projection of every published task/species. Neither the
        # planned subset nor the derived evidence threshold may suppress a marker.
        selected = {t for t, in db.execute("select ncbi_taxid from holdouts where selected")}
        expected = set()
        notes = project.config(db,"planning_task_notes")
        for task in coverage["tasks"]:
            for m in task["mappings"]:
                t = m.get("speciesId")
                if t not in selected:
                    continue
                sample = notes.get(task["id"], {}).get("testSlices", {}).get(str(t))
                if sample and sample["positive"] + sample["negative"] == 0:
                    continue
                entries = [plan["featureMap"][f] for f in m["features"]]
                explicit = set(notes.get(task["id"],{}).get("confirmed",[]))
                explicit.update(c for e in entries if e["kind"]=="direct" for c in e["classes"])
                expected.update((task["id"],str(t),c) for e in entries for c in e["classes"]
                                if c in explicit or e["kind"] in ("direct","related"))
        self.assertEqual(expected,{(k,t,c) for k,v in tasks.items() for t,classes in v["species"].items() for c in classes})
        for feature in ("silencer", "snrna", "snorna"):
            self.assertEqual(plan["featureMap"][feature]["classes"], [feature])
        for key, note in project.config(db,"planning_task_notes").items():
            if key in tasks and note.get("confirmed"):
                self.assertEqual(tasks[key]["confirmed"],note["confirmed"])
        self.assertEqual(plan["featureMap"]["gene"],plan["featureMap"]["transcript"])
        self.assertEqual(set(plan["featureMap"]["gene"]["classes"]),{"cds","intron","5utr","3utr"})
        for key,labels in {
            "genecad-cds-base":{"cds"},
            "genecad-cds-transcript":{"cds","intron"},
            "genecad-legacy-nucleotide":{"cds","intron"},
            "genecad-full-intron":{"intron"},
            "deepd-maize-routing-utr":{"5utr","3utr"},
            "botanic1-regions":{"cds","intron","5utr","3utr"},
            "ceno-mouse-accessibility":{"enhancer"},
            "rnagym-guy-2014-trna":{"trna"},
            "ntv3-design-plant-enhancer":{"enhancer"},
        }.items():
            for entry in tasks.get(key,{}).get("species",{}).values():
                self.assertEqual(set(entry),labels)
        self.assertNotIn("deepd-maize-routing-cre",tasks)
        self.assertIn("9685",tasks["nt-original-splice_sites_donors"]["testSlices"])
        self.assertEqual("9685" in tasks["nt-original-splice_sites_donors"]["species"],9685 in selected)
        db.execute("DELETE FROM evaluation_selections")
        self.assertEqual(plan["tasks"],project.planning(db,coverage)["tasks"])
        # A newly catalogued task needs no eligibility record.
        extra = dict(id="new-task", mappings=[
            dict(speciesId=10090,features=["translation-start","cds"]),
            dict(speciesId=10090,features=["cds"]),dict(speciesId=4577,features=["intron"])])
        updated = project.planning(db,dict(coverage,tasks=[*coverage["tasks"],extra]))
        self.assertEqual(updated["tasks"][-1]["species"],
                         {"10090":{"cds":["cds","translation-start"]},"4577":{"intron":["intron"]}})

    def test_broad_labels_require_explicit_support(self):
        import project
        db = project.connect()
        self.addCleanup(db.close)
        rules = project.config(db,"evaluation_feature_map")
        for via in ("gene","transcript","exon"):
            self.assertEqual(project.map_features({via},rules,[]),{})
            self.assertEqual(project.map_features({via},rules,["cds"]),{"cds":[via]})
        self.assertEqual(project.map_features({"ncrna","trna"},rules,[]),{"trna":["ncrna","trna"]})
        self.assertEqual(project.map_features({"utr"},rules,["3utr"]),{"3utr":["utr"]})
        self.assertEqual(project.map_features({"regulatory"},rules,[]),{})

    def test_scoped_species_and_sources(self):
        from project_index import check_slices
        atlas=payload("annotation-evidence")
        check_slices(self.d,atlas)
        self.assertTrue(self.selections)
        for s in self.selections.values():
            self.assertTrue(json.loads(s['evidence_urls_json']))
            self.assertTrue(s['scope'] and s['preparation'] and s['variant_id'])
        bad=dict(self.d,policy_selections=[dict(next(iter(self.selections.values())),species_ncbi_taxid=-1)])
        with self.assertRaisesRegex(ValueError,'species role'):
            check_slices(bad,atlas)

    def test_builder_rejects_a_protocol_from_another_task_in_the_same_collection(self):
        bad=copy.deepcopy(self.authoring)
        next(s for s in bad['policy_selections'] if s['task_id']=='pgb-promoter-strength')['protocol_id']='pgb-lncrna-protocol'
        with sqlite3.connect(':memory:') as db:
            db.execute('PRAGMA foreign_keys=ON')
            with self.assertRaisesRegex(ValueError,'Policy protocol or variant belongs to another task'):
                load_catalogue(bad,db)


if __name__=='__main__':unittest.main()
