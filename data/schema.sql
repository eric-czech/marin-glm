PRAGMA foreign_keys=ON;
PRAGMA user_version=8;

-- Taxonomy, annotation evidence, policies and evaluation targets
CREATE TABLE domains (
  id TEXT PRIMARY KEY NOT NULL, label TEXT NOT NULL, sort_order INTEGER NOT NULL
);
CREATE TABLE divisions (
  id TEXT PRIMARY KEY NOT NULL, domain_id TEXT NOT NULL REFERENCES domains(id),
  label TEXT NOT NULL, sort_order INTEGER NOT NULL
);
CREATE TABLE branches (
  id TEXT PRIMARY KEY NOT NULL, division_id TEXT NOT NULL REFERENCES divisions(id),
  label TEXT NOT NULL, sort_order INTEGER NOT NULL
);
CREATE TABLE taxa (
  id TEXT PRIMARY KEY NOT NULL, branch_id TEXT NOT NULL REFERENCES branches(id),
  label TEXT NOT NULL, description TEXT NOT NULL, sort_order INTEGER NOT NULL
);
CREATE TABLE species(ncbi_taxid INTEGER PRIMARY KEY, scientific_name TEXT NOT NULL,
  taxon_id TEXT NOT NULL REFERENCES taxa(id), display_name TEXT, timetree_match INTEGER NOT NULL DEFAULT 0 CHECK(timetree_match IN (0,1)),
  context TEXT CHECK(context IS NULL OR json_valid(context)));
CREATE INDEX species_by_taxon ON species(taxon_id);
CREATE TABLE taxonomy_node_refs (
  kind TEXT NOT NULL CHECK(kind IN ('domain','division','branch','taxon','species')),
  id TEXT NOT NULL,
  domain_id TEXT GENERATED ALWAYS AS (CASE WHEN kind='domain' THEN id END) REFERENCES domains(id),
  division_id TEXT GENERATED ALWAYS AS (CASE WHEN kind='division' THEN id END) REFERENCES divisions(id),
  branch_id TEXT GENERATED ALWAYS AS (CASE WHEN kind='branch' THEN id END) REFERENCES branches(id),
  taxon_id TEXT GENERATED ALWAYS AS (CASE WHEN kind='taxon' THEN id END) REFERENCES taxa(id),
  species_id INTEGER GENERATED ALWAYS AS (CASE WHEN kind='species' THEN id END) REFERENCES species(ncbi_taxid),
  CHECK(kind<>'species' OR CAST(species_id AS TEXT)=id),
  PRIMARY KEY(kind,id)
);
CREATE TABLE taxonomy_tags (
  id TEXT PRIMARY KEY NOT NULL, type TEXT NOT NULL CHECK(type='ncbi_lineage'),
  label TEXT NOT NULL, scope TEXT NOT NULL CHECK(json_valid(scope))
);
CREATE TABLE taxonomy_node_tags (
  node_kind TEXT NOT NULL, node_id TEXT NOT NULL, tag_id TEXT NOT NULL REFERENCES taxonomy_tags(id),
  PRIMARY KEY(node_kind,node_id,tag_id),
  FOREIGN KEY(node_kind,node_id) REFERENCES taxonomy_node_refs(kind,id)
);
CREATE TABLE taxonomy_notes (
  node_kind TEXT NOT NULL, node_id TEXT NOT NULL,
  type TEXT NOT NULL CHECK(type IN ('label_exception','scope_clarification')),
  description TEXT NOT NULL CHECK(length(trim(description))>0),
  statements TEXT NOT NULL CHECK(json_valid(statements)),
  PRIMARY KEY(node_kind,node_id,type),
  FOREIGN KEY(node_kind,node_id) REFERENCES taxonomy_node_refs(kind,id)
);
CREATE TABLE assemblies(ncbi_taxid INTEGER REFERENCES species, id TEXT NOT NULL, name TEXT, PRIMARY KEY(ncbi_taxid,id));
CREATE TABLE functional_classes(id TEXT PRIMARY KEY, display_name TEXT NOT NULL, parent_id TEXT NOT NULL,
  "index" INTEGER NOT NULL UNIQUE, definition TEXT NOT NULL);
