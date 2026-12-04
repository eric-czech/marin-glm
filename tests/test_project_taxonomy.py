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
        cls.species = {int(r['ncbi_taxid']): r for r in cls.rows}

    def test_membership_and_evidence(self):
        d = self.model
        self.assertEqual(len(self.rows), len(self.species))
        self.assertEqual({r['clade_id'] for r in self.rows}, set(d['clades']))
        self.assertEqual(len(self.rows),51578)
        self.assertEqual(len(d['clades']),87)
        self.assertEqual(len(d['collections']),80)
        self.assertCountEqual([c for g in d['collections'].values() for c in g['clades']],
                              [c for c in d['clades'] if not c.startswith('viral-')])
        for u in d['clades'].values():
            self.assertEqual(bool(u['ncbi_include']), u['branch']!='viruses')
            self.assertFalse(set(u['ncbi_include']) & set(u['ncbi_exclude']))
            for key in u['ncbi_include'] + u['ncbi_exclude']:
                self.assertIn(str(key), d['ncbi_taxa'])
        for row in self.rows:
            self.assertTrue(row['scientific_name'])
            self.assertLessEqual(set(row['evidence']), set('GCNHEPA'))
        self.assertEqual(sum('G' in r['evidence'] for r in self.rows), 51545)
        self.assertEqual(sum('G' in r['evidence'] and bool(set('CEPA') & set(r['evidence']))
                             for r in self.rows), 31994)

    def test_atlas_join(self):
        mapped = [(r['atlas_key'], int(r['ncbi_taxid'])) for r in self.rows if r['atlas_key']]
        self.assertCountEqual([name for name, _ in mapped], [n for n,s in self.atlas.items() if not s.get('screenOnly')])
        self.assertEqual(len(mapped), len({taxid for _, taxid in mapped}))
        for name, taxid in mapped:
            if self.atlas[name].get('ncbi_taxid'):
                self.assertEqual(taxid, int(self.atlas[name]['ncbi_taxid']))

    def test_display_order(self):
        d = self.model
        self.assertEqual(d['representatives'].keys(), d['clades'].keys())
        leads = {}
        eval_ids = {t for t, r in self.species.items()
                    if self.atlas.get(r['atlas_key'], {}).get('ref')}
        has_eval = {self.species[t]['clade_id'] for t in eval_ids}
        seen = set()
        for unit, picks in d['representatives'].items():
            self.assertGreaterEqual(len(picks), {'tree-shrews-colugos':4,'viral-dna':3}.get(unit,5))
            self.assertEqual([p['tier'] for p in picks], [1, 1] + [2] * (len(picks) - 2))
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
            self.assertIn(len(set(spec['leads'])), (0,2))
            self.assertLessEqual(set(spec['leads']), leads[branch])
        self.assertEqual(d['branches']['monocots']['leads'], [4577, 4530])
        self.assertIn(3702, d['branches']['rosids']['leads'])
