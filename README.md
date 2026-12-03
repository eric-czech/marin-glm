# marin-glm

A technical catalogue of genomic language models, papers, benchmark projects, evaluation collections, tasks and protocols.

[Public site](https://eric-czech.github.io/marin-glm/) · [Planning](https://eric-czech.github.io/marin-glm/#view=plan) · [Sources](https://eric-czech.github.io/marin-glm/#view=sources) · [Splits](https://eric-czech.github.io/marin-glm/#view=splits) · [SQLite](data/catalogue.sqlite) · [Authoring JSON](data/catalogue.json)

The primary models are Evo 1, Evo 2, CENO, Carbon, Carbon-X, GENERator, GENERator-v2, BOTANIC-1, NTv3, DeepD, GPN-Star, AIDO.DNA2, Genos-m, PlantCAD2, SpliceAI and SpliceAI2. SpliceAI and SpliceAI2 are supervised specialists. GeneCAD is a PlantCAD2-family annotation adaptation. Additional models and papers document related evaluations and independent benchmark use.

All indexed task definitions and collections have completed source reviews. A review can establish that a publication omits a field or that a release is inaccessible; it cannot supply missing evidence. Those limitations remain explicit. [Resolved fields and source findings](docs/source-review.md) document protocol choices, target identification and dataset consolidation. The catalogue does not rank models; Planning assigns ID/OD policy uses, and record counts are not counts of independent biological assays.

Sources groups Models, Papers and Projects as subpages with compact tables with expandable, directly linkable source records. Project comparisons cover biological tasks, evaluation methods, releases and documented external use; adoption summaries identify the subset actually used. `model_summaries` stores the short comparison fields; `field_evidence` cites architecture, encoding, training data and context separately. Detailed model properties, source limits and task associations remain available in the expanded row.

## Build and verification

```bash
python scripts/build.py
python -m unittest discover -s tests -p 'test_*.py'
python -m http.server 8000
```

Open `http://localhost:8000`, or open [index.html](index.html) directly. The generated page is self-contained and uses no external requests. Ordinary builds require Python 3.10+ and its standard library; research dependencies are not required.

Optional browser checks (`tests/browser.py`, `tests/browser_context.py`, `tests/browser_splits.py`, `tests/browser_catalogue_tables.py`, `tests/browser_plan.py`, `tests/browser_organisms.py`, `tests/browser_sidebar.py`) require Playwright and Chromium. They exercise filters, tables, deep links, citations, marker tooltips, downloads, taxonomy and mobile layout. GitHub Actions rebuilds the catalogue, checks its integrity and verifies the committed page/export.

GitHub Pages serves the repository root. Source, generated HTML and the downloadable database are committed together.

## Record structure

A task is **dataset × prediction target**. Species, cell types, assay tracks, conditions, revisions and scoring procedures are linked variants or protocols. Collection membership is many-to-many. Reused tasks share one identity while retaining different source cohorts, transformations and readouts. PlantCAD2 and BOTANIC-1 maize cell-type accessibility share a target, while their reported chromosome partitions and context protocols remain distinct. Retired duplicate IDs redirect to their replacements.

| Tables | Purpose |
| --- | --- |
| `papers`, `sources`, `evidence`, `field_evidence` | Publication/release identity, exact locators and field-level support. |
| `models`, `model_summaries`, `model_properties`, `model_evaluations`, `model_collection_evaluations` | Model details, task-level execution and separately scoped collection participation. |
| `evaluations`, `tasks`, `evaluation_tasks`, `variants` | Collections, dataset–target identities and source-specific variants. |
| `protocols`, `protocol_field_reviews`, `protocol_metrics`, `counts` | Adaptation, interfaces, explicit interpretations of source-null fields, split/selection rules, metrics and qualified counts. |
| `assay_tracks`, `task_tracks` | Individual released track identities and biological contexts without creating one task per track. |
| `categories`, `task_categories`, `protocol_categories`, `task_outputs`, `task_feature_scopes` | Application, capability, feature and evaluated-output decisions; cited protocol-specific features can be restricted to a population. |
| `training_stages`, `training_groups`, `training_components`, `protocol_training_components`, `protocol_collections` | Shared curriculum/data hierarchy, cited protocol/population assignments and source-specific protocol participation. |
| `source_reviews`, `source_limits` | Completed review scope and precise unreported, unreleased, inaccessible or conflicting fields. |
| `data_resources`, `task_resources`, `evaluation_resources` | Explicit dataset, manifest, code and result links. |
| `project_reviews`, `projects`, `project_summaries`, `project_adoptions` | Dedicated benchmark qualification, cited scope/method comparisons and independent use. |
| `split_strategies`, `split_protocol_strategies`, `split_designs` | Cited split definitions and source-specific protocols. |
| `split_synthesis_*` | Strategy summary table, explanations and primary-source citations. |
| `split_audits`, `split_audit_tasks`, `split_partitions`, `split_comparisons` | Release/cohort scope, denominators and measured separation axes. |
| `split_audit_files`, `split_examples` | File hashes, revisions and illustrative overlapping pairs. |
| `plan_steps`, `evaluation_policies`, `policy_selections` | Planning steps and explicit protocol/variant selections, ID/OD policy use, scope and input preparation. |
| `coverage_nodes`, `coverage_rows`, `coverage_mappings`, `coverage_settings` | Cited taxonomy assignments and simplified presentation. |

[data/schema.sql](data/schema.sql) defines keys and constraints. [data/catalogue.json](data/catalogue.json) is the committed authoring document; the build inserts it into SQLite and queries SQLite to produce the page payload. Research helpers in `scripts/curation/` are authoring operations, not a chain of migrations run during a normal build.

Inspection manifests in `data/*inspections.json` preserve measured counts, checked columns, revisions and hashes. A whole-file hash, a Parquet footer hash, a metadata-column scan and a full sequence scan are different inspections and are identified as such. Raw third-party datasets and full papers are not redistributed. Ignored research caches are unnecessary for building or using the site.

## Evidence and source limits

Evidence attaches separately to definitions, classifications, organisms, variants, protocols, counts and model use. Locators include paper sections/pages, pinned GitHub files and pinned Hugging Face artifacts. Application assignments are cited editorial interpretations of the actual target, not claims of industrial validation.

Task evidence levels describe the evidence inspected:

| Level | Meaning |
| --- | --- |
| Paper and selected artifacts | Specific released data, manifests or evaluation code were inspected. The review states which fields were checked. |
| Paper and methods | The available primary text/procedure defines the task. Data access and omitted fields remain qualified. |
| Source-limited definition | The source reports an evaluation whose assay identity, cohort or procedure cannot be fully resolved from the available material. The claim remains visible with explicit limits. |

These levels are not work queues and are not filter options. `source_reviews` records a completed, dated scope. `source_limits.reason` distinguishes `not-reported`, `not-released`, `access-restricted`, `size-excluded`, `conflicting` and `not-applicable`. A missing manifest is not borrowed from another model because its panel has the same name or size.

Reported, measured and derived counts remain separate, with units and filtering qualifiers. A genome row may contain thousands of gene labels; a variant may have multiple tissue/scorer rows; a released split may precede score eligibility filtering. Counts are not additive across such views.

Data links distinguish **HF/GH data**, **manifests**, **evaluation code** and **results**. A code repository is not presented as a dataset, and a result table is not a released input cohort. Availability and revision are shown in task/collection details.

## Evaluations interface

Evaluations opens in **Coverage**, with **Tasks** and **Collections** as alternate views. Search, Collection, Organism and Genomic feature form the primary filter row. Application, Model capability, Output type and Benchmark project are available under **More filters**. Active secondary filters remain visible as removable chips and a count on the disclosure; shared links reveal their controls automatically. Original-paper model use and subsequent benchmark participation remain in the source associations and exports. Cell selection narrows the same task table. Sorting, pagination, filters and expanded records are retained in URL fragments. CSV exports include every matching task, including off-page results.

Coverage uses four colors for prediction, generation, retrieval/comparison and analysis/diagnostics. Source shapes are ordered as follows:

1. Evo 1 / Evo 2
2. RNAGym / ProteinGym / TraitGym
3. PlantCAD2 / GeneCAD / Botanic-1
4. NT / GUE / GB / GENEB
5. BacBench / DGEB / BGC
6. Other papers / benchmarks

Original Evo attribution takes precedence over collection membership in the shape assignment. Hover or keyboard focus identifies the task, evaluated output, associated collections, papers and models. Protein-only references are hollow; source-limited definitions are faint.

The shared Division / Clade / Organism index defaults to **Clade**, with humans separate and rodents, non-human primates and remaining mammals distinguished. **Model species** expands experimental models and production organisms; **Identified organisms** expands all explicitly resolved organisms without claiming an exhaustive species inventory. Ancestors span rows instead of adding header bands. Common and scientific names, taxonomy links and Taxonomy details retain specificity. Broad source populations stay at their supported ancestor; assay host and sequence origin remain separate. [Definitions and aggregation rules](docs/organism-views.md).

A marker is a task association, not an independent cohort. Species-specific feature restrictions are used where released identities resolve them; otherwise task-level co-annotation does not establish a released species × feature subset. Priority coverage questions are catalogue-relative and do not assert exhaustive absence from every broad panel.

## Splits

Splits surveys random, chromosome, genomic-block, gene/homology, sequence-similarity, mutation-position, taxonomic, donor, condition, temporal and BGC/chemistry separation. Fixed zero-shot cohorts are identified separately from downstream fitting splits. Each source protocol retains its cited rule and fitting layer.

Interactive figures show exact shared strings as a fraction of distinct held-out strings, and held-out windows overlapping training as a fraction of all held-out windows. Counts, denominators, units and source details come from SQLite. These measurements do not by themselves estimate pretraining contamination or score inflation. Searchable release-level checks include observed overlap, negative results on specific axes, size exclusions and unavailable cohorts. Pinned examples, file hashes, HF/GH links and CSV exports support inspection.

[Measurement methods, selected results and limits](docs/splits.md). The optional `python tests/browser_splits.py` checks figures, keyboard interactions, deep links, examples, filters, CSV and mobile layout.

## Outputs and features

Scored output describes what the evaluation measures, independently of the model's native output:

- isolated labels/values or nonpositional vectors;
- sampled position labels;
- dense position labels or quantitative signal profiles;
- matched elements/boundaries or jointly scored structures;
- pairwise/contact outputs;
- sequence generation/recovery, retrieval or diagnostics.

A cell-type vector has no genomic position axis. Dense splice labels do not establish a valid transcript chain. A whole-gene or splice-pattern match does not establish UTR, transcript-end, coding-phase, abundance or all-isoform accuracy unless those are actually scored.

Coverage defaults to twenty-two columns organized as **training stage → data group → training-data component**. Pretraining distinguishes sequence content; midtraining distinguishes natural gene/genomic context and synthetic dependencies; posttraining distinguishes MSA conditioning, functional measurements, cellular/activity conditions and DNA/text instructions. The same definitions and protocol-scoped associations drive Planning. Earlier evaluations remain monitored later without duplicated columns. [Definitions and scientific boundaries](docs/training-data.md).

**Columns: Genomic features** and the Genomic feature filter preserve the biological classifications, including CDS-only versus mixed gene elements, full structures versus individual elements, UTRs, translation boundaries and splice sites/junctions. Output types retain dense/isolated/structured distinctions independently of curriculum stage.

The detailed **Retrieval / context length** feature remains linked to qualifying protocols, with population restrictions. Sequence-only context arms populate midtraining; native functional-track comparisons retain their posttraining measurement columns. Long inputs, embedding-database retrieval and training-context checkpoint comparisons alone do not qualify. [Assignments and exclusions](docs/context-evaluations.md).

The structural-information column includes **AIDO.RNA inverse folding** and **BEACON structural-score imputation**, with papers, model summaries, public data/code links and measured release checks. Structural conditioning, sampled-position scoring and sequence-only RNA benchmarks remain distinct. [Task definitions and release findings](docs/rna-structural-evaluations.md).

[Output audit and source decisions](docs/output-audit.md) explains the important distinctions, including SpliceAI/SpliceAI2, GeneCAD, NTv3, BEND, routing/SAE analyses and sequence diagnostics.

## Provenance and projects

`model_evaluations.provenance` distinguishes `original-paper`, `original-release`, `external-evaluation` and `released-example`. Evo 1 and Evo 2 are separate model/publication records. Later evaluations of Evo 2 do not become original Evo 2 results. The original Evo 2 paper uses DART tasks 1, 2 and 5, not the whole DART suite. Source-specific ClinVar/DMS cohorts and readouts remain separate.

A project must primarily develop a substantial reusable genomic/nucleotide evaluation framework or suite, with documented evaluation/software use by at least **two distinct independent research groups**. Citation-only mentions, wrappers, stars, downloads and author-run leaderboards do not meet that rule. Shared benchmark authorship does not count as independent adoption. This is an inclusion rule, not a quality ranking.

Adoption records specify release, subset, modality and adaptation. A project may contain multiple collections; a useful collection need not qualify as a project. Adoption-evidence papers do not automatically expand the primary model scope.

## Queries

```sql
-- Original Evo 2 use, distinct from later evaluations of Evo 2.
SELECT DISTINCT t.id, t.name, p.name AS protocol
FROM model_evaluations m JOIN tasks t ON t.id=m.task_id
LEFT JOIN protocols p ON p.id=m.protocol_id
WHERE m.model_id='evo2' AND m.provenance='original-paper';

-- Exact data resources and their release/availability.
SELECT t.name, r.title, r.kind, r.host, r.revision, r.availability, r.url
FROM tasks t JOIN task_resources l ON l.task_id=t.id
JOIN data_resources r ON r.id=l.resource_id;

-- Source limits, not unfinished catalogue work.
SELECT entity_table, entity_id, field, reason, detail
FROM source_limits;
```

Original repository code and catalogue prose are MIT-licensed. Referenced papers, datasets and code retain their respective terms.

## Planning and navigation

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) is the first tab and default page. It contains **1. Define evaluation policy**, linked from the Contents sidebar. The condensed matrix uses the default Evaluations projection and adds dashed ID outlines for development monitoring and solid OD outlines for held-out task/assay reporting. The policy selects exactly ten dataset–target tasks (seven ID, three OD), each restricted to its stated source protocol and variant. BRCA2 is OD and requires upstream input preparation; this is not another selection category. The summary counts covered organism-group / training-data combinations, distinct selected tasks by ID/OD and input-preparation requirements. [Selection definitions and release scope](docs/evaluation-policy.md).

Sources contains Models, Papers and Projects; Splits separates Contamination checks, Splitting strategies and Release-level checks. All six main sections use a collapsible Contents sidebar. It lists pages, shows the active page’s outline and highlights the current heading as you scroll. On narrow screens, Contents opens above the page. Older model, paper, project and split-detail URLs remain supported.
