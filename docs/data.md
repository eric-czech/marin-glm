# Project data

`data/project.sqlite.gz` is the authoritative snapshot. It includes both measurements and human judgments. The [schema](../data/schema.sql) defines the constraints. Ordinary builds render the stored decisions without querying providers.

## Working locally

1. Fast-forward the repository before making database changes. Run `python scripts/project.py checkout` to expand the snapshot to `data/project.sqlite`.
2. Edit with foreign keys enabled. `python scripts/project.py commit` validates the result, checks the base checksum and packs the snapshot. If another writer changed the base, preserve your work and reapply the changes to the new base.
3. Run `python scripts/build.py` and commit the snapshot together with the regenerated files. Site-only edits require no database update.

## Core

| Subject | Tables | Meaning |
|---|---|---|
| [Taxonomy](project-taxonomy.md) | `branches`, `clades`, `species` | Project hierarchy, scientific identity and TimeTree match. |
| Annotation sources | `functional_classes`, `assemblies`, `providers`, `releases` | Class indices, coordinate references, distributors, producers and specific inputs. |
| [Evidence](annotation-sources.md) | `evidence_tiers`, `annotation_decisions`, `annotation_evidence` | Tier definitions, rules with citations, and counts by release, feature and tier. |
| [Holdouts](annotation-policy.md) | `holdout_policies`, `holdouts` | Each row reserves one species from gLM pretraining and supervised head training to protect evaluation. `selected` marks species used for evaluation. `focal_ncbi_taxid` identifies the species setting the radius. |
| [Published evaluations](evaluation-policy.md) | `evaluations`, `tasks`, `evaluation_tasks`, `task_targets`, `evaluation_selections` | Collections, tasks, species associations and the planned published evaluations. |

Three views cover recurring queries.

- **`primary_species` is the site population.** Use it to count species. It includes species with T1–T3 coordinates on an identified reference or named membership in a published evaluation. `species` also holds external and historical identities for provenance.
- `branch_clades` lists the clades below each branch, including nested branches.
- `annotation_coverage` gives the best evidence tier and best tier with positive complete windows per species and feature. Exclusions can coexist with stronger evidence.

`holdouts.role` applies to the whole species. An additional selected relative inherits its focal species and radius. There is no training manifest. The reference for distance comparisons is the set of annotated primary species with TimeTree placements that are not reserved.

## Detail

The `detail_` prefix separates supporting tables in the same database.

| Area | Table names after `detail_` |
|---|---|
| External mapping and site configuration | `ncbi_taxa`, `ncbi_clade_rules`, `settings` |
| Evidence and stored files | `transfers`, `assets`, `documents`, `citations`, `field_citations`, `resources` |
| Publications | `papers`, `models`, `model_runs`, `projects`, `project_reviews` |
| Evaluation details | `protocols`, `variants`, `populations`, `evaluation_categories` |
| Catalogue evidence | `reviews`, `limitations`, `findings` |

`evaluation_feature_map` in `detail_settings` connects published feature columns to Planning. Short lists and metadata specific to an individual record use JSON. A null count is unknown.

## Adding evidence

Keep source identity, reference version, method, decision, input digest and the counts that support the site. A different assembly gets a distinct release. Preserve attribution for redistributed files and named donors. A typed claim without usable coordinates or identifiable provenance belongs in T4 with a reason. Positive evidence must have regions on a specific reference.

`scripts/annotations/ingest.py` accepts counted releases or local Parquet placements. `scripts/annotations/verify.py` recounts retained ledgers. Bulk releases are streamed into exact and cumulative summaries. A recount of local ledgers cannot verify files that were streamed and discarded. Check species identity, tier examples and reader output when changing a provider rule. Recompute the species selection only after finalizing the taxonomy and population.

## Supporting files

- `data/support/site/` contains generated public registries and compressed evidence details read by the site.
- `data/support/research/` holds the catalogue and Splits research used by the build.
- `data/support/local/` is private and untracked. `evidence/` and `annotations/` contain retained Parquet ledgers. `timetree/` contains native trees, checked tip assignments, local ages and the selection report.
- `data/support/cache/` is disposable working space for downloads and expanded test fixtures.

Public exports omit restricted TimeTree observations. The private report and age lookup only apply to the matching selection. With the saved exports and matching NCBI dump, run `PYTHONPATH=scripts python -m annotations.placements` to verify the species crosswalk.
