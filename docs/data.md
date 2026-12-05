# Project data

The reviewed core lives in `data/project.sqlite.gz`. SQL schema and constraints are in `data/schema.sql`. A normal site build uses the snapshot in memory. It neither refreshes external sources nor modifies a working copy.

## Working locally

Run `python scripts/project.py checkout` to unpack `data/project.sqlite`. Edit it with SQLite and foreign keys enabled. Review changed records before running `python scripts/project.py commit` to validate and pack. The companion base checksum prevents accidental commits against another snapshot. Git cannot merge the database. Fast-forward from main before editing and reapply data edits if the base has changed. Never overwrite a working copy containing unpublished edits. Run `python scripts/build.py` before publishing. Site-only edits require no database commit.

## Core tables

The 20 unprefixed tables hold authoritative identities, relationships, measurements and decisions. Together they answer which species and features we can study, how strong the evidence is, which tests are selected and which data may enter training.

| Area | Tables | What belongs here |
|---|---|---|
| [Taxonomy](project-taxonomy.md) | `branches`, `clades`, `species` | Parent links, stable clade IDs and one assignment per NCBI species ID. |
| Annotation targets and origins | `functional_classes`, `assemblies`, `providers`, `releases` | Tensor indices, coordinate references and versioned evidence sources. |
| Annotation quality and coverage | `evidence_tiers`, `annotation_decisions`, `annotation_evidence` | Tier definitions, provider-specific decisions with their basis, and counts per release, feature and tier. |
| Holdouts | `holdout_policies`, `holdouts` | Exclusion policy, reserved species, focal species, role, inherited radius in millions of years and optional supplemental features. |
| Training | `training_policies`, `training_decisions`, `training_mixtures` | Stage defaults, exceptions and planned or actual manifest links. An empty mixture table means no training set has been specified. |
| Published tests | `evaluations`, `tasks`, `evaluation_tasks`, `task_targets`, `evaluation_selections` | Collections, prediction targets, membership, organism and feature scope, and selected species/protocol slices. |

Two views simplify recurring joins. `branch_clades` lists all descendant clades of each branch. `annotation_coverage` returns one species and feature with the best tier, best tier with counted windows, and separate flags for T4 and unresolved evidence.

## Supporting tables

For Planning, the `evaluation_feature_map` key in `detail_settings` holds one rule per Evaluations column. Each rule lists possible functional classes, a match type and a short explanation. The build uses the species and feature assignments from the Evaluations matrix. Optional `planning_task_notes` document scoring details, confirmed components of broad labels and test-file observations. They can add subtype information but cannot suppress a direct match. The build checks each run in `evaluation_selections` against the mapped task, species and class, then exports [the projection](../data/support/site/planning-features.json). See [coverage rules](evaluation-policy.md).

The 21 `detail_` tables share the same SQLite file and foreign keys. The prefix indicates a supporting role, independent of importance, evidence quality and retention.

| Area | Table names after `detail_` |
|---|---|
| External mapping and site configuration | `ncbi_taxa`, `ncbi_clade_rules`, `settings` |
| Evidence provenance and stored files | `transfers`, `assets`, `documents`, `citations`, `field_citations`, `resources` |
| Published research | `papers`, `models`, `model_runs`, `projects`, `project_reviews` |
| Published test specifics | `protocols`, `variants`, `populations`, `evaluation_categories` |
| Catalog review | `reviews`, `limitations`, `findings` |

The selected protocol ID is a core decision. The published procedure and its metrics live in `detail_protocols`. Provider grading rules remain in core because they determine which measurements qualify. Documented donor species live in `detail_transfers`. A missing donor record leaves transfer status unknown.

Schema v4 replaces `species.unit` with `clade_id` and uses `ncbi_taxid` throughout. Other species references use `species_ncbi_taxid`, `focal_ncbi_taxid` or `donor_ncbi_taxid` where needed. Rebase older local SQL and working copies before publishing changes. Historical catalog row keys in `task_targets` preserve source scope. For clade analyses join `species_ncbi_taxid` to `species.ncbi_taxid`. Broad populations and synthetic material can have no species assignment.

Missing means unknown. Bounded counts are marked. Supporting records use the `detail_` prefix. Short lists attached to one parent use JSON columns. The catalog adapter expands those lists into an in-memory validation database to keep historical foreign-key and scope checks. This database is disposable.

## Adding evidence

Keep a record only if it changes a decision, identifies a source or supports a count. Keep unusable feature claims as T4 with a reason, or as unresolved when the evidence cannot establish a tier. Discard failed download logs, trial joins and intermediate exports.

