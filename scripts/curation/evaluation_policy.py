"""Promote the reviewed scratch selection to the first Plan step."""
import json
from common import Catalogue, ROOT


def populate(d):
    c=Catalogue(d)
    scratch=ROOT/'research/artifacts/evaluation-policy'
    review=json.loads((scratch/'release-eligibility.json').read_text())
    selection=json.loads((scratch/'selection.json').read_text())
    pid='initial-evaluation-policy'
    c.put('plan_steps',dict(id='define-evaluation-policy',title='Define evaluation policy',sort_order=1))
    c.put('evaluation_policies',dict(id=pid,step_id='define-evaluation-policy',selection_rule=review['rule'],reviewed=review['inspected']))
    for e in d['evaluations']:
        c.put('policy_collections',dict(policy_id=pid,evaluation_id=e['id'],selected=e['id'] in selection['selected_collections'],
            note='Released task/protocol subset; see individual decisions.' if e['id'] in review['collections'] else 'Collection selection; task definitions and source limits remain in Evaluations.'),('policy_id','evaluation_id'))
    for eid,tasks in review['collections'].items():
        for tid,r in tasks.items():
            c.put('policy_task_decisions',dict(policy_id=pid,evaluation_id=eid,task_id=tid,eligible=r['eligible'],note=r['note'],
                rows_json=json.dumps(r['rows']) if r['rows'] is not None else None,
                features_json=json.dumps(r['features']) if r['features'] is not None else None,
                evidence_urls_json=json.dumps(r['evidence'])),('policy_id','evaluation_id','task_id'))
    for tid in selection['selected_tasks']:
        c.put('policy_tasks',dict(policy_id=pid,task_id=tid,note=selection['selected_task_rationale'][tid]),('policy_id','task_id'))
    for r in selection['construction_selections']:
        c.put('policy_constructions',dict(id=r['id'],policy_id=pid,name=r['name'],feature_id=r['feature'],rows_json=json.dumps(r['rows']),note=r['note'],evidence_url=r['evidence']))
    return d
