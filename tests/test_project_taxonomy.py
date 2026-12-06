"""Keep the project taxonomy and existing atlas joined at species resolution."""
import csv
import gzip
import json
from pathlib import Path
import unittest
from site_payload import payload
from collections import Counter

DATA = Path(__file__).resolve().parents[1] / 'data'


class TestProjectTaxonomy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads((DATA / 'support/site/project-taxonomy.json').read_text())
        cls.atlas = payload("annotation-evidence")['species']
        with gzip.open(DATA / 'support/site/project-species.tsv.gz', 'rt', encoding='utf-8') as f:
            cls.rows = list(csv.DictReader(f, delimiter='\t'))
        cls.species = {int(r['ncbi_taxid']): r for r in cls.rows}

    def test_membership_and_evidence(self):
        d = self.model
        self.assertEqual(len(self.rows), len(self.species))
        self.assertEqual({r['clade_id'] for r in self.rows}, set(d['clades']))
        self.assertGreater(len(self.rows), 50000)
        for u in d['clades'].values():
            self.assertTrue(u['ncbi_include'])
            self.assertFalse(set(u['ncbi_include']) & set(u['ncbi_exclude']))
            for key in u['ncbi_include'] + u['ncbi_exclude']:
                self.assertIn(str(key), d['ncbi_taxa'])
        for row in self.rows:
            self.assertTrue(row['scientific_name'])
            self.assertTrue(int(row['has_annotations']) or int(row['has_evaluations']))

    def test_atlas_join(self):
        self.assertEqual(set(self.species), {int(t) for t in self.atlas})
        for r in self.rows:
            data=self.atlas[r['ncbi_taxid']]
            self.assertEqual(r['clade_id'],data['clade_id'])
            for col,flag in (("has_annotations","annotated"),("has_evaluations","ref"),
                             ("timetree_match","placed")):
                self.assertEqual(int(r[col]), data[flag])

    @unittest.skipUnless((DATA/"support/cache/ncbi/taxa.sqlite").exists(), "Local NCBI taxonomy")
    def test_all_rule_boundaries_and_species(self):
        from annotations.ncbi_taxa import Taxonomy
        tax=Taxonomy(DATA/"support/cache/ncbi/taxa.sqlite")
        clades={k:(set(c["ncbi_include"]), set(c["ncbi_exclude"]))
                for k,c in self.model["clades"].items()}
        # Membership can change only at one of these rule boundaries.
        boundaries=set().union(*(a|b for a,b in clades.values()))
        for t in self.species.keys()|boundaries:
            path=set(tax.lineage(t))
            owners=[c for c,(inc,exc) in clades.items() if path&inc and not path&exc]
            self.assertLessEqual(len(owners),1,(t,owners))
            if t in self.species:
                self.assertEqual(owners,[self.species[t]["clade_id"]],t)

    def test_display_order(self):
        d = self.model
        self.assertEqual(d['representatives'].keys(), d['clades'].keys())
        leads = {}
        eval_ids = {t for t, r in self.species.items()
                    if int(r['has_evaluations'])}
        has_eval = {self.species[t]['clade_id'] for t in eval_ids}
        seen = set()
        sizes = Counter(r["clade_id"] for r in self.rows)
        for unit, picks in d['representatives'].items():
            self.assertGreaterEqual(len(picks),min(10,sizes[unit]))
            self.assertEqual([p['tier'] for p in picks], sorted(p['tier'] for p in picks))
            lead_ids = {p['ncbi_taxid'] for p in picks[:2]}
            if unit in has_eval:
                self.assertTrue(lead_ids & eval_ids, unit)
            parent = d['clades'][unit]['branch']
            for branch in [parent,*d['branches'][parent]['ancestors']]:
                leads.setdefault(branch,set()).update(lead_ids)
            for pick in picks:
                taxid = pick['ncbi_taxid']
                self.assertNotIn(taxid, seen)
                seen.add(taxid)
                self.assertEqual(self.species[taxid]['clade_id'], unit)
                if 'display_ncbi_taxid' in pick:
                    self.assertNotIn(pick['display_ncbi_taxid'], self.species)
        for branch, spec in d['branches'].items():
            for t in spec['leads']:
                root = d['clades'][self.species[t]['clade_id']]['branch']
                self.assertIn(branch,[root,*d['branches'][root]['ancestors']])
        self.assertEqual(d['branches']['monocots']['leads'], [4577, 4530])
        self.assertIn(3702, d['branches']['rosids']['leads'])
