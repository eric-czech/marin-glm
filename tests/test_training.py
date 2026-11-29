"""Scientific boundaries of the curriculum; not a second classification engine."""
import collections
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class TrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=json.loads((ROOT/'data/site-data.json').read_text())
        cls.q={p['id']:p for p in cls.d['protocols']}
        cls.tasks={t['id']:t for t in cls.d['coverage']['tasks']}
        cls.a=collections.defaultdict(set)
        for a in cls.d['protocol_training_components']:cls.a[a['protocol_id']].add(a['component_id'])

    def test_exact_approved_three_level_hierarchy(self):
        fs=self.d['coverage']['trainingFeatures']
        self.assertEqual(collections.Counter(f['stage'] for f in fs),dict(pretraining=11,midtraining=3,posttraining=8))
        self.assertEqual([f['id'] for f in fs],['pre-coding','pre-genes','pre-utr','pre-mrna','pre-ncrna','pre-promoters','pre-enhancers','pre-chromatin','pre-loci','pre-repeats','pre-genome','mid-gene','mid-genomic','mid-synthetic','post-msa','post-rna-structure','post-expression','post-chromatin','post-splicing','post-cell','post-activity','post-text'])
        labels={f['id']:f['label'] for f in fs}
        self.assertEqual([labels[k] for k in ['pre-coding','pre-utr','pre-mrna','mid-gene','post-rna-structure','post-activity']],
            ['Coding sequences (CDS)','UTR sequences','Mature mRNA','Long genes / transcripts','RNA sequence + structural data','Sequence + design conditions'])
        self.assertTrue(all(f['groupId'] and f['stageLabel'] and f['definition'] and f['sampling'] for f in fs))
        self.assertFalse(any(f['id'].startswith('post-') and 'context length' in f['label'].lower() for f in fs))

    def test_every_protocol_and_population_mapping_has_cited_assignment(self):
        self.assertEqual(set(self.q),set(self.a))
        evidence={e['id'] for e in self.d['evidence']}
        for a in self.d['protocol_training_components']:
            self.assertIn(a['evidence_id'],evidence)
            self.assertEqual(a['attribution'],'curatorial')
            self.assertTrue(a['rationale'])
        for t in self.tasks.values():
            self.assertTrue(t['trainingComponents'],t['id'])
            for m in t['mappings']:
                self.assertTrue(m['trainingAssignments'],(t['id'],m['population']))
                self.assertEqual(set(m['trainingComponents']),{a['component'] for a in m['trainingAssignments']})
                self.assertTrue(all(a['population'] in (None,m['population']) for a in m['trainingAssignments']))

    def test_ceno_p_is_a_distinct_interface_on_existing_tasks(self):
        qs=[q for q in self.q.values() if q['id'].startswith('ceno-p-')]
        self.assertEqual(len(qs),11)
        self.assertEqual({q['task_id'] for q in qs},{'evo-brca1','evo-brca2','gpn-cosmic','traitgym-mendelian','traitgym-complex','gpn-gwas-coding','gpn-rare-arabidopsis','gpn-rare-worm','gpn-rare-fly','gpn-rare-chicken','gpn-rare-mouse'})
        for q in qs:
            self.assertEqual(self.a[q['id']],{'post-msa'})
            self.assertTrue(q['variant_id'])
            self.assertIn('identical homologous rows',q['model_interface'])
            self.assertTrue(any(u['model_id']=='ceno-p' and u['protocol_id']==q['id'] for u in self.d['model_evaluations']))
        self.assertNotIn('post-msa',self.a['ceno-evo-brca1'])
        self.assertEqual(self.a['gpn-clinvar-llr'],{'post-msa'})
        model=next(m for m in self.d['models'] if m['id']=='ceno-p')
        self.assertEqual(model['paper_id'],'ceno')

    def test_standard_glm_probes_and_gene_annotation_remain_pretraining(self):
        ids=[q['id'] for q in self.q.values() if q['task_id'] in {'dart-celltype','mrna-eclip-binding-k562','genecad-cds-chain','ntv3-annotation-gene','botanic1-atac-profile','genosm-phenotype-gram','dnalong-contact'}]
        self.assertTrue(ids)
        for pid in ids:self.assertTrue(all(c.startswith('pre-') for c in self.a[pid]),pid)
        self.assertEqual(self.a['ntv3-tracks-atac-protocol'],{'post-chromatin'})
        self.assertEqual(self.a['spliceai2-bend-opensplice-protocol'],{'post-splicing'})

    def test_utr_reporters_and_isolated_exons_do_not_imply_mature_transcript_coverage(self):
        for name in ['egfp','mcherry','designed','varying']:
            self.assertEqual(self.a['mrna-mrl-sample-'+name+'-protocol'],{'pre-utr'})
        for p in self.q.values():
            if p['task_id'] in {'rnagym-julien-2016-mrna','rnagym-ke-2017-mrna'}:
                self.assertEqual(self.a[p['id']],{'pre-genes'})
        self.assertIn('pre-mrna',self.a['evo-mrna-decay-zero'])
        self.assertIn('pre-mrna',self.a['mrna-rnahl-human-protocol'])
        self.assertNotIn('pre-mrna',self.a['genecad-legacy-transcript-frozen'])
        self.assertIn('pre-utr',self.a['genecad-legacy-transcript-frozen'])

    def test_utr_variant_targets_retain_their_supplied_transcript_context(self):
        for tid in ['mrna-utr-variants-bohn-utr5','mrna-utr-variants-bohn-utr3',
                    'mrna-vep-traitgym-complex','mrna-vep-traitgym-mendelian']:
            self.assertEqual(self.a[tid+'-protocol'],{'pre-utr','pre-mrna'})
        # Genomic-window TraitGym use is a distinct input protocol.
        self.assertIn('pre-utr',self.a['traitgym-complex-zero'])
        self.assertNotIn('pre-mrna',self.a['traitgym-complex-zero'])
        inspection=json.loads((ROOT/'data/rna-column-inspections.json').read_text())
        self.assertEqual(sum(f['rows'] for f in inspection['files']),4558)
        for f in inspection['files']:
            for k in ['cds_length_matches','splice_length_matches','has_cds_annotation',
                      'has_splice_annotation','has_transcript_id']:
                self.assertEqual(f[k],f['rows'])

    def test_rna_column_review_is_idempotent_and_preserves_policy_and_source_scopes(self):
        import copy
        import sys
        sys.path.insert(0,str(ROOT/'scripts/curation'))
        from rna_column_review import curate, POLICY_TABLES
        d=json.loads((ROOT/'data/catalogue.json').read_text())
        reviewed=curate(copy.deepcopy(d))
        self.assertEqual(reviewed,d)
        for table in [*POLICY_TABLES,'protocol_collections','coverage_mappings']:
            self.assertEqual(reviewed[table],d[table])

    def test_context_is_not_duplicated_as_posttraining_retrieval(self):
        self.assertEqual(self.a['carbon-niah-protocol'],{'mid-synthetic'})
        self.assertEqual(self.a['ceno-tad-attention-context'],{'mid-genomic'})
        self.assertEqual(self.a['ceno-tad-protocol'],{'pre-chromatin'})
        self.assertEqual(self.a['ntv3-tracks-rna-context-length'],{'post-expression'})
        self.assertEqual(self.a['ntv3-tracks-rna-protocol'],{'post-expression'})
        arc=next(m for m in self.tasks['evo-deg']['mappings'] if m['population']=='archaea')
        self.assertNotIn('mid-gene',arc['trainingComponents'])
        self.assertIn('pre-coding',arc['trainingComponents'])

    def test_generation_is_classified_by_training_condition_not_output_alone(self):
        for tid in ['generator-family-p450','evo-gen-completion','evo-gen-human-guidance','evo1-crispr-loci']:
            self.assertTrue(all(c.startswith('pre-') for c in self.tasks[tid]['trainingComponents']),tid)
        for tid in ['ntv3-design-fly','ntv3-design-plant-promoter','deepd-maize-promoter','ceno-enhancer-design']:
            self.assertEqual(self.tasks[tid]['trainingComponents'],['post-activity'])
        self.assertEqual(self.tasks['carbonx-coding']['trainingComponents'],['post-text'])

    def test_policy_scopes_are_translated_without_reselecting_ceno(self):
        selected={r['evaluation_id'] for r in self.d['policy_collections'] if r['selected']}
        self.assertNotIn('ceno-evals',selected)
        for pid in self.q:
            if pid.startswith('ceno-p-'):
                self.assertEqual({r['evaluation_id'] for r in self.d['protocol_collections'] if r['protocol_id']==pid},{'ceno-evals'})
        c=self.d['policy_constructions']
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]['feature_id'],'mid-genomic')
        self.assertIn('mouse',c[0]['note'])

    def test_borzoi_release_selection_does_not_leak_into_native_one_bp_arm(self):
        public=[p for p in self.d['policy_protocols'] if p['evaluation_id']=='ntv3-evals']
        self.assertEqual(len(public),7)
        self.assertTrue(all(p['protocol_id'].endswith('-matched-32bp') for p in public))
        self.assertTrue(all(p['evaluation_id']=='ntv3-evals' for p in public))
        self.assertEqual(self.a['ntv3-borzoi-rna-native-1bp'],{'post-expression'})
        self.assertTrue(all(c.startswith('pre-') for c in self.a['ntv3-borzoi-rna-matched-32bp']))


if __name__=='__main__':unittest.main()
