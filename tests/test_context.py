"""Protocol and population boundaries of the retrieval/context classification."""
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
FEATURE='context-retrieval'


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/'data/support/cache/site-data.json').read_text())
        cls.tasks={t['id']:t for t in cls.data['coverage']['tasks']}
        cls.protocols={p['id']:p for p in cls.data['protocols']}
        cls.assignments=cls.data['protocol_categories']
        cls.assigned={c['protocol_id'] for c in cls.assignments}

    def test_sequence_diagnostics_move_without_changing_task_identity(self):
        for tid in ['carbon-niah','botanic1-niah','botanic1-pseudo-perplexity',
                    'evo-needle-haystack','ceno-niah']:
            t=self.tasks[tid]
            self.assertEqual(t['features'],[FEATURE])
            self.assertEqual(t['groupedFeatures'],[FEATURE])
            self.assertTrue(all(m['features']==[FEATURE] for m in t['mappings']))
        self.assertIn('carbon-niah-likelihood-diagnostic',self.assigned)

    def test_long_inputs_and_database_retrieval_do_not_qualify(self):
        for pid in ['bgc-retrieval-probe','dgeb-arch_retrieval-protocol',
                    'dnalong-contact-finetune','aido2-clinvar-snv-l2',
                    'deepd-maize-routing-cds-protocol','ntv3-eqtl-mixed-length-protocol']:
            self.assertNotIn(pid,self.assigned)

    def test_shared_biological_tasks_keep_protocol_scope(self):
        self.assertIn('plantcad2-pretraining-mlm-central',self.assigned)
        self.assertNotIn('plantcad2-pretraining-mlm-random',self.assigned)
        for target in ['atac','dnase','cage','rna','histone','tf','gro']:
            tid='ntv3-tracks-'+target
            self.assertIn(tid+'-context-length',self.assigned)
            self.assertNotIn(tid+'-protocol',self.assigned)
            self.assertTrue(set(self.tasks[tid]['groupedFeatures'])-set([FEATURE]))
            self.assertIn(FEATURE,self.tasks[tid]['groupedFeatures'])
            self.assertIn('same scored bases',self.protocols[tid+'-context-length']['model_interface'].lower())

    def test_evo1_context_comparison_does_not_credit_evo2_archaea(self):
        t=self.tasks['evo-deg']
        bac=next(m for m in t['mappings'] if m['population']=='bacteria')
        arc=next(m for m in t['mappings'] if m['population']=='archaea')
        self.assertIn(FEATURE,bac['features'])
        self.assertNotIn(FEATURE,arc['features'])
        self.assertIn('coding-sequence',arc['groupedFeatures'])
        self.assertEqual({c['population_id'] for c in self.assignments if c['protocol_id']=='evo1-evo-deg-score'},{'bacteria'})

    def test_ceno_attention_is_not_a_fitted_boundary_classifier(self):
        t=self.tasks['ceno-tad-attention']
        self.assertEqual(t['output'],'output-diagnostic')
        self.assertEqual(set(t['groupedFeatures']),{'chromatin-organization',FEATURE})
        self.assertEqual({m['population'] for m in t['mappings']},{'human','mouse'})
        self.assertEqual(self.tasks['ceno-tad']['output'],'output-isolated')
        self.assertNotIn(FEATURE,self.tasks['ceno-tad']['features'])
        p=self.protocols['ceno-tad-attention-context']
        self.assertIn('different training-stage checkpoints',p['notes'])
        uses=[u for u in self.data['model_evaluations'] if u['task_id']==t['id']]
        self.assertEqual({(u['model_id'],u['provenance']) for u in uses},
                         {('ceno','original-paper'),('evo2','external-evaluation')})

    def test_ceno_random_dna_origin_is_resolved_without_a_taxonomic_claim(self):
        self.assertEqual({m['population'] for m in self.tasks['ceno-niah']['mappings']},{'synthetic'})

    def test_spliceai_context_architectures_not_genbench_protocol(self):
        self.assertIn('spliceai-sites-context-comparison',self.assigned)
        self.assertIn('spliceai-linc-context-comparison',self.assigned)
        self.assertIn('spliceai-native-length-response-protocol',self.assigned)
        self.assertNotIn('genbench-splice-finetune',self.assigned)
        t=self.tasks['spliceai-sites-coding']
        self.assertIn('splice-elements',t['groupedFeatures'])
        self.assertIn(FEATURE,t['groupedFeatures'])
        self.assertIn('architecture and training differ',self.protocols['spliceai-sites-context-comparison']['notes'])

    def test_every_assignment_has_specific_evidence_and_reviewed_protocol(self):
        evidence={e['id']:e for e in self.data['evidence']}
        reviewed={r['entity_id'] for r in self.data['source_reviews'] if r['entity_table']=='protocols'}
        for c in self.assignments:
            self.assertEqual(c['category_id'],FEATURE)
            self.assertIn(c['protocol_id'],reviewed)
            self.assertTrue(c['rationale'])
            self.assertTrue(evidence[c['evidence_id']]['locator'])
            self.assertTrue(evidence[c['evidence_id']]['url'].startswith('https://'))


if __name__=='__main__':unittest.main()
