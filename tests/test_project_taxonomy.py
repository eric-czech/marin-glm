"""Keep the project taxonomy and existing atlas joined at species resolution."""
import csv
import gzip
import json
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'


class TestProjectTaxonomy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads((DATA / 'support/site/project-taxonomy.json').read_text())
        cls.atlas = json.loads((DATA / 'support/cache/annotation-atlas.json').read_text())['species']
        with gzip.open(DATA / 'support/site/project-species.tsv.gz', 'rt', encoding='utf-8') as f:
            cls.rows = list(csv.DictReader(f, delimiter='\t'))
        cls.species = {int(r['taxid']): r for r in cls.rows}

    def test_membership_and_evidence(self):
        d = self.model
        self.assertEqual(len(self.rows), len(self.species))
        self.assertEqual({r['unit'] for r in self.rows}, set(d['units']))
        for field in ('branch', 'group'):
            keys = 'branches' if field == 'branch' else 'groups'
            self.assertEqual({u[field] for u in d['units'].values()}, set(d[keys]))
        for u in d['units'].values():
            self.assertTrue(u['include'])
            self.assertFalse(set(u['include']) & set(u['exclude']))
            for key in u['include'] + u['exclude']:
                self.assertIn(str(key), d['anchors'])
        for row in self.rows:
            self.assertTrue(row['scientific_name'])
            self.assertLessEqual(set(row['evidence']), set('GCNHEPA'))
        self.assertEqual(sum('G' in r['evidence'] for r in self.rows), 51545)
        self.assertEqual(sum('G' in r['evidence'] and bool(set('CEPA') & set(r['evidence']))
                             for r in self.rows), 31994)

    def test_atlas_join(self):
        mapped = [(r['atlas_key'], int(r['taxid'])) for r in self.rows if r['atlas_key']]
        for v in self.model['viralReferences']:
            self.assertNotIn(v['taxid'], self.species)
            self.assertTrue(self.atlas[v['atlasKey']]['ref'])
            mapped.append((v['atlasKey'], v['taxid']))
        self.assertCountEqual([name for name, _ in mapped], self.atlas.keys())
        self.assertEqual(len(mapped), len({taxid for _, taxid in mapped}))
        for name, taxid in mapped:
            if self.atlas[name].get('tax'):
                self.assertEqual(taxid, int(self.atlas[name]['tax']))

    def test_display_order(self):
        d = self.model
        self.assertEqual(d['representatives'].keys(), d['units'].keys())
        leads = {}
        eval_ids = {t for t, r in self.species.items()
                    if self.atlas.get(r['atlas_key'], {}).get('ref')}
        has_eval = {self.species[t]['unit'] for t in eval_ids}
        seen = set()
        for unit, picks in d['representatives'].items():
            self.assertGreaterEqual(len(picks), 4 if unit == 'tree-shrews-colugos' else 5)
            self.assertEqual([p['tier'] for p in picks], [1, 1] + [2] * (len(picks) - 2))
            lead_ids = {p['taxid'] for p in picks[:2]}
            if unit in has_eval:
                self.assertTrue(lead_ids & eval_ids, unit)
            leads.setdefault(d['units'][unit]['branch'], set()).update(lead_ids)
            for pick in picks:
                taxid = pick['taxid']
                self.assertNotIn(taxid, seen)
                seen.add(taxid)
                self.assertEqual(self.species[taxid]['unit'], unit)
                if 'displayTaxid' in pick:
                    self.assertNotIn(pick['displayTaxid'], self.species)
        for branch, spec in d['branches'].items():
            self.assertEqual(len(set(spec['leads'])), 2)
            self.assertLessEqual(set(spec['leads']), leads[branch])
        self.assertEqual(d['branches']['monocots']['leads'], [4577, 4530])
        self.assertIn(3702, d['branches']['rosids']['leads'])
