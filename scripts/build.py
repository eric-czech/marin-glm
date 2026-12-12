"""Build the self-contained site offline from the reviewed project snapshot."""
from pathlib import Path
import json
import re
import sqlite3
from markdown_it import MarkdownIt
from coverage_data import export_coverage
from project_index import build_index, check_genomic_coverage, check_slices
from architecture_code import render_architecture
from evo_coverage_report import build_evo_report
from fge_report import render_fge_report
from site_copy import revise_catalogue_copy

ROOT=Path(__file__).resolve().parents[1]
INSERT_ORDER=['metadata','sources','papers','evidence','models','model_properties','model_summaries','populations','categories','metrics',
              'evaluations','tasks','task_outputs','task_feature_scopes','variants','assay_tracks','task_tracks','evaluation_tasks','task_populations','task_categories',
              'protocols','protocol_categories','protocol_field_reviews','protocol_metrics','counts','model_evaluations','model_collection_evaluations','findings',
              'source_reviews','source_limits','data_resources','task_resources','evaluation_resources','task_redirects',
              'project_reviews','projects','project_summaries','project_review_papers','project_review_evaluations','project_adoptions','field_evidence',
              'coverage_nodes','coverage_rows','coverage_mappings','coverage_notes','coverage_settings',
              'split_strategies','split_protocol_strategies','split_designs','split_design_evaluations',
              'split_design_protocols','split_design_strategies','split_design_evidence',
              'split_synthesis_sections','split_synthesis_paragraphs','split_synthesis_evidence','split_synthesis_summary_evidence','split_audits','split_audit_tasks',
              'split_partitions','split_comparisons','split_audit_files','split_examples',
              'plan_steps','evaluation_policies',
              'training_stages','training_groups','training_components','protocol_collections','protocol_training_components','policy_selections']

