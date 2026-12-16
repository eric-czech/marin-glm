# Project data

`data/project.sqlite.gz` is the authoritative snapshot. It includes both measurements and human judgments. The [schema](../data/schema.sql) defines the constraints. Ordinary builds render the stored decisions without querying providers.

## Working locally

1. Fast-forward the repository before making database changes. Run `python scripts/project.py checkout` to expand the snapshot to `data/project.sqlite`.
2. Edit with foreign keys enabled. `python scripts/project.py commit` validates the result, checks the base checksum and packs the snapshot. If another writer changed the base, preserve your work and reapply the changes to the new base.
3. Run `python scripts/build.py` and commit the snapshot together with the regenerated files. Site-only edits require no database update.

## Integration checkpoints

Set `MARIN_CATALOG_SNAPSHOT=data/support/local/reference-integration-resume/working.sqlite.gz`
in the integration shell before writing catalog updates. This gives the integration
its own ignored snapshot and SQLite working copy. Site builds and release edits use
`data/project.sqlite.gz` by default. Commit that file when publishing a release.

At a verified batch boundary or before pausing, run
`uv run --with huggingface_hub --with httpx python scripts/catalog_checkpoint.py save`.
This stores the current and previous checkpoints in the dedicated private
`eczech/marin-glm-checkpoints` dataset. The command verifies both sizes and
SHA-256 checksums against Hub metadata before compacting the checkpoint history.
Use a single checkpoint writer. Keep permanent release assets in their existing
datasets, where their pinned revisions remain available.
If the Hub still reports expired large files after compaction, run
`uv run --with huggingface_hub --with httpx python scripts/catalog_checkpoint.py prune`
to remove the expired checkpoint objects from that dataset.

On another host, run
`uv run --with huggingface_hub --with httpx python scripts/catalog_checkpoint.py restore`
to recover the working snapshot. Restore accepts `--previous` and an explicit
destination for examining the previous checkpoint. It verifies the downloaded
checksum and preserves an existing file at the destination.

## Core

