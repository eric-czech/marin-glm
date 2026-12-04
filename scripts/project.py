"""Read the reviewed snapshot. No collector or network access is part of a site build."""
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from collections import Counter, defaultdict

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
CACHE=DATA/'support/cache'
RESEARCH=DATA/'support/research'
SITE=DATA/'support/site'
SNAPSHOT=DATA/'project.sqlite.gz'
WORKING=DATA/'project.sqlite'
def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))
def load(path):
    return json.loads(path.read_text())
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def connect(path=None):
    if path is None:
        db=sqlite3.connect(':memory:')
        db.deserialize(gzip.decompress(SNAPSHOT.read_bytes()))
    else:
        db=sqlite3.connect(path)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db
def validate(db):
    if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('Invalid project database')
    if db.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('Unexpected project schema')
def put(db,table,row):
    db.execute('INSERT INTO '+table+' ('+','.join('"'+k+'"' for k in row)+') VALUES ('+
               ','.join('?' for k in row)+')',list(row.values()))
def publish(db,expected):
    db.commit()
    validate(db)
    before=sha(SNAPSHOT) if SNAPSHOT.exists() else None
    if before!=expected:raise ValueError('Snapshot changed. Reapply the changes to the latest version.')
    db.execute('VACUUM')
    CACHE.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        dest=Path(tmp)/'snapshot.gz'
        dest.write_bytes(gzip.compress(db.serialize(),mtime=0))
        os.replace(dest,SNAPSHOT)
def config(db,key):
    return json.loads(db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()[0])

# The web adapter expands nested records only in memory, to retain all existing
# catalog validations and presentation code. Order matters for cited releases.
FOLDS={
 'models':['model_summaries:id','model_properties:model_id','model_collection_evaluations:model_id'],
 'projects':['project_summaries:id'],
 'project_reviews':['project_review_papers:review_id','project_review_evaluations:review_id','project_adoptions:review_id'],
 'tasks':['task_outputs:task_id','task_populations:task_id','task_feature_scopes:task_id','task_categories:task_id',
          'task_resources:task_id','counts:task_id'],
 'protocols':['protocol_metrics:protocol_id','protocol_categories:protocol_id','protocol_field_reviews:protocol_id',
              'protocol_training_components:protocol_id','protocol_collections:protocol_id'],
 'evaluations':['evaluation_resources:evaluation_id'],
}
TABLES={
 'sources':'detail_documents','evidence':'citations','papers':'papers','models':'models','projects':'projects',
 'project_reviews':'detail_project_reviews','populations':'detail_populations','tasks':'tasks',
 'evaluations':'evaluations','evaluation_tasks':'evaluation_tasks','protocols':'protocols',
 'variants':'detail_variants','model_evaluations':'detail_model_runs','data_resources':'detail_resources',
 'coverage_mappings':'task_targets','policy_selections':'evaluation_selections',
 'field_evidence':'detail_field_citations','source_limits':'detail_limitations',
 'source_reviews':'detail_reviews','findings':'detail_findings','categories':'evaluation_categories',
}
LAYOUT=('coverage_notes','coverage_settings','coverage_rows','coverage_nodes')
TRACKS=('assay_tracks','task_tracks')
SPLITS=[
 ('examples','comparisons','comparison_id'),('audit_files','audits','audit_id'),
 ('partitions','audits','audit_id'),('comparisons','audits','audit_id'),('audit_tasks','audits','audit_id'),
 ('design_evidence','designs','design_id'),('design_evaluations','designs','design_id'),
 ('design_protocols','designs','design_id'),('design_strategies','designs','design_id'),
 ('protocol_strategies','strategies','strategy_id'),('synthesis_evidence','synthesis_paragraphs','paragraph_id'),
 ('synthesis_paragraphs','synthesis_sections','section_id'),('synthesis_summary_evidence','synthesis_sections','section_id')]
def nest(records,child,parent,key):
    by={r['id']:r for r in records[parent]}
    for i,row in enumerate(records.pop(child)):
        by[row.pop(key)].setdefault(child,[]).append(dict(ordinal=i,**row))
def unnest(records,child,parent,key):
    rows={}
    for group in records[parent]:
        for row in group.pop(child,[]):
            row[key]=group['id']
            rows[row.pop('ordinal')]=row
    records[child]=[rows[i] for i in sorted(rows)]
def catalog(db,tracks=False):
    d=config(db,'catalog_vocabulary')
    for old,new in TABLES.items():
        d[old]=[dict(r) for r in db.execute('SELECT * FROM '+new+' ORDER BY rowid')]
        for row in d[old]:
            if old=='coverage_mappings':
                row.pop('species_taxid')
                row.pop('feature_ids')
            if old=='tasks':row.pop('track_count')
            if old=='policy_selections':row.pop('planning_feature')
            for spec in FOLDS.get(old,[]):
                key=spec.split(':')[0]
                row[key]=json.loads(row[key])
        for spec in FOLDS.get(old,[]):
            child,key=spec.split(':')
            unnest(d,child,old,key)
    d.update(load(RESEARCH/'catalog/row-context.json'))
    splits={k:load(RESEARCH/'splits'/(k+'.json')) for k in ('designs','strategies','audits','synthesis_sections')}
    for child,parent,key in reversed(SPLITS):unnest(splits,child,parent,key)
    d.update({'split_'+k:v for k,v in splits.items()})
    for table in TRACKS:
        if tracks:
            import pyarrow.parquet as pq
            path=RESEARCH/'catalog'/(table+'.parquet')
            d[table]=pq.read_table(path).to_pylist()
        else:d[table]=[]
    return d