def load_catalogue(data, db):
    """Insert and validate an authoring document in a supplied SQLite connection."""
    db.row_factory=sqlite3.Row
    db.executescript((ROOT/'scripts/catalog_validation.sql').read_text())
    with db:
        for table in INSERT_ORDER:
            for row in data.get(table,[]):
                columns=list(row)
                db.execute(f'INSERT INTO {table} ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})',[row[k] for k in columns])
    assert not db.execute('PRAGMA foreign_key_check').fetchall()
    bad=db.execute('''SELECT c.id FROM protocol_categories c JOIN categories k ON k.id=c.category_id
      WHERE k.dimension!='region' OR (c.population_id IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM coverage_mappings m JOIN protocols p ON p.task_id=m.task_id
         WHERE p.id=c.protocol_id AND m.population_id=c.population_id))''').fetchall()
    if bad:raise ValueError(f'Invalid protocol feature or population scope: {[r[0] for r in bad]}')
    if data.get('training_components'):
        bad=db.execute('''SELECT p.id FROM protocols p LEFT JOIN protocol_training_components a
          ON a.protocol_id=p.id WHERE a.id IS NULL''').fetchall()
        if bad:raise ValueError('Protocol training-data assignment missing: '+str([r[0] for r in bad]))
        bad=db.execute('''SELECT a.id FROM protocol_training_components a JOIN protocols p ON p.id=a.protocol_id
          WHERE a.population_id IS NOT NULL AND NOT EXISTS
          (SELECT 1 FROM coverage_mappings m WHERE m.task_id=p.task_id AND m.population_id=a.population_id)''').fetchall()
        if bad:raise ValueError('Training-data population outside task: '+str([r[0] for r in bad]))
        bad=db.execute('''SELECT l.protocol_id FROM protocol_collections l JOIN protocols p ON p.id=l.protocol_id
          WHERE NOT EXISTS (SELECT 1 FROM evaluation_tasks t WHERE t.task_id=p.task_id AND t.evaluation_id=l.evaluation_id)''').fetchall()
        if bad:raise ValueError('Protocol collection outside task membership: '+str([r[0] for r in bad]))
        if db.execute('SELECT COUNT(*) FROM training_components').fetchone()[0]!=22:
            raise ValueError('The reviewed training-data hierarchy has twenty-two columns')
        bad=db.execute('''SELECT s.id FROM policy_selections s JOIN protocols p ON p.id=s.protocol_id
          LEFT JOIN variants v ON v.id=s.variant_id
          WHERE p.task_id!=s.task_id OR (v.id IS NOT NULL AND v.task_id!=s.task_id)''').fetchall()
        if bad:raise ValueError('Policy protocol or variant belongs to another task: '+str([r[0] for r in bad]))
        for s in db.execute('SELECT * FROM policy_selections'):
            if not json.loads(s['evidence_urls_json']):raise ValueError('Policy selection lacks sources: '+s['id'])
            if not db.execute('SELECT 1 FROM protocol_training_components WHERE protocol_id=?',(s['protocol_id'],)).fetchone():
                raise ValueError('Policy protocol lacks matrix assignments: '+s['id'])
    # A publication can omit data; the catalogue cannot omit its review. Source
    # limits are explicit records, never a queue of unfinished catalogue tasks.
    for table in ['tasks','evaluations','models','papers','protocols']:
        bad=db.execute(f'''SELECT a.id FROM {table} a LEFT JOIN source_reviews r
          ON r.entity_table=? AND r.entity_id=a.id WHERE r.id IS NULL''',(table,)).fetchall()
        if bad:raise ValueError(f'{table}: completed source review missing: {[r[0] for r in bad]}')
    bad=db.execute("SELECT id FROM tasks WHERE status NOT IN ('artifact-audited','paper-audited','source-limited')").fetchall()
    if bad:raise ValueError(f'Unfinished task status: {[r[0] for r in bad]}')
    for field in ('requires_embeddings','fitted_component','selection'):
        bad=db.execute(f'''SELECT p.id FROM protocols p LEFT JOIN protocol_field_reviews r
          ON r.protocol_id=p.id AND r.field=? WHERE p.{field} IS NULL AND r.protocol_id IS NULL''',(field,)).fetchall()
        if bad:raise ValueError(f'Protocol field interpretation missing ({field}): {[r[0] for r in bad]}')
    bad=db.execute("SELECT id FROM model_properties WHERE status IN ('unresolved','pending','incomplete')").fetchall()
    if bad:raise ValueError(f'Unfinished model property: {[r[0] for r in bad]}')
    bad=db.execute("SELECT id FROM source_limits WHERE reason='not-retrieved'").fetchall()
    if bad:raise ValueError(f'Unfinished source retrieval: {[r[0] for r in bad]}')
    bad=db.execute("SELECT id FROM data_resources WHERE availability='not-retrieved'").fetchall()
    if bad:raise ValueError(f'Unreviewed data resource availability: {[r[0] for r in bad]}')
    bad=db.execute("SELECT id FROM tasks WHERE output_description='Target prediction'").fetchall()
    if bad:raise ValueError(f'Placeholder task output: {[r[0] for r in bad]}')
    bad=db.execute('''SELECT t.id FROM tasks t LEFT JOIN source_limits l
      ON l.entity_table='tasks' AND l.entity_id=t.id
      WHERE t.status='source-limited' GROUP BY t.id HAVING COUNT(l.id)=0''').fetchall()
    if bad:raise ValueError(f'Source-limited task without specific limits: {[r[0] for r in bad]}')
    bad=db.execute('''SELECT e.id FROM evaluations e LEFT JOIN evaluation_tasks t
      ON t.evaluation_id=e.id GROUP BY e.id HAVING COUNT(t.task_id)=0''').fetchall()
    if bad:raise ValueError(f'Collection without decomposed tasks: {[r[0] for r in bad]}')
    bad=db.execute("SELECT c.id FROM counts c JOIN evidence e ON e.id=c.evidence_id WHERE c.method='measured' AND e.basis!='data'").fetchall()
    if bad:raise ValueError(f'Measured count without data inspection: {[r[0] for r in bad]}')
    if db.execute("SELECT 1 FROM coverage_notes WHERE kind='known'").fetchone():
        raise ValueError('Reported evaluation claim still lacks a mapped task')
    bad=db.execute('''SELECT t.id FROM tasks t LEFT JOIN task_outputs o ON o.task_id=t.id
      WHERE o.id IS NULL''').fetchall()
    if bad:raise ValueError(f'Task output review missing: {bad}')
    bad=db.execute('''SELECT o.id FROM task_outputs o JOIN categories c ON c.id=o.category_id
      WHERE c.dimension!='output' ''').fetchall()
    if bad:raise ValueError(f'Wrong output category dimension: {bad}')
    bad=db.execute('''SELECT o.task_id FROM task_outputs o LEFT JOIN task_categories tc
      ON tc.task_id=o.task_id AND tc.category_id=o.category_id
      WHERE tc.task_id IS NULL
      UNION SELECT tc.task_id FROM task_categories tc JOIN categories c ON c.id=tc.category_id
      JOIN task_outputs o ON o.task_id=tc.task_id WHERE c.dimension='output' AND tc.category_id!=o.category_id''').fetchall()
    if bad:raise ValueError(f'Inconsistent output classification: {bad}')
    bad=db.execute('''SELECT tc.task_id FROM task_categories tc LEFT JOIN task_feature_scopes s
      ON s.task_id=tc.task_id AND s.feature_id='cds'
      WHERE tc.category_id='cds' AND s.id IS NULL''').fetchall()
    if bad:raise ValueError(f'CDS scope review missing: {bad}')
    for table in ('populations','coverage_nodes'):
        parents=dict(db.execute('SELECT id,parent_id FROM '+table))
        for key in parents:
            seen=set();current=key
            while current:
                if current in seen:raise ValueError(f'{table} ancestry cycle: {key}')
                seen.add(current);current=parents[current]
    # Project status requires dedicated purpose and two independent user groups.
    bad=db.execute("""SELECT p.id FROM project_summary p JOIN project_reviews r ON r.id=p.review_id
      WHERE r.decision!='qualified' OR r.dedicated!=1 OR p.independent_groups<2""").fetchall()
    if bad:raise ValueError(f'Project inclusion rule not met: {bad}')
    bad=db.execute("""SELECT r.id FROM project_reviews r LEFT JOIN projects p ON p.review_id=r.id
      WHERE r.decision='qualified' AND p.id IS NULL""").fetchall()
    if bad:raise ValueError(f'Qualified review missing project: {bad}')
    # A variant/protocol count cannot silently belong to a different task.
    for table,column in [('counts','protocol_id'),('counts','variant_id'),('protocols','variant_id'),('model_evaluations','protocol_id'),('task_resources','variant_id'),('task_tracks','variant_id')]:
        target='protocols' if column=='protocol_id' else 'variants'
        bad=db.execute(f'SELECT a.task_id FROM {table} a JOIN {target} b ON a.{column}=b.id WHERE a.task_id!=b.task_id').fetchall()
        if bad:raise ValueError(f'{table}.{column} task mismatch: {bad}')
    bad=db.execute('''SELECT r.id FROM task_redirects r JOIN tasks t ON t.id=r.id''').fetchall()
    if bad:raise ValueError(f'Redirect shadows a current task: {[r[0] for r in bad]}')
    for table in ['split_comparisons','split_audit_files']:
        cols=['left_partition_id','right_partition_id'] if table=='split_comparisons' else ['partition_id']
        for col in cols:
            bad=db.execute(f'SELECT a.id FROM {table} a JOIN split_partitions p ON a.{col}=p.id WHERE a.audit_id!=p.audit_id').fetchall()
            if bad:raise ValueError('Cross-audit partition reference: '+table+'.'+col)
    bad=db.execute('''SELECT c.id FROM split_comparisons c
      JOIN split_audits a ON a.id=c.audit_id JOIN evidence e ON e.id=c.evidence_id
      JOIN split_partitions l ON l.id=c.left_partition_id JOIN split_partitions r ON r.id=c.right_partition_id
      WHERE e.basis!='data' OR a.status NOT IN ('measured','metadata-only')
        OR l.id=r.id OR c.left_affected>l.row_count OR c.right_affected>r.row_count
        OR (c.overlap_type='exact-sequence' AND (c.shared_count>l.unique_sequences OR c.shared_count>r.unique_sequences))''').fetchall()
    if bad:raise ValueError('Invalid measured split comparison or denominator: '+str([r[0] for r in bad]))
    bad=db.execute('''SELECT a.id FROM split_audits a LEFT JOIN split_audit_tasks l ON l.audit_id=a.id
      WHERE l.id IS NULL''').fetchall()
    if bad:raise ValueError('Split inspection without linked task: '+str([r[0] for r in bad]))
    bad=db.execute('''SELECT x.id FROM split_examples x JOIN split_comparisons c ON c.id=x.comparison_id
      WHERE c.shared_count=0''').fetchall()
    if bad:raise ValueError('Overlap example attached to a zero comparison: '+str([r[0] for r in bad]))
    for column,target in [('protocol_id','protocols'),('variant_id','variants')]:
        bad=db.execute(f'SELECT a.id FROM split_audit_tasks a JOIN {target} p ON a.{column}=p.id WHERE a.task_id!=p.task_id').fetchall()
        if bad:raise ValueError('Split audit task ownership mismatch: '+column)
    for table in ['split_design_evaluations','split_design_strategies']:
        bad=db.execute(f'''SELECT d.id FROM split_designs d LEFT JOIN {table} l ON l.design_id=d.id
          WHERE l.design_id IS NULL''').fetchall()
        if bad:raise ValueError('Split design lacks scope: '+table)
    for field in ['partition_rule','selection_rule','interpretation']:
        bad=db.execute('''SELECT d.id FROM split_designs d LEFT JOIN split_design_evidence e
          ON e.design_id=d.id AND e.field=? WHERE e.design_id IS NULL''',(field,)).fetchall()
        if bad:raise ValueError('Split design field lacks evidence: '+field)
    bad=db.execute('''SELECT l.design_id,l.protocol_id FROM split_design_protocols l
      JOIN protocols p ON p.id=l.protocol_id WHERE NOT EXISTS (
        SELECT 1 FROM split_design_evaluations d JOIN evaluation_tasks t
        ON t.evaluation_id=d.evaluation_id
        WHERE d.design_id=l.design_id AND t.task_id=p.task_id)''').fetchall()
    if bad:raise ValueError('Split design protocol outside its named collections: '+str([tuple(r) for r in bad]))
    bad=db.execute('''SELECT p.id FROM split_synthesis_paragraphs p
      LEFT JOIN split_synthesis_evidence e ON e.paragraph_id=p.id
      WHERE e.paragraph_id IS NULL''').fetchall()
    if bad:raise ValueError('Split synthesis paragraph lacks evidence: '+str([r[0] for r in bad]))
    bad=db.execute('''SELECT s.id FROM split_synthesis_sections s
      LEFT JOIN split_synthesis_paragraphs p ON p.section_id=s.id
      WHERE p.id IS NULL''').fetchall()
    if bad:raise ValueError('Empty split synthesis section: '+str([r[0] for r in bad]))
    bad=db.execute('''SELECT s.id FROM split_synthesis_sections s
      LEFT JOIN split_synthesis_summary_evidence e ON e.section_id=s.id
      WHERE kind='strategy' AND
      (coalesce(assignment_unit,'')='' OR coalesce(construction_rule,'')='' OR
       coalesce(examples,'')='' OR coalesce(limitation,'')='' OR e.evidence_id IS NULL)''').fetchall()
    if bad:raise ValueError('Incomplete split summary: '+str([r[0] for r in bad]))
    for field in ['architecture','tokenization','training_data','context']:
        bad=db.execute('''SELECT m.id FROM models m LEFT JOIN model_summaries s ON s.id=m.id
          LEFT JOIN field_evidence e ON e.entity_table='model_summaries' AND e.entity_id=m.id AND e.field=?
          WHERE s.id IS NULL OR e.evidence_id IS NULL''',(field,)).fetchall()
        if bad:raise ValueError('Model summary field lacks evidence: '+field+' '+str([r[0] for r in bad]))
    for field in ['coverage','procedures']:
        bad=db.execute('''SELECT p.id FROM projects p LEFT JOIN project_summaries s ON s.id=p.id
          LEFT JOIN field_evidence e ON e.entity_table='project_summaries' AND e.entity_id=p.id AND e.field=?
          WHERE s.id IS NULL OR coalesce(s.coverage,'')='' OR coalesce(s.procedures,'')='' OR e.evidence_id IS NULL''',(field,)).fetchall()
        if bad:raise ValueError('Project summary field lacks evidence: '+field+' '+str([r[0] for r in bad]))
    if db.execute("SELECT 1 FROM project_adoptions WHERE trim(summary)=''").fetchone():
        raise ValueError('Project adoption summary is empty')
    for row in db.execute('SELECT * FROM field_evidence'):
        if row['entity_table'] not in INSERT_ORDER:raise ValueError('Unknown evidence table')
        if not db.execute(f'SELECT 1 FROM {row["entity_table"]} WHERE id=?',(row['entity_id'],)).fetchone():raise ValueError('Missing field evidence entity: '+row['entity_id'])
    for table in ['source_reviews','source_limits']:
        for row in db.execute('SELECT * FROM '+table):
            if not db.execute(f'SELECT 1 FROM {row["entity_table"]} WHERE id=?',(row['entity_id'],)).fetchone():
                raise ValueError('Missing review entity: '+row['entity_id'])
            if table=='source_reviews':
                evidence_ids=json.loads(row['evidence_ids_json'])
                if not evidence_ids:raise ValueError('Review without evidence: '+row['id'])
                for eid in evidence_ids:
                    if not db.execute('SELECT 1 FROM evidence WHERE id=?',(eid,)).fetchone():raise ValueError('Unknown review evidence: '+eid)


