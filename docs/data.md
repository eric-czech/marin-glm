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

The four rows use the primary species in Taxonomy. ID and OD each include all reserved relatives. The two remaining groups are species outside every reservation radius according to TimeTree and species without a TimeTree match. A species with no qualifying annotation contributes zero. Published evaluations supply no windows. Potential training is a size estimate for annotated DNA only.

### Choosing a reference assembly

An assembly is a particular build of a species’ genome. Each annotation locates a feature by sequence name and coordinates within that build. For the Data page, the selected assembly serves as the species’ reference for placing and counting windows. Providers can contribute different annotations on the same reference.

We rank assemblies that carry qualifying annotations for the species. The strict and broad cutoffs are T1 and T1–2 for reserved species, and T1–2 and T1–3 for potential training species. The criteria below are applied in order.

1. Prefer an assembly with at least one feature class at the strict cutoff. This keeps the species represented when the reader switches to stricter evidence.
2. Among the remaining candidates, prefer the assembly with the most distinct feature classes at the broad cutoff, counting across providers.
3. If tied, prefer the assembly with more classes at the strict cutoff.
4. For a remaining tie, prefer a RefSeq assembly accession (`GCF_`). If still tied, take the last assembly identifier in lexicographic order to make the choice reproducible.

For example, climbing fern (*Lygodium microphyllum*) is an ID species. On `GCF_053477565.2`, CDS and introns have T1 evidence, and nine classes have T1–2 evidence. On the FernBase v1.1.9 build, CDS and introns have T2 evidence only. The first criterion selects `GCF_053477565.2`.

The choice stays fixed across cutoffs and window sizes. Treat explicit provider aliases, unambiguous build names and paired GenBank/RefSeq accessions with a matching numeric stem and build name as the same reference for estimation. Include every qualifying provider mapped to that reference. The page counts how many species have a qualifying class only on a different assembly. The alternative shown on the page ranks class breadth first. A second sensitivity calculation prefers the largest measured lower bound on bases at 131,072 bp.

### Counting and estimation

**Target counts.** Start a grid at zero on each chromosome or contig. Take the union of occupied tiles over providers, features, strands and isoforms. Count every positive tile once. Count all its bases, including flanking DNA, and truncate at the end of the contig. Different loci and different species count separately even if their sequences are identical.

**Estimation.** Most bulk releases retained class totals and no window IDs. Use measured unions when the local records cover the reference and its sequence names and lengths agree. A lower bound on sequence length still allows counting examples when the coordinates are known. For other cases, use complete 2,048- and 131,072-bp counts to establish minimum coverage. For example, one 8,192-bp window can contain at most four distinct 2,048-bp tiles. Take the strongest such bound across the sources. Local subsets can raise the minima.

Estimate the additional coverage from 16 nearby measured profiles, weighted by inverse squared distance with a small constant. A profile summarizes the amount and density of annotation, hits at both stored grid sizes, relative coverage of the feature groups, repeated coverage and the organism group. Identical class-count profiles contribute once. The responses are observed multiples of the minima for windows and bases separately. Enforce nesting across cutoffs and widths, measured lower bounds and available assembly limits. Viruses lack a local calibration sample. For them, approximate a densely annotated sequence with one additional half-tile of 1,024 bp beyond the minimum. This assumption is especially weak for segmented genomes.

### Checks on the largest uncertainties

**Fragmented assemblies.** A short contig with a qualifying annotation contributes one example even if it is far shorter than the requested window. We checked assembly sizes and scaffold counts for 460 references. In a sample of potential training species, we drew references in proportion to estimated window count or token volume and applied the physical limits of each assembly. At 1,048,576 bp, this reduced estimated window counts by 11% for species with a TimeTree match and 16% for those without one. Estimated tokens fell by about 5% in each group. These percentages describe the sampled species. The published totals apply the corrections to the individual assemblies we checked.

**Large evaluation genomes.** We independently recounted overlapping annotations on the chosen references for four species that contributed heavily to the ID or OD estimate. The table gives billions of single-base tokens at T1–2 and 1,048,576 bp.

| Species | Split | Estimated tokens before check | Tokens counted directly |
|---|---|---:|---:|
| Great crested newt | ID | 17.82B | 17.52B |
| Smooth newt | OD | 17.60B | 17.92B |
| Chinese pine | OD | 19.89B | 23.21B |
| Climbing fern | ID | 4.91B | 4.63B |

The Data page uses the direct counts at both evaluation cutoffs and all three window sizes. For human and mouse, local annotations supplied lower bounds and primary chromosome lengths supplied upper bounds.

**Reference choice.** At 131,072 bp and the default cutoffs, prioritizing class coverage when choosing a reference increased estimated tokens by 0.1% for evaluations and 0.6% for potential training. The effect on class representation was larger. In 124 of the 608 evaluation species with qualifying annotations, at least one class appeared only on another assembly.

**Error on held-out clades.** Eight folds held out entire project clades. Among 3,869 profiles with known lengths, the sum of absolute prediction errors divided by the sum of measured values was 2.7%, 6.7% and 30% for window counts and 2.6%, 3.0% and 9.0% for tokens, in order of increasing width. Profiles can share species. These results describe the measured sample before targeted corrections.

### Storage and recalculation

Two entries in `detail_settings` retain the results and evidence. `window_counts` contains the table, minima and alternative-reference totals. `window_checks` records the recounts, the physical limits used for each checked reference and their provenance. One unrecognized sequence label in the local human subset is recorded separately.

For local recalculation, set `PYTHONPATH=scripts` and run `python -m annotations.window_sample`, `python -m annotations.window_estimates` and `python -m annotations.window_report` with NumPy, PyArrow and SciPy. Per-species decisions and estimates are in `data/support/local/window-estimates.parquet`. Calibration and comparison data are in `data/support/cache/`. Review `window_counts.json` there before updating the corresponding database setting.