1. Review the species assignment and all holdout radii first. Record the provider, producer, release, coordinate system, primary URL and any shared origin. Use existing decision IDs where possible. A new decision needs an explanation and a reference.
2. Keep original IDs, coordinates, flags and decisions in Parquet. Use `scripts/annotations/ingest.py` (`append_release`) for a new reviewed asset. Decisions must exist with the correct provider and feature scope. Repeated release IDs fail. A new scientific criterion needs a new rule ID and version. Retain earlier evidence and review superseded releases explicitly.
3. With the local assets present, refresh reference unions with `overlap.combine` and training distances with `distance.compare`. Pass the private ages returned by the latter to `distance.write_local`. The local app ignores a file with a mismatched fingerprint. Validate, pack, rebuild the site and run the tests. Compare changes in coverage and holdout membership before committing to Git.

The compressed snapshot includes editorial judgments. Scripts do not reconstruct missing research. `python scripts/annotations/verify.py` independently rereads the local assets, checks their hashes and recounts the current summaries. The prior snapshot and one-time migration are in Git history. Training policies describe eligibility. The separate planned and used manifest fields are empty until training inputs are actually chosen.

## Holdout planning

Schema 5 keeps the same 20 core tables. In `holdouts`, a species owns its reservation if `ncbi_taxid = focal_ncbi_taxid`. Other rows inherit that owner’s role, radius and widening flag. Only a relative with a nonempty `supplemental_features` object joins the test panel. Each entry maps a feature ID to the first evaluation tier with sufficient coverage. The owner’s radius alone defines its exclusion. The manifest exports this object as JSON.

In `species.context`, `placed` records acceptance of a species tip and `genome` marks the dated DNA pool **before** reservations. Filter out every row in `holdouts` for either stage. The `reviewed` column identifies the detailed evidence inventory. An unreviewed relative can still be reserved. The optional `tipReview` flag explains exceptions. The atlas in `detail_settings` contains derived clade and donor comparisons. No numerical ages or trees enter the snapshot.

Private TimeTree files live under `data/support/local/timetree/`. The `v6/` directory contains compressed native Newick exports for five groups, the pruned backbone with its request and actual tip names, a verified tip-to-TaxID map and file hashes. The [TimeTree species download](https://timetree.org/) group IDs were 2 for Bacteria, 22193 for Archaea, 211973 for Metazoa, 27019 for Viridiplantae and 402008 for Fungi. The large [NCBI taxdump](https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump.tar.gz) is disposable. The backbone joins complete, disjoint sets of shared anchors from the same synthesis. NCBI contributes identity only.

With local data, `PYTHONPATH=scripts python -m annotations.placements` checks the saved crosswalk against the matching dump in `data/support/cache/clock/taxdump.gz`. The date lookup itself needs only the private exports and verified crosswalk. `PYTHONPATH=scripts python -m annotations.selection` writes proposals to the private directory without changing the database. `distance.compare` refreshes the reviewed plan and rejects an unreviewed change to reservations or supplements. Run `python scripts/annotation_report.py` for the local distance report. A public site rebuild requires none of these private files.

## Supporting files

- `data/support/site/` holds generated public registry exports.
- `data/support/research/catalog/` holds cited inspections, historical row context and two compressed assay-track tables. The current row layouts are generated from the taxonomy. `data/support/research/splits/` holds four collections with nested measurements and synthesis, plus their original cited evidence files.
- `data/support/local/` contains persistent private data, including TimeTree trees and ages, and local intervals. Excluded from Git. Back up this directory if the originals cannot be recovered.
- `data/support/cache/` is disposable. Test fixtures and proposals generated by historical authoring helpers stay here.

Public files must exclude restricted observations and local paths outside the project. Only the loopback or file edition reads the local age file.

Current placements live in `local/evidence/<provider>/<release>.parquet`, compressed with Zstandard. Each row has a placement or model identifier, method, native support fields and reference sequence. The parallel `start`, `end`, `feature` and `decision` lists describe zero-based, half-open intervals in that record. Bad coordinates may survive only as withheld records. A placement can have different decisions for different features. A sheet row or file line identifies assays that lack stable record IDs.

`local/annotations/` holds earlier normalized intervals and the versioned RefSeq status subset. For derived interval tracks without native multiplicity, the snapshot still references those normalized files. `local/reviews/evidence-tiers/` holds the compact provider investigation and accession support. `local/timetree/` holds the trees, private age file and HTML distance report. Refresh the report with `python scripts/annotation_report.py`. `local/archives/` holds prior inventory and pilot inputs. Consult `detail_assets` for the current ledger for each release.

In RefSeq placement support, the suffix after the accession status encodes structured comments. R and V indicate reviewed and validated, J means all introns supported in one sample, C means an exon combination, F means full length, and 5 or 3 marks end completeness. A period indicates no such flag, a question mark an unavailable record and a dash an accession outside the lookup subset. Native escaped GFF attributes remain in the ledger. Decisions use project and feature context, never agreement with an independent provider.
