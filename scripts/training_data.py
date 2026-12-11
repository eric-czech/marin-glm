"""Compile the normalized, cited curriculum into organism-scoped heatmap data."""
import collections


def export_training(data, tasks):
    stages={s['id']:s for s in data['training_stages']}
    groups={g['id']:g for g in data['training_groups']}
    definitions=[]
    for c in data['training_components']:
        g=groups[c['group_id']];s=stages[g['stage_id']]
        definitions.append(dict(id=c['id'],label=c['label'],definition=c['definition'],
            sampling=c['sampling_note'],group=g['label'],groupId=g['id'],stage=s['id'],stageLabel=s['name'],
            order=(s['sort_order'],g['sort_order'],c['sort_order'])))
    definitions.sort(key=lambda f:f.pop('order'))
    order={f['id']:i for i,f in enumerate(definitions)}
    protocols={p['id']:p for p in data['protocols']}
    collections_by_protocol=collections.defaultdict(list)
    for r in data['protocol_collections']:collections_by_protocol[r['protocol_id']].append(r['evaluation_id'])
    assignments=collections.defaultdict(list)
    for a in data['protocol_training_components']:
        q=protocols[a['protocol_id']]
        assignments[q['task_id']].append(dict(protocol=q['id'],component=a['component_id'],
            population=a['population_id'],rationale=a['rationale'],evidence=a['evidence_id'],
            collections=collections_by_protocol[q['id']]))
    scope={
        'pre-genes':{'gene','cds','exon','intron','splice','splice-junction','transcript','translation-start','translation-stop'},
        'pre-utr':{'utr','utr5','utr3'},
        # A reviewed mature-transcript protocol may perturb only a UTR (Bohn
        # and mRNABench TraitGym). Its biological target stays UTR-specific;
        # the explicit assignment establishes the supplied transcript input.
        'pre-mrna':{'mrna','utr','utr5','utr3'},
        'pre-ncrna':{'ncrna','lncrna','rrna','trna','snrna','snorna','ribozyme','aptamer'},
        'pre-promoters':{'promoter','terminator','polya'},
        'pre-enhancers':{'enhancer','silencer','tfbs'},
        'pre-loci':{'bgc','operon','crispr-array'},
        'pre-repeats':{'repeat'},
        'pre-genome':{'genome','intergenic','prophage','unspecified'},
    }
    for t in tasks:
        for m in t['mappings']:
            selected=[]
            for a in assignments[t['id']]:
                if a['population'] is not None and a['population']!=m['population']:continue
                component=a['component'];fs=set(m['features'])
                if component=='pre-coding' and 'coding-sequence' not in m['groupedFeatures']:continue
                if component in scope and not scope[component]&fs:
                    if not (component=='pre-repeats' and t['id'].startswith('evo1-transposon-')):continue
                selected.append(a)
            if not selected:raise ValueError('Training-data mapping missing: '+t['id']+' / '+str(m['population']))
            m['trainingAssignments']=selected
            m['trainingComponents']=sorted({a['component'] for a in selected},key=order.get)
        t['trainingComponents']=sorted({f for m in t['mappings'] for f in m['trainingComponents']},key=order.get)
    return definitions
