"""Shared index, species exclusions and evidence for every displayed species."""
from site_payload import payload,features,shard
import csv
from pathlib import Path
import unittest

DATA = Path(__file__).resolve().parents[1] / 'data'


class AtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = payload("annotation-evidence")
        cls.rec = {s['ncbi_taxid']: s for s in cls.atlas['species'].values()}
        cls.cov = payload("catalogue")['coverage']
        cls.index = cls.cov['projectIndex']

    def test_index_partitions_and_exact_task_contributors(self):
        for key, mapping in [('rows', 'projectRow'), ('taxa', 'taxonRow')]:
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
        self.assertEqual({t for t,s in self.rec.items() if s["ref"]},
                         {m["speciesId"] for task in self.cov["tasks"] for m in task["mappings"] if m.get("speciesId")})
        self.assertTrue(any(e.get('n',0)>20000 and e['cat'] in ('T1','T2','T3') for e in features(10090)['cds']))
        self.assertFalse(any(e['cat'] in ('T1','T2','T3') for e in features(60711)['enhancer'] if e['provider']=='Villar liver atlas'))

    def test_unresolved_records_form_two_contiguous_blocks(self):
        for key in ('rows', 'taxa'):
            rows = self.index[key]
            scopes = [r for r in rows if r.get('lane') == 'Species unspecified']
            others = [r for r in rows if r.get('lane') == 'Other records']
            self.assertIn('viruses-unresolved', [r['id'] for r in scopes])
            self.assertNotIn('ribozyviria-sp-12475', [r['id'] for r in others])
            self.assertEqual(rows[-len(scopes)-len(others):], scopes + others)

    def test_whole_species_reservations(self):
        held = {}
        self.assertEqual(set(self.atlas["decisions"]), {s["taxon_id"] for s in self.rec.values()})
        for u,d in self.atlas['decisions'].items():
            if "reason" in d:
                self.assertTrue(d["reason"])
                continue
            for role in ('ID','OD'):
                t=d[role]
                rec=self.rec[t]
                self.assertEqual((rec['role'],rec['taxon_id'],rec['owner']),(role,u,t))
                self.assertIn(rec['radius'],(5,10) if role=='OD' else (0,5,10))
                self.assertTrue(rec["selected"])
                for q in [t,*rec.get('buffer',[])]:
                    self.assertNotIn(q,held)
                    self.assertEqual((self.rec[q]['owner'],self.rec[q]['role']),(t,role))
                    self.assertTrue(self.rec[q]['placed'])
                    held[q]=(t,role)
        with (DATA/'support/site/species-reservations.tsv').open() as stream:
            manifest=list(csv.DictReader(stream,delimiter='\t'))
        self.assertEqual(len(manifest),len(held))
        for row in manifest:
            t=int(row['ncbi_taxid'])
            self.assertEqual(int(row['selected']),bool(self.rec[t]['selected']))
        self.assertEqual(held,{int(r['ncbi_taxid']):(int(r['focal_ncbi_taxid']),r['role']) for r in manifest})
        self.assertEqual(set(held),{t for t,r in self.rec.items() if r.get('role')})
        for t,s in self.rec.items():
            self.assertTrue(s['ref'] or s['annotated'])
            if not s.get('selected'):continue
            self.assertNotIn(s['nearest'],held)
            self.assertTrue(self.rec[s['nearest']]['annotated'])
            self.assertTrue(self.rec[s['nearest']]['placed'])
            self.assertNotEqual(self.rec[s['peer']]['role'],s['role'])

    def test_every_compact_cell_matches_its_details(self):
        a = self.atlas
        codes = [(e["provider"],e["cat"]) for e in a["symbols"]]
        missing = set(self.rec)
        def check(t,v):
            missing.remove(t)
            s=self.rec[t]
            actual={f:{(v["releases"][e["release"]]["provider"],e["cat"]) for e in items}
                    for f,items in v["features"].items()}
            compact={f:{codes[i] for i in items} for f,items in s["features"].items()}
            self.assertEqual(actual,compact)
            self.assertEqual(s["annotated"],any(k!="T4" for items in actual.values() for p,k in items))
        for t,s in self.rec.items():
            if s.get("selected"): check(t,s["detail"])
        for i in range(len(a["shards"])):
            for t,v in shard(i).items():
                self.assertEqual(int(t)%len(a["shards"]),i)
                check(int(t),v)
        self.assertFalse(missing)
