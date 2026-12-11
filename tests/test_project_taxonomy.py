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
        self.assertEqual({r['taxon_id'] for r in self.rows}, set(d['taxa']))
        self.assertGreater(len(self.rows), 50000)
        for u in d['taxa'].values():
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
            self.assertEqual(r['taxon_id'],data['taxon_id'])
            for col,flag in (("has_annotations","annotated"),("has_evaluations","ref"),
                             ("timetree_match","placed")):
                self.assertEqual(int(r[col]), data[flag])

    def test_taxonomy_metadata_matches_public_hierarchy(self):
        branches = {k: v['label'] for k, v in self.model['branches'].items() if v['division'] == 'animals'}
        self.assertEqual(list(branches.values()), [
            'Primates', 'Mammals', 'Birds', 'Fish', 'Amphibians', 'Reptiles', 'Hexapods',
            'Arthropods', 'Mollusks', 'Other animals',
        ])
        metadata = self.model['metadata']
        nodes = metadata['nodes']
        self.assertEqual(metadata, payload('annotation-evidence')['taxonomy']['metadata'])
        self.assertEqual(metadata['tags']['vertebrates']['scope'], {'include': [7742], 'exclude': []})
        self.assertEqual(metadata['tags']['invertebrates']['scope'], {'include': [33208], 'exclude': [7742]})
        self.assertEqual([nodes[f'branch:{b}']['tags'] for b in branches],
                         [['vertebrates']] * 6 + [['invertebrates']] * 3 + [[]])
        self.assertIn('Caryophyllales', nodes['division:plants']['notes'][0]['description'])
        self.assertEqual(nodes['taxon:ferns-lycophytes']['notes'][0]['type'], 'scope_clarification')
        note = nodes['branch:other-invertebrates']['notes'][0]
        self.assertEqual(note['type'], 'label_exception')
        self.assertEqual(note['statements'], [{
            'relation': 'equals',
            'scope': {
                'include': [33208],
                'exclude': [f'branch:{b}' for b in branches if b != 'other-invertebrates'],
            },
        }])

    def test_plant_branches_and_angiosperm_scope(self):
        branches = {k: v['label'] for k, v in self.model['branches'].items() if v['division'] == 'plants'}
        self.assertEqual(list(branches.items()), [
            ('monocots', 'Monocotyledons'), ('rosids', 'Rosids'), ('asterids', 'Asterids'),
            ('other-eudicots', 'Other eudicots'), ('other-angiosperms', 'Other angiosperms'),
            ('other-plants', 'Other plants'),
        ])
        metadata = self.model['metadata']
        self.assertEqual(metadata['tags']['angiosperm']['scope'], {'include': [3398], 'exclude': []})
        tags = metadata['nodes']
        self.assertEqual([tags.get(f'branch:{b}', {}).get('tags', []) for b in branches],
                         [['angiosperm']] * 5 + [[]])
        taxa = self.model['taxa']
        self.assertEqual(taxa['caryophyllales']['branch'], 'other-eudicots')
        self.assertEqual(taxa['other-eudicots']['branch'], 'other-eudicots')
        self.assertEqual(taxa['other-angiosperms']['branch'], 'other-angiosperms')
        self.assertIn({
            'relation': 'equals',
            'scope': {'include': [33090], 'exclude': [3398]},
            'target': 'branch:other-plants',
        }, tags['division:plants']['notes'][0]['statements'])

    @unittest.skipUnless((DATA/"support/cache/ncbi/taxa.sqlite").exists(), "Local NCBI taxonomy")
    def test_all_rule_boundaries_and_species(self):
        from annotations.ncbi_taxa import Taxonomy
        tax=Taxonomy(DATA/"support/cache/ncbi/taxa.sqlite")
        taxa={k:(set(c["ncbi_include"]), set(c["ncbi_exclude"]))
                for k,c in self.model["taxa"].items()}
        # Membership can change only at one of these rule boundaries.
        boundaries=set().union(*(a|b for a,b in taxa.values()))
        for t in self.species.keys()|boundaries:
            path=set(tax.lineage(t))
            owners=[c for c,(inc,exc) in taxa.items() if path&inc and not path&exc]
            self.assertLessEqual(len(owners),1,(t,owners))
            if t in self.species:
                self.assertEqual(owners,[self.species[t]["taxon_id"]],t)

    def test_display_order(self):
        d = self.model
        self.assertEqual(d['representatives'].keys(), d['taxa'].keys())
        eval_ids = {t for t, r in self.species.items()
                    if int(r['has_evaluations'])}
        has_eval = {self.species[t]['taxon_id'] for t in eval_ids}
        seen = set()
        sizes = Counter(r["taxon_id"] for r in self.rows)
        for unit, picks in d['representatives'].items():
            self.assertGreaterEqual(len(picks),min(10,sizes[unit]))
            self.assertEqual([p['tier'] for p in picks], sorted(p['tier'] for p in picks))
            lead_ids = {p['ncbi_taxid'] for p in picks[:2]}
            if unit in has_eval:
                self.assertTrue(lead_ids & eval_ids, unit)
            for pick in picks:
                taxid = pick['ncbi_taxid']
                self.assertNotIn(taxid, seen)
                seen.add(taxid)
                self.assertEqual(self.species[taxid]['taxon_id'], unit)
                if 'display_ncbi_taxid' in pick:
                    self.assertNotIn(pick['display_ncbi_taxid'], self.species)
