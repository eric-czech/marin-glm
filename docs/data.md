# Project data

The reviewed core lives in `data/project.sqlite.gz`. SQL schema and constraints are in `data/schema.sql`. A normal site build uses the snapshot in memory. It neither refreshes external sources nor modifies a working copy.

## Working locally

Run `python scripts/project.py checkout` to unpack `data/project.sqlite`. Edit it with SQLite and foreign keys enabled. Review changed records before running `python scripts/project.py commit` to validate and pack. The companion base checksum prevents accidental commits against another snapshot. Git cannot merge the database. Fast-forward from main before editing and reapply data edits if the base has changed. Never overwrite a working copy containing unpublished edits. Run `python scripts/build.py` before publishing. Site-only edits require no database commit.

## Starting points

| Table | Meaning of a row |
|---|---|
| species | One NCBI species ID. Cellular membership is the unit ID. The reviewed flag identifies the detailed inventory. |
| taxon_groups | One branch, comparison group or exclusive unit. The level and ID form the key. |
| functional_classes | One classifier output, with its tensor index. Neutral has no positive annotation track. |
| providers, releases, assemblies | Distribution project, versioned evidence track, and species-specific coordinate namespace. |
| annotation_evidence | One feature and evidence category on one release. The context lists the rules applied and how the counts were obtained. Window counts require complete 2,048 bp tiles. Regions on different references are never summed. |
| annotation_decisions | Reviewed criteria and supporting references. |
| annotation_coverage | One species and feature. Category flags can overlap. |
| detail_assets | File within the project, access, byte length, SHA-256 and release link where applicable. |
| detail_transfers | A documented transfer for a release and feature, with donor species, scope and citation. A missing record leaves transfer status unknown. |
| detail_window_overlap | Counts of Curated-only, shared and Predicted-only tiles within a release. Verified cross-provider unions and nearest training candidates are stored in species context. |
| holdouts | One excluded species with its focal ID and policy. The radius is in millions of years. |
| training_policies, training_decisions, training_mixtures | Stage defaults, exceptions and optional planned/actual manifests. Empty selections mean no mixture has been specified. |
| evaluations, evaluation_tasks, tasks, protocols | Published collections, their membership, prediction targets and test procedures. |
| task_targets | Cited population and feature scope. A missing species ID can represent a broad population or synthetic material. |
| evaluation_categories, evaluation_selections | Published task vocabulary and selected species/protocol slices, including their Planning columns. |
| models, papers, projects, citations | Research entities and supporting evidence. |
| settings | Small registries, dates, selection summaries and editorial choices. |

Missing means unknown. Bounded counts are marked. Supporting records use the `detail_` prefix. Short lists attached to one parent use JSON columns. The catalog adapter expands those lists into an in-memory validation database to keep historical foreign-key and scope checks. This database is disposable.

## Adding evidence

Keep a record only if it changes a decision, identifies a source or supports a count. Keep unusable feature claims as Other with a reason. Discard failed download logs, trial joins and intermediate exports.

1. Review the species assignment and all holdout radii first. Record the provider, producer, release, coordinate system, primary URL and any shared origin. Use existing decision IDs where possible. A new decision needs an explanation and a reference.
2. Use `scripts/annotations/intervals.py` to count and save interval data when available. In a transaction on the working copy, use `scripts/annotations/ingest.py` (`insert`) to append the reviewed release. Repeated identities fail. A changed release gets a new identity. Explicitly review the status of superseded evidence.
3. With the local assets present, refresh reference unions with `overlap.combine` and training distances with `distance.compare`. The latter returns private ages for `annotation-ages.js`. Keep them local. Validate, pack, rebuild the site and run the tests. Compare changes in coverage and holdout membership before committing to Git.

The migration in `scripts/annotations/review.py` is restricted to its original input snapshot. Regular updates retain earlier judgments. Training policies describe eligibility. The separate planned and used manifest fields are empty until training inputs are actually chosen.

## Supporting files

- `data/support/site/` holds generated public registry exports.
- `data/support/research/catalog/` holds cited inspections, historical row context and two compressed assay-track tables. The current row layouts are generated from the taxonomy. `data/support/research/splits/` holds four collections with nested measurements and synthesis, plus their original cited evidence files.
- `data/support/local/` contains persistent private data, including TimeTree trees and ages, and local intervals. Excluded from Git. Back up this directory if the originals cannot be recovered.
- `data/support/cache/` is disposable. Test fixtures and proposals generated by historical authoring helpers stay here.

Public files must exclude restricted observations and local paths outside the project. Only the loopback or file edition reads the local age file.

Local annotations use compressed Parquet with zero-based, half-open coordinates. Each row has sequence, length, a lower-bound flag, feature, start, end, strand and evidence basis. Generic model calls can receive a provider-specific Predicted rule during import. Excluded rows may contain invalid coordinates. The RefSeq status subset retains versioned accessions. `local/timetree/` holds divergence inputs and the local display file. Run `python scripts/annotation_report.py` to refresh the private HTML distance report there. `local/archives/` holds compact inventory inputs and the earlier pilot.