| Subject | Tables | Meaning |
|---|---|---|
| [Taxonomy](project-taxonomy.md) | `domains`, `divisions`, `branches`, `taxa`, `species` | Project hierarchy, scientific identity and TimeTree match. |
| [Taxonomy metadata](project-taxonomy.md#tags-and-scope-notes) | `taxonomy_node_refs`, `taxonomy_tags`, `taxonomy_node_tags`, `taxonomy_notes` | Typed tags and scope notes attached to hierarchy nodes. |
| Annotation sources | `functional_classes`, `assemblies`, `providers`, `releases` | Class indices, coordinate references, distributors, producers and specific inputs. |
| [Evidence](annotation-sources.md) | `evidence_tiers`, `annotation_decisions`, `annotation_evidence` | Tier definitions, rules with citations, and counts by release, feature and tier. |
| [Holdouts](annotation-policy.md) | `holdout_policies`, `holdouts` | Each row reserves one species from gLM pretraining and supervised head training to protect evaluation. `selected` marks species used for evaluation. `focal_ncbi_taxid` identifies the species setting the radius. |
| [Published evaluations](evaluation-policy.md) | `evaluations`, `tasks`, `evaluation_tasks`, `task_targets`, `evaluation_selections` | Collections, tasks, species associations and the planned published evaluations. |

Two views cover recurring queries.

- **`primary_species` is the site population.** Use it to count species. It includes species with T1–T3 coordinates on an identified reference or named membership in a published evaluation. `species` also holds external and historical identities for provenance.
- `annotation_coverage` gives the best evidence tier and best tier with positive complete windows per species and feature. Exclusions can coexist with stronger evidence.

`holdouts.role` applies to the whole species. An additional selected relative inherits its focal species and radius. There is no training manifest. The reference for distance comparisons is the set of annotated primary species with TimeTree placements that are not reserved.

## Detail

The `detail_` prefix separates supporting tables in the same database.

| Area | Table names after `detail_` |
|---|---|
| External mapping and site configuration | `ncbi_taxa`, `ncbi_taxon_rules`, `ncbi_scope_members`, `settings` |
| Evidence and stored files | `transfers`, `assets`, `documents`, `citations`, `field_citations`, `resources`, `data_licenses` |
| Publications | `papers`, `models`, `model_runs`, `projects`, `project_reviews` |
| Evaluation details | `protocols`, `variants`, `populations`, `evaluation_categories` |
| Catalogue evidence | `reviews`, `limitations`, `findings` |

`evaluation_feature_map` in `detail_settings` maps public evaluation features to the annotation classes in Derived Evaluations. Short lists and metadata specific to an individual record use JSON. A null count is unknown.

`detail_data_licenses` records unusual reuse or redistribution terms for a specific resource. A catalogued annotation release is identified by its `releases.id`. For other sequence, evaluation or data resources, `resource_uri` identifies the exact version, for example a versioned DOI. Each entry states which material the terms cover, cites the policy and records any condition that changes its applicability. The notes are independent of evidence tiers, coordinate placement and site counts.

## Adding evidence

Keep source identity, reference version, method, decision, input digest and the counts that support the site. A different assembly gets a distinct release. Preserve attribution for redistributed files and named donors. A typed claim without usable coordinates or identifiable provenance belongs in T4 with a reason. Positive evidence must have regions on a specific reference.

`scripts/annotations/ingest.py` accepts counted releases or local Parquet placements. `scripts/annotations/verify.py` recounts retained ledgers. Bulk releases are streamed into exact and cumulative summaries. A recount of local ledgers cannot verify files that were streamed and discarded. Check species identity, tier examples and reader output when changing a provider rule. Recompute the species selection only after finalizing the taxonomy and population.

## Supporting files

- `data/support/site/` contains generated public registries and compressed evidence details read by the site.
- `data/support/research/` holds the catalogue and Splits research used by the build.
- `data/support/local/` is private and untracked. `evidence/` and `annotations/` contain retained Parquet ledgers. `timetree/` contains native trees, checked tip assignments, local ages and the selection report.
- `data/support/cache/` is disposable working space for downloads and expanded test fixtures.

Public exports omit restricted TimeTree observations. The private report and age lookup only apply to the matching selection. With the saved exports and matching NCBI dump, run `PYTHONPATH=scripts python -m annotations.placements` to verify the species crosswalk.

### Recovering files on another machine

The checked-in database locates bulk data in the public `eczech/marin-glm-annotations` dataset and its private companion `eczech/marin-glm-annotations-private`. Both use the same file layout. In `detail_assets`, `path` gives the path under this checkout, `hub_url` pins the exact dataset revision and file, and `sha256` and `bytes` identify the content. `external_url` preserves the upstream source when known. A shared assembly sequence dictionary occupies one file. Release manifests identify every release that uses it. New content-addressed files use two-character checksum subfolders on the Hub. The database keeps each canonical project path and records the exact remote location.

List registered paths, sizes and pinned URLs from a fresh checkout with `python scripts/hub_store.py list`. A prefix narrows the listing, for example `python scripts/hub_store.py list timetree/v6`. To keep a local copy, run `uv run --with huggingface_hub python scripts/hub_store.py restore <path-or-prefix>`. Private files require an account with access. For a one-file analysis, `hub_store.staged_file` supplies the file in a context manager and removes a temporary download as soon as the caller finishes. Copies already under `data/support/local/` are preserved. Site builds can run offline.

For new data, validate the file locally, determine its redistribution terms, then run `uv run --with huggingface_hub python scripts/hub_store.py publish inventory.json`. Each inventory entry supplies `local_path`, `remote_path`, `visibility` (public or private), `sha256`, `bytes` and, when it belongs to one catalog release, `release_id`. Upload in batches that fit the worker's available disk, allowing space for the largest file and its analysis intermediates. The publisher verifies the dataset's visibility and the file's size and checksum at the returned immutable commit. It compares SHA-256 for large-file objects and the locally computed Git blob ID for ordinary files. Upload verification reads metadata only. Commit the updated database to Git before discarding worker staging. Irreplaceable private inputs also have an independent project-local copy.

## Data page

Each row expands into the Divisions. ID and OD include reserved relatives. The species column counts catalog evidence at the selected cutoff. Window and token totals cover derived evaluations and annotated windows for potential training.

### Counting windows

Start a non-overlapping grid at base zero of each chromosome or contig. A window counts once if it overlaps a qualifying annotation from any provider, feature class or strand. Count all bases in that window, including flanking DNA. A short terminal window contributes its actual length.

### Estimating totals

Use direct counts when every provider record at the selected cutoff has a placement decision on the species’ primary assembly. For the other species, start with the previous estimates, which used native coordinates where available and annotation coverage summaries elsewhere. At each width and cutoff, divide the sum of direct counts by the sum of prior estimates for the same species. Apply that ratio separately to windows and tokens, distinguishing species whose source coordinates can be used directly from those that need liftover.

The liftover adjustment uses 13 T2 and 10 T3 species. T1 uses the direct-coordinate adjustment because only one liftover pair is complete. Giant salvinia contributes its direct count. Its two separately deposited subgenomes are combined on the reference, so that gain is omitted from the liftover adjustment. Viruses and species without a selected reference retain their earlier estimates. [Assembly decision](../METHODS.md)

The catalog stores the totals in `window_counts` and the paired comparisons in `window_calibration`, both in `detail_settings`. The baseline comes from `window-estimates.parquet`, produced by `scripts/annotations/window_report.py`. Local inputs and scripts for the adjustment are in `data/support/cache/window-calibration/`.