def taxonomy(db):
    taxonomy=config(db,'taxonomy')
    for key in ('branches','groups','units'):
        taxonomy[key]={r['id']:json.loads(r['definition']) for r in db.execute(
            'SELECT * FROM taxon_groups WHERE level=? ORDER BY rowid',(key,))}
    return taxonomy

def classes(db):
    reg=config(db,'classes')
    reg['classes']=[dict(r) for r in db.execute('SELECT * FROM functional_classes ORDER BY "index"')]
    return reg

def planning(db):
    return dict(columns=config(db,'planning_columns'),tasks=dict(db.execute(
        'SELECT task_id,planning_feature FROM evaluation_selections ORDER BY rowid')))

def atlas(db):
    a=config(db,'atlas')
    by={}
    species={}
    for r in db.execute('SELECT * FROM species WHERE reviewed=1 ORDER BY atlas_order'):
        s=json.loads(r['context'])
        s.update(tax=r['taxid'],features={})
        if r['unit']:s['unit']=r['unit']
        by[r['taxid']]=species[r['atlas_key'] or r['scientific_name']]=s
    for r in db.execute('SELECT * FROM holdouts'):
        s=by[r['taxid']]
        s.update(owner=r['focal_taxid'],role=r['role'])
        if r['focal_taxid']==r['taxid']:s.update(radius=r['radius_myr'],active=bool(r['genome_gap_widened']))
    for r in db.execute("""SELECT e.*,r.url,r.name,r.provider_id,r.assembly_id,r.producer
                         FROM annotation_evidence e JOIN releases r ON r.id=e.release_id ORDER BY e.id"""):
        item=json.loads(r['context'])
        item.update(m=r['name'],u=r['url'])
        for src,key in [('regions','n'),('windows','t'),('contexts','full')]:
            if r[src] is not None:item[key]=r[src]
        if r['category'] is not None:
            item.update(cat=r['category'],provider=r['provider_id'],release=r['release_id'],
                        assembly=r['assembly_id'],producer=r['producer'],rule=r['decision_id'])
        by[r['taxid']]['features'].setdefault(r['feature_id'],[]).append(item)
    a['species']=species
    return a

def export_registries(db,a):
    SITE.mkdir(parents=True,exist_ok=True)
    for name,value in [('project-taxonomy',taxonomy(db)),('genomic-classes',classes(db)),('planning-features',planning(db))]:
        write(SITE/(name+'.json'),value)
    output=io.StringIO()
    fields=['taxid','scientific_name','unit','evidence','atlas_key']
    writer=csv.writer(output,delimiter='\t',lineterminator='\n')
    writer.writerow(fields)
    for r in db.execute('SELECT '+','.join(fields)+' FROM species WHERE unit IS NOT NULL ORDER BY taxid'):
        writer.writerow(r)
    # Stable gzip header across supported Python versions and OSes.
    path=SITE/'project-species.tsv.gz'
    content=output.getvalue().encode()
    if not path.exists() or gzip.decompress(path.read_bytes())!=content:
        with path.open('wb') as f,gzip.GzipFile(filename='',fileobj=f,mode='wb',mtime=0) as gz:
            gz.write(content)
    with (SITE/'species-reservations.tsv').open('w') as out:
        writer=csv.writer(out,delimiter='\t',lineterminator='\n')
        writer.writerow('taxid species unit role case focal_taxid radius_myr genome_gap_widened'.split())
        writer.writerows(db.execute("""select h.taxid,s.scientific_name,s.unit,h.role,
          case when h.taxid=h.focal_taxid then 'focal' else 'relative' end,
          h.focal_taxid,h.radius_myr,h.genome_gap_widened from holdouts h join species s using(taxid) order by h.taxid"""))
    slim={key:{k:v for k,v in s.items() if k in ('tax','ref','tasks')} for key,s in a['species'].items()}
    (SITE/'reviewed-species.json').write_text(compact(dict(species=slim))+'\n')

def checkout():
    if WORKING.exists():raise FileExistsError('Working copy exists. Preserve or remove it before checkout.')
    WORKING.write_bytes(gzip.decompress(SNAPSHOT.read_bytes()))
    WORKING.with_suffix('.sqlite.base').write_text(sha(SNAPSHOT))
def commit():
    from build import validate_project
    expected=WORKING.with_suffix('.sqlite.base').read_text()
    db=connect(WORKING)
    validate_project(db)
    publish(db,expected)
    WORKING.with_suffix('.sqlite.base').write_text(sha(SNAPSHOT))
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['checkout','commit','check'])
    action=parser.parse_args().action
    if action=='checkout':checkout()
    elif action=='commit':commit()
    else:
        from build import validate_project
        validate_project(connect())
