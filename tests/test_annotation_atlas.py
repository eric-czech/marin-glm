"""Shared index, species exclusions and qualified donors across the entire atlas."""
import csv
import json
from collections import Counter
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'


class AtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = json.loads((DATA / 'support/cache/annotation-atlas.json').read_text())
        cls.rec = {s['ncbi_taxid']: s for s in cls.atlas['species'].values()}
        cls.cov = json.loads((DATA / 'support/cache/site-data.json').read_text())['coverage']
        cls.index = cls.cov['projectIndex']

    def test_index_partitions_and_exact_task_contributors(self):
        for key, mapping in [('rows', 'projectRow'), ('clades', 'cladeRow')]:
            rows = {r['id']:set(r['ids']) for r in self.index[key]}
            self.assertCountEqual([i for ids in rows.values() for i in ids],self.rec.keys())
            for task in self.cov['tasks']:
                for m in task['mappings']:
                    ids=rows[m[mapping]]
                    if ids:
                        self.assertIn(m['speciesId'],ids)
                    else:
                        self.assertEqual(m[mapping],m['allSpeciesRow'])
        where = {i:r['id'] for r in self.index['rows'] for i in r['ids']}
        self.assertEqual(where[9913],where[9823])
        self.assertEqual(where[9544],where[9483])
        for t in (9606,10090,4577,4530,3702,3847,4081,562):
            self.assertEqual(where[t],'focus-'+str(t))
        self.assertEqual(sum(bool(s.get('ref')) for s in self.rec.values()),231)
        self.assertTrue(any(e.get('n',0)>20000 and e['cat'] in ('T1','T2','T3') for e in self.rec[10090]['features']['cds']))
        self.assertFalse(any(e['cat'] in ('T1','T2','T3') for e in self.rec[60711]['features']['enhancer'] if e['provider']=='Villar liver atlas'))

    def test_unresolved_records_form_two_contiguous_blocks(self):
        for key in ('rows', 'clades'):
            rows = self.index[key]
            scopes = [r for r in rows if r['lane'] == 'Species unspecified']
            others = [r for r in rows if r['lane'] == 'Other records']
            self.assertIn('viruses-unresolved', [r['id'] for r in scopes])
            self.assertIn('ribozyviria-sp-12475', [r['id'] for r in others])
            self.assertEqual(rows[-len(scopes)-len(others):], scopes + others)

    def test_whole_species_reservations(self):
        held = {}
        self.assertEqual(len(self.atlas['decisions']),85)
        for u,d in self.atlas['decisions'].items():
            for role in ('ID','OD'):
                t=d[role]
                rec=self.rec[t]
                self.assertEqual((rec['role'],rec['clade_id'],rec['owner']),(role,u,t))
                self.assertIn(rec['radius'],(5,10) if role=='OD' else (0,5,10))
                self.assertEqual(rec['active'],rec['near']['Genome'][0]['widened'])
                self.assertTrue(rec['near']['cds'][0]['donor'])
                for q in [t,*rec['buffer']]:
                    self.assertNotIn(q,held)
                    self.assertEqual((self.rec[q]['owner'],self.rec[q]['role']),(t,role))
                    self.assertTrue(self.rec[q]['placed'])
                    held[q]=(t,role)
        with (DATA/'support/site/species-reservations.tsv').open() as stream:
            manifest=list(csv.DictReader(stream,delimiter='\t'))
        self.assertEqual(len(manifest),len(held))
        for row in manifest:
            t=int(row['ncbi_taxid'])
            case=('supplement' if self.rec[t].get('supplement') else 'relative' if held[t][0]!=t else
                  'distance-only' if held[t][1]=='OD' and not self.rec[t]['active'] else 'focal')
            self.assertEqual(row['case'],case)
        self.assertEqual(held,{int(r['ncbi_taxid']):(int(r['focal_ncbi_taxid']),r['role']) for r in manifest})
        self.assertEqual(set(held),{t for t,r in self.rec.items() if r.get('role')})

    def test_feature_and_genome_comparisons(self):
        def native(s,f):
            cats={e['cat'] for e in s['features'].get(f,[])}
            return {m for m in ('T1','T12','T123') if cats & {'T'+c for c in m[1:]}}
        for t,s in self.rec.items():
            for f,links in s.get('near',{}).items():
                self.assertEqual({x['k'] for x in links}, {'Genome'} if f=='Genome' else {'T1','T12','T123'})
                for x in links:
                    self.assertLessEqual(set(x),{'k','before','donor','reference','id','matched','genomeMatched','widened','closer','peers'})
                    for key in ('donor','reference','before'):
                        if key not in x:
                            continue
                        if x[key] not in self.rec:
                            self.assertEqual(f,'Genome')
                            self.assertNotEqual(key,'reference')
                            self.assertIn(str(x[key]),self.atlas['genomeNames'])
                            continue
                        q=self.rec[x[key]]
                        self.assertNotEqual(t,q['ncbi_taxid'])
                        self.assertTrue(q['genome'])
                        if q.get('role'):
                            self.assertEqual(key,'before')
                            self.assertEqual(s['owner'],q['owner'])
                            self.assertNotEqual(q['ncbi_taxid'],q['owner'])
                        if key=='reference':
                            self.assertTrue(q['ref'])
                        if f!='Genome':
                            self.assertIn(x['k'],native(q,f))
                    for k,match in x.get('peers',{}).items():
                        control=self.rec[match['id']]
                        self.assertEqual(control['role'],'ID')
                        self.assertEqual(s['role'],'OD')
                        for row in (control,s):
                            self.assertTrue(any(e.get('t') and e['cat'] in {'T'+n for n in k[1:]} for e in row['features'][f]))
                            self.assertTrue(any(v['k']==x['k'] and v.get('donor') for v in row['near'][f]))
                    if x.get('id'):
                        self.assertEqual(s['role'],'OD')
                        control=self.rec[x['id']]
                        self.assertEqual((control['role'],control['owner']),('ID',control['ncbi_taxid']))
                        self.assertTrue(any(y['k']==x['k'] and y.get('donor') for y in control['near'][f]))