CREATE TABLE holdout_policies(id TEXT PRIMARY KEY, definition TEXT NOT NULL);
CREATE TABLE holdouts(ncbi_taxid INTEGER PRIMARY KEY REFERENCES species, focal_ncbi_taxid INTEGER NOT NULL REFERENCES species,
  policy_id TEXT NOT NULL REFERENCES holdout_policies, role TEXT NOT NULL CHECK(role IN ('ID','OD')),
  radius_myr REAL NOT NULL, selected INTEGER NOT NULL CHECK(selected IN (0,1)),
  CHECK(selected OR ncbi_taxid<>focal_ncbi_taxid));
CREATE TABLE providers(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, notes TEXT NOT NULL, reference TEXT);
CREATE TABLE releases(id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers,
  ncbi_taxid INTEGER NOT NULL REFERENCES species, assembly_id TEXT, name TEXT NOT NULL, producer TEXT,
  url TEXT NOT NULL, version TEXT, sha256 TEXT, origin_id TEXT,
  provenance TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(provenance)),
  FOREIGN KEY(ncbi_taxid,assembly_id) REFERENCES assemblies);
CREATE TABLE evidence_tiers (
  id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 4),
  name TEXT NOT NULL UNIQUE, definition TEXT NOT NULL, examples TEXT NOT NULL
);
CREATE TABLE annotation_decisions (
  id TEXT PRIMARY KEY, version INTEGER NOT NULL CHECK(version>0),
  tier_id INTEGER NOT NULL REFERENCES evidence_tiers,
  scope TEXT NOT NULL CHECK(json_valid(scope)), reason TEXT NOT NULL, citation TEXT NOT NULL
);
CREATE TABLE annotation_evidence (
  id INTEGER PRIMARY KEY, ncbi_taxid INTEGER NOT NULL REFERENCES species,
  feature_id TEXT NOT NULL REFERENCES functional_classes, release_id TEXT NOT NULL REFERENCES releases,
  tier_id INTEGER NOT NULL REFERENCES evidence_tiers,
  decision_id TEXT NOT NULL REFERENCES annotation_decisions,
  records INTEGER, regions INTEGER, windows INTEGER, contexts INTEGER,
  through_regions INTEGER, through_windows INTEGER, through_contexts INTEGER,
  context TEXT NOT NULL CHECK(json_valid(context))
);
CREATE UNIQUE INDEX evidence_by_release ON annotation_evidence(release_id,feature_id,tier_id,
  CASE WHEN tier_id<=3 THEN '' ELSE decision_id END);
CREATE INDEX evidence_by_species ON annotation_evidence(ncbi_taxid,feature_id);
CREATE VIEW annotation_coverage AS
 SELECT ncbi_taxid,feature_id,min(CASE WHEN tier_id<=3 THEN tier_id END) AS best_tier,
   min(CASE WHEN windows>0 THEN tier_id END) AS best_counted_tier,
   max(tier_id=4) AS excluded
 FROM annotation_evidence GROUP BY ncbi_taxid,feature_id;
CREATE VIEW primary_species AS
 WITH labeled AS (
   SELECT DISTINCT e.ncbi_taxid FROM annotation_evidence e JOIN releases r ON r.id=e.release_id
   WHERE e.tier_id IN (1,2,3) AND e.regions>0 AND r.assembly_id IS NOT NULL
 ), evaluated AS (
   SELECT DISTINCT species_ncbi_taxid AS ncbi_taxid FROM task_targets WHERE species_ncbi_taxid IS NOT NULL
 )
 SELECT s.ncbi_taxid,s.taxon_id,l.ncbi_taxid IS NOT NULL AS has_annotations,
        p.ncbi_taxid IS NOT NULL AS has_evaluations
 FROM species s LEFT JOIN labeled l USING(ncbi_taxid) LEFT JOIN evaluated p USING(ncbi_taxid)
 WHERE l.ncbi_taxid IS NOT NULL OR p.ncbi_taxid IS NOT NULL;
