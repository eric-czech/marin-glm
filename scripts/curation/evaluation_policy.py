"""Three published tasks with six disjoint species-specific slices."""
import sys
if __name__ == '__main__':
    sys.path.append(sys.path.pop(0))
import json
from common import ROOT

POLICY='species-evaluation-policy'
PGB='https://huggingface.co/datasets/InstaDeepAI/plant-genomic-benchmark/tree/78ec8156c2ffb3e5475277fdb7eb603294224e53/'
EVO='https://github.com/ArcInstitute/evo2/tree/53f195997257c56c00e5ef8d33a54f5baad143a6/scripts/gene_completion'


def populate(d):
    for table in ['policy_collections','policy_task_decisions','policy_tasks','policy_constructions','policy_protocols']:
        d.pop(table,None)
    step='define-evaluation-policy'
    d['plan_steps']=[dict(id=step,title='Published evaluations',sort_order=1)]
    d['evaluation_policies']=[dict(id=POLICY,step_id=step,reviewed='2026-12-03',
        selection_rule='Each species slice inherits its annotation holdout role. No focal or buffered DNA enters gLM or annotation-head training. ID guides development. Fix the final model and protocol before fitting an isolated published OD readout and opening the OD results.')]
    rows=[]

    def add(tid,eid,pid,vid,taxid,role,title,purpose,scope,preparation,url):
        rows.append(dict(id=f'{tid}-{taxid}',policy_id=POLICY,evaluation_id=eid,task_id=tid,
                         protocol_id=pid,variant_id=vid,species_ncbi_taxid=taxid,distribution=role,
                         title=title,purpose=purpose,scope=scope,preparation=preparation,
                         requires_preparation=int(tid=="pgb-promoter-strength"),sort_order=len(rows)+1,evidence_urls_json=json.dumps([url])))

    for t,role,sp,tag,n in [(4558,'ID','Sorghum','Sb','2,467'),(3702,'OD','Arabidopsis','At','1,686')]:
        add('pgb-promoter-strength','pgb','pgb-promoter-strength-protocol',
            'pgb-promoter-strength-native-promoter-strength-leaf',t,role,
            sp+' · Promoter strength','Adaptation · regress leaf reporter activity. Report Pearson correlation.',
            f'Use only _{tag} inserts in the leaf train, validation and test files ({n} test examples). The assay host is Nicotiana benthamiana. This species-specific readout modifies the published pooled protocol.',
            'Frozen backbone and a fresh readout per slice. Remove train sequences identical to validation or test in either orientation. Fix the fitting rule on ID.',PGB+'promoter_strength')
    for t,role,sp,tag,n,unique in [(4081,'ID','Tomato','s-lycopersicum','1,072','1,048'),(3847,'OD','Soybean','g-max','490','421')]:
        add('pgb-lncrna','pgb','pgb-lncrna-protocol','pgb-lncrna-native-lncrna-'+tag,t,role,
            sp+' · lncRNA classification','Adaptation · discriminate noncoding and coding transcripts. Report MCC.',
            f'Use {tag.replace("-","_")} only, without the published cross-species pooling. Spliced transcripts are a different input from genomic windows. {n} test rows represent {unique} distinct sequences up to reverse complement.',
            'Freeze the backbone. Fit a species-specific head on the train split with the ID-fixed schedule. Report both source-row and unique-sequence scores.',PGB+'lncrna')
    for t,role,sp,targets in [(4932,'ID','Baker’s yeast','PGK1 and ADH2'),(3702,'OD','Arabidopsis','RPS15 and ACT7')]:
        add('evo-gen-completion','evo-original','evo-gen-completion-current',
            'evo-gen-completion-current-release',t,role,
            sp+' · Gene completion','Generation · recover the reference protein from generated DNA.',
            targets+' only. Use the public release’s prefix and eukaryote scorer. Report each gene separately. Two prompts per species give a diagnostic with low statistical power.',
            'No adaptation. Fix sampling and decoding on ID. Pin the released scoring dependencies and disclose their prior exposure.',EVO)
    d['policy_selections']=rows
    updated=next(r for r in d['metadata'] if r['key']=='updated')
    updated['value']=max(updated['value'],'2026-12-03')
    return d


if __name__=='__main__':
    path=ROOT/'data/support/cache/catalogue.json'
    path.write_text(json.dumps(populate(json.loads(path.read_text())),ensure_ascii=False,indent=2)+'\n')