import project

def validate_project(snapshot, test_data=False):
    project.validate(snapshot)
    data=project.catalog(snapshot,tracks=test_data)
    db=sqlite3.connect(':memory:')
    load_catalogue(data,db)
    if test_data:
        project.CACHE.mkdir(parents=True,exist_ok=True)
        project.write(project.CACHE/'catalogue.json',data)
        with sqlite3.connect(project.CACHE/'catalogue.sqlite') as fixture:
            db.backup(fixture)
    return db

def encode_payload(tag, data, previous):
    """Reuse identical gzip streams on platforms with different zlib versions."""
    import base64
    import gzip

    raw = project.compact(data).encode()
    start = f'<script id="{tag}" type="application/gzip">'
    if start in previous:
        cached = previous.split(start, 1)[1].split("</script>", 1)[0]
        if gzip.decompress(base64.b64decode(cached)) == raw:
            return cached
    return base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode()


def build(test_data=False, source=None):
    snapshot=project.connect(source)
    db=validate_project(snapshot,test_data)
    payload={table:[dict(r) for r in db.execute('SELECT * FROM '+table)] for table in INSERT_ORDER}
    payload['evaluation_summary']=[dict(r) for r in db.execute('SELECT * FROM evaluation_summary')]
    payload['project_summary']=[dict(r) for r in db.execute('SELECT * FROM project_summary')]
    payload['task_track_counts']=[dict(r) for r in snapshot.execute(
        'SELECT id AS task_id,track_count AS tracks FROM tasks WHERE track_count>0 ORDER BY id')]
    payload.pop('assay_tracks')
    payload.pop('task_tracks')
    revise_catalogue_copy(payload)
    payload['coverage']=export_coverage(payload)
    atlas=project.atlas(snapshot)
    plan=project.planning(snapshot,payload['coverage'])
    project.export_registries(snapshot,atlas,plan)

    payload['coverage']['projectIndex']=build_index(payload['coverage'],atlas)
    check_slices(payload,atlas)
    atlas["registry"]=project.classes(snapshot)
    atlas["planning"]=plan
    atlas["taxonomy"]=project.taxonomy(snapshot)
    if "referenceRelease" not in atlas:
        atlas["volumes"]=project.config(snapshot,"window_counts")
    check_genomic_coverage(payload["coverage"],atlas)
    build_evo_report(payload,atlas)
    fge_report = render_fge_report((ROOT / "site/fge-report.html").read_text(), snapshot, atlas, payload["coverage"])
    if atlas["features"] != [c["id"] for c in atlas["registry"]["classes"][1:]]:
        raise ValueError("Annotation columns must be in classifier order.")
    # Layout and mapping records are expanded for compatibility. The
    # page receives only their compiled form, without embedding both copies.
    for table in INSERT_ORDER:
        if table.startswith('coverage_'):payload.pop(table)
    db.close()
    snapshot.close()
    if test_data:project.write(project.CACHE/'site-data.json',payload)
    # Historical source layouts remain in the validation fixture. The public
    # matrices have one hierarchy. Keep only old row keys needed for links.
    coverage=payload['coverage']
    idx=coverage['projectIndex']
    # Avoid repeating scientific names, keys and Taxon IDs in the HTML.
    idx["species"]={t:[s['name'],s['label'] if s['name']!=s['label'] else '',s['alias'],
                       s['id'] if not s['id'].startswith("taxid-") else '']
                    for t,s in idx['species'].items()}
    coverage['presentation']={'gaps':coverage['presentation']['gaps']}
    for task in coverage['tasks']:
        for m in task['mappings']:
            m['sourceGroup']=m.pop('clade')
    previous=(ROOT/'index.html').read_text() if (ROOT/'index.html').exists() else ''
    compact=encode_payload("catalogue",payload,previous)
    template=(ROOT/'site/template.html').read_text()
    template=template.replace('__ARCHITECTURE_HTML__',render_architecture((ROOT/'site/architecture.html').read_text()))
    template=template.replace('__FGE_REPORT_HTML__',fge_report)
    script='\n'.join((ROOT/path).read_text() for path in ['site/matrix-controls.js','site/taxonomy-metadata.js','site/project-index.js','site/coverage.js','site/splits.js','site/plan.js','site/evidence.js','site/annotations.js','site/taxonomy.js','site/data.js','site/sidebar.js','site/reports.js','site/app.js'])
    style='\n'.join((ROOT/path).read_text() for path in ['site/style.css','site/plan.css','site/annotations.css','site/architecture.css','site/sidebar.css','site/project-index.css','site/taxonomy-metadata.css','site/matrix-controls.css','site/taxonomy.css','site/data.css','site/fge-report.css'])
    annotation_data=encode_payload("annotation-evidence",project.compact_atlas(atlas),previous)
    template=template.replace('__ANNOTATION_JSON__',annotation_data)
    html=template.replace('/*__STYLE__*/',style).replace('/*__SCRIPT__*/',script).replace('__CATALOGUE_JSON__',compact)
    planning_html = MarkdownIt("commonmark", {"html": False}).enable("table").render(
        (ROOT / "docs/training-plan.md").read_text(encoding="utf-8")
    )
    abstract_version = project.sha(ROOT / "site/planning-abstract.html")[:12]
    abstract_url = f"site/planning-abstract.html?v={abstract_version}"
    planning_html = re.sub(
        r'<p><a href="\.\./site/planning-abstract\.html">(.+?)</a></p>',
        rf'<figure class="planning-visual"><figcaption><a href="{abstract_url}" target="_blank" rel="noopener">\1</a></figcaption>'
        f'<iframe src="{abstract_url}&amp;embed" title="Marin gLM training visual abstract" loading="lazy"></iframe></figure>',
        planning_html, count=1,
    )
    html=html.replace('__TRAINING_PLAN_HTML__',planning_html,1)
    (ROOT/'index.html').write_text(html)
    print(f'Built {len(payload["tasks"])} tasks and {len(atlas["species"])} indexed species.')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-data',action='store_true',help='Also expand validation fixtures under data/support/cache (needs pyarrow)')
    build(parser.parse_args().test_data)