CREATE TABLE tasks (
  task_outputs TEXT NOT NULL CHECK(json_valid(task_outputs)),
  task_populations TEXT NOT NULL CHECK(json_valid(task_populations)),
  task_feature_scopes TEXT NOT NULL CHECK(json_valid(task_feature_scopes)),
  task_categories TEXT NOT NULL CHECK(json_valid(task_categories)),
  task_resources TEXT NOT NULL CHECK(json_valid(task_resources)),
  counts TEXT NOT NULL CHECK(json_valid(counts)),
  track_count INTEGER NOT NULL,
  id TEXT PRIMARY KEY, name TEXT NOT NULL, dataset_name TEXT NOT NULL,
  target TEXT NOT NULL, description TEXT NOT NULL, task_type TEXT NOT NULL,
  label_basis TEXT NOT NULL, status TEXT NOT NULL,
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id), limitations TEXT,
  input_description TEXT NOT NULL, output_description TEXT NOT NULL
);
CREATE TABLE evaluations (
  evaluation_resources TEXT NOT NULL CHECK(json_valid(evaluation_resources)),
  id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
  paper_id TEXT REFERENCES detail_papers(id), source_id TEXT REFERENCES detail_documents(id),
  status TEXT NOT NULL, scope_note TEXT NOT NULL,
  evidence_id TEXT REFERENCES detail_citations(id), notes TEXT
);
CREATE TABLE evaluation_tasks (
  evaluation_id TEXT NOT NULL REFERENCES evaluations(id),
  task_id TEXT NOT NULL REFERENCES tasks(id),
  variant_id TEXT, note TEXT,
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id),
  PRIMARY KEY (evaluation_id, task_id)
);
CREATE TABLE task_targets (
  species_ncbi_taxid INTEGER REFERENCES species(ncbi_taxid),
  feature_ids TEXT CHECK(json_valid(feature_ids)),
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
  population_id TEXT REFERENCES detail_populations(id), basis TEXT NOT NULL,
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id),
  supporting_json TEXT NOT NULL CHECK(json_valid(supporting_json)),
  source_group_row TEXT NOT NULL,
  species_row TEXT NOT NULL,
  all_species_row TEXT NOT NULL,
  metadata_json TEXT NOT NULL CHECK(json_valid(metadata_json))
);
CREATE TABLE evaluation_selections (
  planning_feature TEXT NOT NULL,
  id TEXT PRIMARY KEY, policy_id TEXT NOT NULL,
  evaluation_id TEXT NOT NULL, task_id TEXT NOT NULL,
  protocol_id TEXT NOT NULL, variant_id TEXT REFERENCES detail_variants(id),
  distribution TEXT NOT NULL CHECK(distribution IN ('ID','OD')),
  title TEXT NOT NULL, purpose TEXT NOT NULL, scope TEXT NOT NULL,
  preparation TEXT NOT NULL, requires_preparation INTEGER NOT NULL CHECK(requires_preparation IN (0,1)),
  sort_order INTEGER NOT NULL,
  evidence_urls_json TEXT NOT NULL CHECK(json_valid(evidence_urls_json)),
  species_ncbi_taxid INTEGER NOT NULL REFERENCES species(ncbi_taxid) CHECK(species_ncbi_taxid>0), UNIQUE(policy_id,task_id,species_ncbi_taxid), UNIQUE(policy_id,sort_order),
  FOREIGN KEY(evaluation_id,task_id) REFERENCES evaluation_tasks(evaluation_id,task_id)
);

-- Supporting sources, mappings, protocol records and presentation
CREATE TABLE detail_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL CHECK(json_valid(value)));
CREATE TABLE detail_ncbi_taxa (ncbi_taxid INTEGER PRIMARY KEY, scientific_name TEXT NOT NULL);
CREATE TABLE detail_ncbi_scope_members (
  ncbi_taxid INTEGER PRIMARY KEY REFERENCES detail_ncbi_taxa(ncbi_taxid),
  species_ids TEXT NOT NULL CHECK(json_valid(species_ids) AND json_type(species_ids)='array')
);
CREATE TABLE detail_ncbi_taxon_rules (
  taxon_id TEXT NOT NULL REFERENCES taxa(id),
  ncbi_taxid INTEGER NOT NULL REFERENCES detail_ncbi_taxa(ncbi_taxid),
  action TEXT NOT NULL CHECK(action IN ('include','exclude')),
  PRIMARY KEY(taxon_id,ncbi_taxid)
);
CREATE TABLE detail_transfers(release_id TEXT REFERENCES releases, feature_id TEXT REFERENCES functional_classes,
  donor_ncbi_taxid INTEGER REFERENCES species, scope TEXT NOT NULL, reference TEXT NOT NULL,
  UNIQUE(release_id,feature_id,donor_ncbi_taxid,scope));
