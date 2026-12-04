"""Structural conditioning, scored positions and released split scope remain distinct."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/curation'))
from rna_structure_review import curate, POLICY_TABLES


class RNAStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=json.loads((ROOT/'data/support/cache/site-data.json').read_text())
        cls.receipt=json.loads((ROOT/'data/support/research/catalog/rna-structure-inspections.json').read_text())

    def test_structural_inputs_populate_both_catalogue_tasks_without_policy_selection(self):
        tasks={t['id']:t for t in self.d['coverage']['tasks']}
        expected={'aido-rna-inverse-folding','beacon-structural-imputation'}
        selected={s['task_id']for s in self.d['policy_selections']}
        self.assertFalse(expected&selected)
        for tid in expected:
            t=tasks[tid]
            self.assertEqual(t['trainingComponents'],['post-rna-structure'])
            self.assertEqual(t['groupedFeatures'],['rna-features'])
            self.assertTrue(all(m['trainingComponents']==['post-rna-structure'] for m in t['mappings']))
        self.assertEqual({m['population']for m in tasks['beacon-structural-imputation']['mappings']},{'human'})
        self.assertEqual({m['population']for m in tasks['aido-rna-inverse-folding']['mappings']},{None})

    def test_imputation_does_not_become_dense_annotation_or_residual_r_squared(self):
        output=next(o for o in self.d['task_outputs']if o['task_id']=='beacon-structural-imputation')
        self.assertEqual(output['category_id'],'output-sampled-positions')
        self.assertEqual(output['position_axis'],'sampled')
        metrics={m['metric_id']:m for m in self.d['protocol_metrics']if m['protocol_id']=='beacon-structural-imputation-finetune'}
        self.assertEqual(set(metrics),{'pearson-squared','mse'})
        self.assertTrue(metrics['pearson-squared']['is_primary'])
        self.assertFalse(metrics['mse']['is_primary'])

    def test_fragments_and_scored_nucleotide_denominators_are_not_conflated(self):
        r=self.receipt['beacon']
        self.assertEqual([r[k]['rows']for k in ['train','val','test']],[14049,1756,3095])
        test=r['test']
        self.assertEqual(test['fragments_without_missing_positions']+test['fragments_with_missing_positions'],test['rows'])
        self.assertEqual((test['fragments_with_missing_positions'],test['fragments_with_all_positions_missing'],test['scored_missing_positions']),(1780,714,123314))
        self.assertTrue(all(r[k]['all_sequence_and_track_lengths_match'] for k in ['train','val','test']))
        self.assertEqual([c['shared_distinct_sequences']for c in r['comparisons']],[7,0,0])

    def test_manifest_disjointness_is_not_reported_as_sequence_cluster_disjointness(self):
        r=self.receipt['aido']
        self.assertEqual([r[k]['rows']for k in ['train','validation','test']],[4025,100,98])
        self.assertEqual(r['train']['rows_at_most_200_nt'],2660)
        self.assertTrue(all(c['shared_distinct_sequences']==c['shared_manifest_indices']==0 for c in r['comparisons']))
        self.assertEqual(next(c for c in r['comparisons']if c['left']=='train' and c['right']=='test')['shared_sequence_cluster_ids_80'],12)
        self.assertEqual(r['unread_coordinate_archive']['bytes'],2019929047)

    def test_public_dataset_and_evaluator_links_are_distinct(self):
        resources={r['id']:r for r in self.d['data_resources']}
        for tid in ['aido-rna-inverse-folding','beacon-structural-imputation']:
            linked=[resources[r['resource_id']]for r in self.d['task_resources']if r['task_id']==tid]
            self.assertTrue(any(r['kind']=='dataset' and r['availability']=='public' for r in linked))
            self.assertTrue(any(r['kind']=='evaluation-code' and r['host']=='github'for r in linked))

    def test_import_is_idempotent_and_cannot_reselect_policy(self):
        d=json.loads((ROOT/'data/support/cache/catalogue.json').read_text())
        reviewed=curate(copy.deepcopy(d))
        self.assertEqual(reviewed,d)
        for table in POLICY_TABLES:self.assertEqual(reviewed[table],d[table])


if __name__=='__main__':unittest.main()
