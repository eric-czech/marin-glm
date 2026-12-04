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
| evidence_tiers | Four ordinal IDs, definitions and provider examples shared with the site. |
| annotation_evidence | One release, feature and exact tier, or null if unresolved. Native placements, distinct intervals, exact and cumulative tile counts. Context stores rule counts and examples. Reported quantities retain their original units. |
| annotation_decisions | Rule ID, version, status, nullable tier, reviewed provider and feature scope, rationale and citation. The release records the originating method and input references. |
| annotation_coverage | One species and feature. Best tier, best tier with a counted window, and separate flags for T4 and unresolved evidence. |
| detail_assets | File within the project, access, byte length, SHA-256 and release link where applicable. |
| detail_transfers | A documented transfer for a release and feature, with donor species, scope and citation. A missing record leaves transfer status unknown. |
| holdouts | One excluded species with its focal ID and policy. The radius is in millions of years. |
| training_policies, training_decisions, training_mixtures | Stage defaults, exceptions and optional planned/actual manifests. Empty selections mean no mixture has been specified. |
| evaluations, evaluation_tasks, tasks, protocols | Published collections, their membership, prediction targets and test procedures. |
| task_targets | Cited population and feature scope. A missing species ID can represent a broad population or synthetic material. |
| evaluation_categories, evaluation_selections | Published task vocabulary and selected species/protocol slices, including their Planning columns. |
| models, papers, projects, citations | Research entities and supporting evidence. |
| settings | Small registries, dates, selection summaries and editorial choices. |

Missing means unknown. Bounded counts are marked. Supporting records use the `detail_` prefix. Short lists attached to one parent use JSON columns. The catalog adapter expands those lists into an in-memory validation database to keep historical foreign-key and scope checks. This database is disposable.

## Adding evidence

Keep a record only if it changes a decision, identifies a source or supports a count. Keep unusable feature claims as T4 with a reason, or as unresolved when the evidence cannot establish a tier. Discard failed download logs, trial joins and intermediate exports.

1. Review the species assignment and all holdout radii first. Record the provider, producer, release, coordinate system, primary URL and any shared origin. Use existing decision IDs where possible. A new decision needs an explanation and a reference.
2. Keep original IDs, coordinates, flags and decisions in Parquet. Use `scripts/annotations/ingest.py` (`append_release`) for a new reviewed asset. Decisions must exist with the correct provider and feature scope. Repeated release IDs fail. A new scientific criterion needs a new rule ID and version. Retain earlier evidence and review superseded releases explicitly.
3. With the local assets present, refresh reference unions with `overlap.combine` and training distances with `distance.compare`. The latter returns private ages for `annotation-ages.js`. Keep them local. Validate, pack, rebuild the site and run the tests. Compare changes in coverage and holdout membership before committing to Git.

The compressed snapshot includes editorial judgments. Scripts do not reconstruct missing research. `python scripts/annotations/verify.py` independently rereads the local assets, checks their hashes and recounts the current summaries. The prior snapshot and one-time migration are in Git history. Training policies describe eligibility. The separate planned and used manifest fields are empty until training inputs are actually chosen.

## Supporting files

- `data/support/site/` holds generated public registry exports.
- `data/support/research/catalog/` holds cited inspections, historical row context and two compressed assay-track tables. The current row layouts are generated from the taxonomy. `data/support/research/splits/` holds four collections with nested measurements and synthesis, plus their original cited evidence files.
- `data/support/local/` contains persistent private data, including TimeTree trees and ages, and local intervals. Excluded from Git. Back up this directory if the originals cannot be recovered.
- `data/support/cache/` is disposable. Test fixtures and proposals generated by historical authoring helpers stay here.

Public files must exclude restricted observations and local paths outside the project. Only the loopback or file edition reads the local age file.

Current placements live in `local/evidence/<provider>/<release>.parquet`, compressed with Zstandard. Each row has a placement or model identifier, method, native support fields and reference sequence. The parallel `start`, `end`, `feature` and `decision` lists describe zero-based, half-open intervals in that record. Bad coordinates may survive only as withheld records. A placement can have different decisions for different features. A sheet row or file line identifies assays that lack stable record IDs.

`local/annotations/` holds earlier normalized intervals and the versioned RefSeq status subset. For derived interval tracks without native multiplicity, the snapshot still references those normalized files. `local/reviews/evidence-tiers/` holds the compact provider investigation and accession support. `local/timetree/` holds the trees, private age file and HTML distance report. Refresh the report with `python scripts/annotation_report.py`. `local/archives/` holds prior inventory and pilot inputs. Consult `detail_assets` for the current ledger for each release.

In RefSeq placement support, the suffix after the accession status encodes structured comments. R and V indicate reviewed and validated, J means all introns supported in one sample, C means an exon combination, F means full length, and 5 or 3 marks end completeness. A period indicates no such flag, a question mark an unavailable record and a dash an accession outside the lookup subset. Native escaped GFF attributes remain in the ledger. Decisions use project and feature context, never agreement with an independent provider.