CREATE TABLE detail_assets(path TEXT PRIMARY KEY, release_id TEXT REFERENCES releases, sha256 TEXT NOT NULL,
  bytes INTEGER NOT NULL, access TEXT NOT NULL, external_url TEXT, hub_url TEXT);
CREATE TABLE detail_documents (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL,
  url TEXT NOT NULL, version TEXT, retrieved TEXT, sha256 TEXT,
  local_path TEXT, availability TEXT NOT NULL DEFAULT 'available', notes TEXT
);
CREATE TABLE detail_citations (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES detail_documents(id),
  locator TEXT NOT NULL, url TEXT NOT NULL, basis TEXT NOT NULL CHECK
    (basis IN ('paper','documentation','code','data','curatorial')),
  statement TEXT NOT NULL, inspected TEXT NOT NULL
);
CREATE TABLE detail_papers (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, year INTEGER, publication_date TEXT,
  doi TEXT, source_id TEXT NOT NULL REFERENCES detail_documents(id), status TEXT NOT NULL,
  scope TEXT NOT NULL, notes TEXT
);
CREATE TABLE detail_models (
  model_summaries TEXT NOT NULL CHECK(json_valid(model_summaries)),
  model_properties TEXT NOT NULL CHECK(json_valid(model_properties)),
  model_collection_evaluations TEXT NOT NULL CHECK(json_valid(model_collection_evaluations)),
  id TEXT PRIMARY KEY, name TEXT NOT NULL, scope TEXT NOT NULL,
  paper_id TEXT REFERENCES detail_papers(id), description TEXT NOT NULL,
  evidence_id TEXT REFERENCES detail_citations(id), notes TEXT
);
CREATE TABLE detail_projects (
  project_summaries TEXT NOT NULL CHECK(json_valid(project_summaries)),
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  review_id TEXT NOT NULL UNIQUE REFERENCES detail_project_reviews(id),
  description TEXT NOT NULL, scope_note TEXT NOT NULL,
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id)
);
CREATE TABLE detail_project_reviews (
  project_review_papers TEXT NOT NULL CHECK(json_valid(project_review_papers)),
  project_review_evaluations TEXT NOT NULL CHECK(json_valid(project_review_evaluations)),
  project_adoptions TEXT NOT NULL CHECK(json_valid(project_adoptions)),
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  decision TEXT NOT NULL CHECK(decision IN ('qualified','adoption-not-established','outside-definition')),
  dedicated INTEGER NOT NULL CHECK(dedicated IN (0,1)),
  reviewed TEXT NOT NULL, search_scope TEXT NOT NULL,
  rationale TEXT NOT NULL, evidence_id TEXT NOT NULL REFERENCES detail_citations(id)
);
CREATE TABLE detail_populations (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, rank TEXT NOT NULL,
  parent_id TEXT REFERENCES detail_populations(id), ncbi_taxid INTEGER, notes TEXT
);
CREATE TABLE detail_protocols (
  protocol_metrics TEXT NOT NULL CHECK(json_valid(protocol_metrics)),
  protocol_categories TEXT NOT NULL CHECK(json_valid(protocol_categories)),
  protocol_field_reviews TEXT NOT NULL CHECK(json_valid(protocol_field_reviews)),
  protocol_training_components TEXT NOT NULL CHECK(json_valid(protocol_training_components)),
  protocol_collections TEXT NOT NULL CHECK(json_valid(protocol_collections)),
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
  variant_id TEXT REFERENCES detail_variants(id), name TEXT NOT NULL,
  adaptation TEXT NOT NULL, requires_embeddings INTEGER CHECK(requires_embeddings IN (0,1)),
  model_interface TEXT NOT NULL, fitted_component TEXT, selection TEXT,
  split_rule TEXT NOT NULL, split_unit TEXT NOT NULL,
  source_evidence_id TEXT NOT NULL REFERENCES detail_citations(id), notes TEXT
);
CREATE TABLE detail_variants (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), name TEXT NOT NULL,
  dataset_revision TEXT, context TEXT, input_length TEXT, target_count INTEGER,
  target_unit TEXT, notes TEXT, evidence_id TEXT NOT NULL REFERENCES detail_citations(id)
);
CREATE TABLE detail_model_runs (
  id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES detail_models(id),
  task_id TEXT NOT NULL REFERENCES tasks(id), protocol_id TEXT REFERENCES detail_protocols(id),
  paper_id TEXT REFERENCES detail_papers(id),
  provenance TEXT NOT NULL CHECK(provenance IN ('original-paper','original-release','external-evaluation','released-example')),
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id), note TEXT NOT NULL
);
CREATE TABLE detail_resources (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES detail_documents(id),
  title TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('dataset','manifest','evaluation-code','results')),
  host TEXT NOT NULL CHECK(host IN ('huggingface','github','zenodo','other')),
  url TEXT NOT NULL, revision TEXT,
  availability TEXT NOT NULL CHECK(availability IN ('public','restricted','not-released','not-retrieved')),
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id), notes TEXT NOT NULL
);
CREATE TABLE detail_data_licenses (
  id INTEGER PRIMARY KEY,
  release_id TEXT REFERENCES releases(id),
  resource_uri TEXT CHECK(resource_uri IS NULL OR length(trim(resource_uri))>0),
  scope TEXT NOT NULL, terms TEXT NOT NULL, policy_url TEXT NOT NULL, condition TEXT,
  CHECK((release_id IS NOT NULL) <> (resource_uri IS NOT NULL)),
  UNIQUE(release_id,policy_url), UNIQUE(resource_uri,policy_url)
);
CREATE TABLE detail_field_citations (
  entity_table TEXT NOT NULL, entity_id TEXT NOT NULL, field TEXT NOT NULL,
  evidence_id TEXT NOT NULL REFERENCES detail_citations(id), note TEXT,
  PRIMARY KEY(entity_table, entity_id, field, evidence_id)
);
CREATE TABLE detail_limitations (
  id TEXT PRIMARY KEY,
  entity_table TEXT NOT NULL CHECK(entity_table IN ('tasks','evaluations','models','papers','protocols')),
  entity_id TEXT NOT NULL, field TEXT NOT NULL,
  reason TEXT NOT NULL CHECK(reason IN ('not-reported','not-released','not-retrieved','conflicting','access-restricted','size-excluded','not-applicable')),
  detail TEXT NOT NULL, evidence_id TEXT NOT NULL REFERENCES detail_citations(id)
);
CREATE TABLE detail_reviews (
  id TEXT PRIMARY KEY,
  entity_table TEXT NOT NULL CHECK(entity_table IN ('tasks','evaluations','models','papers','protocols')),
  entity_id TEXT NOT NULL, reviewed TEXT NOT NULL, scope TEXT NOT NULL,
  evidence_ids_json TEXT NOT NULL CHECK(json_valid(evidence_ids_json)),
  limitations TEXT NOT NULL, UNIQUE(entity_table,entity_id)
);
CREATE TABLE detail_findings (
  id TEXT PRIMARY KEY, task_id TEXT REFERENCES tasks(id),
  evaluation_id TEXT REFERENCES evaluations(id), severity TEXT NOT NULL,
  description TEXT NOT NULL, evidence_id TEXT NOT NULL REFERENCES detail_citations(id)
);
CREATE TABLE detail_evaluation_categories (
  id TEXT PRIMARY KEY, dimension TEXT NOT NULL CHECK
    (dimension IN ('application','capability','region','output')),
  name TEXT NOT NULL, definition TEXT NOT NULL, accommodation TEXT
);
