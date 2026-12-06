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

## Data page

The four rows use the primary species in Taxonomy. ID and OD each include all reserved relatives. The two remaining groups are species outside every reservation radius according to TimeTree and species without a TimeTree match. A species with no qualifying annotation contributes zero. Published evaluations supply no windows. Potential training is a size estimate for annotated DNA only.

**One reference per species.** Prefer a build with evidence at the stricter cutoff (T1 for evaluation, T1–2 for potential training). Then prefer the most classes at the broader cutoff, then the most at the stricter cutoff. Break ties by RefSeq accession, then by accession string. This keeps the same build for both thresholds and all widths. Include every qualifying release on it. Treat explicit provider aliases, unambiguous build names and matching GenBank/RefSeq accession stems with the same build name as the same reference for estimation. Other builds are never added. No coordinates are lifted. The alternative shown on the page ranks class breadth first. A second sensitivity calculation prefers the largest measured lower bound on bases at 131,072 bp.

**Target counts.** Start a grid at zero on each chromosome or contig. Take the union of occupied tiles over providers, features, strands and isoforms. Count every positive tile once. Count all its bases, including flanking DNA, and truncate at the end of the contig. Different loci and different species count separately even if their sequences are identical.

**Estimation.** Most bulk releases retained class totals and no window IDs. Use measured unions when the local records cover the reference and its sequence names and lengths agree. A lower bound on sequence length still allows counting examples when the coordinates are known. For other cases, use complete 2,048- and 131,072-bp counts to establish minimum coverage. For example, one 8,192-bp window can contain at most four distinct 2,048-bp tiles. Take the strongest such bound across the sources. Local subsets can raise the minima.

Estimate the additional coverage from 16 nearby measured profiles, weighted by inverse squared distance with a small constant. A profile summarizes the amount and density of annotation, hits at both stored grid sizes, relative coverage of the feature groups, repeated coverage and the organism group. Identical class-count profiles contribute once. The responses are observed multiples of the minima for windows and bases separately. Enforce nesting across cutoffs and widths, measured lower bounds and available assembly limits. Viruses lack a local calibration sample. For them, approximate a densely annotated sequence with one additional half-tile of 1,024 bp beyond the minimum. This assumption is especially weak for segmented genomes.

**Checks.** Eight folds held out entire project clades. Among 3,869 profiles with known lengths, the sum of absolute prediction errors divided by the sum of measured values was 2.7%, 6.7% and 30% for window counts and 2.6%, 3.0% and 9.0% for tokens, in order of increasing width. Profiles can share species. These are sample diagnostics before targeted corrections. They do not give confidence intervals for all species. Few local unions cover several providers. Short contigs can make the count of long examples especially uncertain.

**Storage.** Two entries in `detail_settings` retain the results and evidence. `window_counts` contains the table, minima and alternative-reference totals. `window_checks` records direct counts for two newts, Chinese pine and climbing fern, measured subsets and primary chromosome limits for human and mouse, and NCBI assembly sizes and scaffold counts for 460 references. In a small sample of potential training species drawn in proportion to estimated volume, enforcing physical limits reduced the 1,048,576-bp window estimates by 11% outside the radii and 16% among unmapped species. Token estimates fell by about 5% in each group. These are average relative changes in the sample. We apply limits only when measured for that reference. One unrecognized sequence label in the local human subset is recorded separately. The site rebuild needs neither network access nor local ledgers.

For local recalculation, set `PYTHONPATH=scripts` and run `python -m annotations.window_sample`, `python -m annotations.window_estimates` and `python -m annotations.window_report` with NumPy, PyArrow and SciPy. Per-species decisions and estimates are in `data/support/local/window-estimates.parquet`. Calibration and comparison data are in `data/support/cache/`. Review `window_counts.json` there before updating the corresponding database setting.
