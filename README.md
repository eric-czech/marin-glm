# marin-glm

Genomic annotation evidence and published evaluations, organized by species. A species appears when it has at least one usable T1–T3 interval on an identified reference or belongs to a published evaluation. The project selects whole species for development (ID) and final evaluation (OD).

[Public site](https://eric-czech.github.io/marin-glm/) · [Project methods](METHODS.md) · [Derived Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&evalView=derived) · [Sources](https://eric-czech.github.io/marin-glm/#view=sources) · [Reports](https://eric-czech.github.io/marin-glm/#view=reports)

The primary models are Evo 1, Evo 2, CENO, Carbon, Carbon-X, GENERator, GENERator-v2, BOTANIC-1, NTv3, DeepD, GPN-Star, AIDO.DNA2, Genos-m, PlantCaduceus (PlantCAD1), PlantCAD2, SpliceAI and SpliceAI2. SpliceAI and SpliceAI2 are supervised specialists. GeneCAD is a PlantCAD2-family annotation adaptation. Additional models and papers document related evaluations and independent benchmark use.

All indexed task definitions and collections have completed source reviews. A review can establish that a publication omits a field or that a release is inaccessible; it cannot supply missing evidence. Those limitations remain explicit. [Resolved fields and source findings](docs/source-review.md) document protocol choices, target identification and dataset consolidation. The catalogue does not rank models; Derived Evaluations marks ID and OD selections, and record counts are not counts of independent biological assays.

Sources groups Models, Papers and Projects as subpages with compact tables with expandable, directly linkable source records. Project comparisons cover biological tasks, evaluation methods, releases and documented external use; adoption summaries identify the subset actually used. `model_summaries` stores the short comparison fields; `field_evidence` cites architecture, encoding, training data and context separately. Detailed model properties, source limits and task associations remain available in the expanded row.

## Build and verification

```bash
python -m pip install -r requirements-build.txt
python scripts/build.py
python -m http.server 8000 --bind 127.0.0.1
```

Open `http://localhost:8000`, or open [index.html](index.html) directly. Keep `index.html` and `data/support/site/evidence/` together. A modern browser with `DecompressionStream` loads the overview on entry and provider details on demand. Ordinary builds use Python 3.11 or newer and the packages in [requirements-build.txt](requirements-build.txt).

For full validation install PyArrow and NumPy, run `python scripts/build.py --test-data`, then `python -m unittest discover -s tests -p 'test_*.py'`. Test fixtures are disposable and live under `data/support/cache/`. The annotation parser tests use C++17 and zlib. Browser checks require Playwright and Chromium. CI verifies the snapshot, site and public registries.

## Record structure

The [compressed project database](data/project.sqlite.gz) is authoritative. It also records the pinned Hugging Face locations and checksums of bulk release files. [Finding and restoring data on another machine](docs/data.md#recovering-files-on-another-machine). See the [data dictionary](docs/data.md) and [schema](data/schema.sql). GitHub Pages serves the generated HTML, evidence detail files and public registries. One task corresponds to a dataset and prediction target. Variants and protocols retain sample, split and scoring details. Source-specific field names below also describe the expanded in-memory representation used by older research scripts.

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
3. PlantCAD1/2 / GeneCAD / Botanic-1
4. NT / GUE / GB / GENEB
5. BacBench / DGEB / BGC
6. Other papers / benchmarks

Original Evo attribution takes precedence over collection membership in the shape assignment. Hover or keyboard focus identifies the task, evaluated output, associated collections, papers and models. Protein-only references are hollow; source-limited definitions are faint.

The [Taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy) uses Domain → Division → Branch → Taxon → Species. Annotations and Public Evaluations default to **Species + Taxon**. Human, mouse, maize, rice, Arabidopsis, tomato, soybean and E. coli have individual rows when present. Remaining species stay within their taxon. **Taxon** shows one row per represented taxon. **Branch** groups taxa and expands to show them. Derived Evaluations defaults to **Species** and keeps ID and OD counts separate in grouped rows. The three matrices share the same [row rules](docs/organism-views.md).

A marker is a task association, not an independent cohort. Species-specific feature restrictions are used where released identities resolve them; otherwise task-level co-annotation does not establish a released species × feature subset. Priority coverage questions are catalogue-relative and do not assert exhaustive absence from every broad panel.

## Reports

[Evo 1 and Evo 2 Evaluation Coverage](https://eric-czech.github.io/marin-glm/#view=reports&report=evo-coverage) shows what Evo evaluated and released, alongside public evaluations and coverage that can be built from existing annotations.

[Genomic Benchmark Split Strategies](https://eric-czech.github.io/marin-glm/#view=reports&report=splits) surveys random, chromosome, genomic-block, gene/homology, sequence-similarity, mutation-position, taxonomic, donor, condition, temporal and BGC/chemistry separation. Fixed zero-shot cohorts are identified separately from downstream fitting splits. Each source protocol retains its cited rule and fitting layer.

Interactive figures show exact shared strings as a fraction of distinct held-out strings, and held-out windows overlapping training as a fraction of all held-out windows. Counts, denominators, units and citations come from the [Splits research files](data/support/research/splits). These measurements do not by themselves estimate pretraining contamination or score inflation. Searchable release-level checks include observed overlap, negative results on specific axes, size exclusions and unavailable cohorts. Pinned examples, file hashes, HF/GH links and CSV exports support inspection.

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

Coverage defaults to twenty-two columns organized as **training stage → data group → training-data component**. Pretraining distinguishes sequence content; midtraining distinguishes natural gene/genomic context and synthetic dependencies; posttraining distinguishes MSA conditioning, functional measurements, cellular/activity conditions and DNA/text instructions. Derived Evaluations preserves protocol scope and uses the separate functional class registry. Earlier evaluations remain monitored later without duplicated columns. [Definitions and scientific boundaries](docs/training-data.md).

**Columns: Genomic features** and the Genomic feature filter preserve the biological classifications, including CDS-only versus mixed gene elements, full structures versus individual elements, UTRs, translation boundaries and splice sites/junctions. Output types retain dense/isolated/structured distinctions independently of curriculum stage.

The detailed **Retrieval / context length** feature remains linked to qualifying protocols, with population restrictions. Sequence-only context arms populate midtraining; native functional-track comparisons retain their posttraining measurement columns. Long inputs, embedding-database retrieval and training-context checkpoint comparisons alone do not qualify. [Assignments and exclusions](docs/context-evaluations.md).

The structural-information column includes **AIDO.RNA inverse folding** and **BEACON structural-score imputation**, with papers, model summaries, public data/code links and measured release checks. Structural conditioning, sampled-position scoring and sequence-only RNA benchmarks remain distinct. [Task definitions and release findings](docs/rna-structural-evaluations.md).

[Output audit and source decisions](docs/output-audit.md) explains the important distinctions, including SpliceAI/SpliceAI2, GeneCAD, NTv3, BEND, routing/SAE analyses and sequence diagnostics.

## Provenance and projects

`model_evaluations.provenance` distinguishes `original-paper`, `original-release`, `external-evaluation` and `released-example`. Evo 1 and Evo 2 are separate model/publication records. Later evaluations of Evo 2 do not become original Evo 2 results. The original Evo 2 paper uses DART tasks 1, 2 and 5, not the whole DART suite. Source-specific ClinVar/DMS cohorts and readouts remain separate.

A project must primarily develop a substantial reusable genomic/nucleotide evaluation framework or suite, with documented evaluation/software use by at least **two distinct independent research groups**. Citation-only mentions, wrappers, stars, downloads and author-run leaderboards do not meet that rule. Shared benchmark authorship does not count as independent adoption. This is an inclusion rule, not a quality ranking.

Adoption records specify release, subset, modality and adaptation. A project may contain multiple collections; a useful collection need not qualify as a project. Adoption-evidence papers do not automatically expand the primary model scope.

## Queries

Run these queries on the [core database](docs/data.md) after `python scripts/project.py checkout`.

```sql
SELECT has_annotations, has_evaluations, COUNT(*) AS species
FROM primary_species GROUP BY has_annotations, has_evaluations;

SELECT c.taxon_id, h.role, s.scientific_name, h.radius_myr
FROM holdouts h JOIN primary_species c USING (ncbi_taxid)
JOIN species s USING (ncbi_taxid)
WHERE h.selected ORDER BY c.taxon_id, h.role;

SELECT r.provider_id, e.tier_id, COUNT(DISTINCT e.ncbi_taxid) AS species
FROM annotation_evidence e JOIN releases r ON r.id=e.release_id
WHERE e.tier_id <= 3 GROUP BY r.provider_id, e.tier_id;
```

Original repository code and catalogue prose are MIT-licensed. Referenced papers, datasets and code retain their respective terms.

## Evaluations and navigation

[Public Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations) contains the coverage matrix, tasks, and collections. [Derived Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&evalView=derived) shows annotation coverage for species selected for development (ID) and final evaluation (OD). It also shows [related published evaluations and the selected protocols](docs/evaluation-policy.md).

Both sections share the [species taxonomy](docs/project-taxonomy.md) with [Annotations](https://eric-czech.github.io/marin-glm/#view=annotations). Derived Evaluations and Annotations use the same twelve [functional classes](data/support/site/genomic-classes.json). Public Evaluations offers the same genomic class mapping and a separate view by training-data component. The source-feature filter retains the detailed benchmark categories. The build regenerates the Evo report from the same public assignments and checks that the three views agree on public coverage.

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) describes the project objectives, implementation, motivation, and execution plan. Edit [the training plan](docs/training-plan.md) and rebuild the site to update it.

Sources contains Models, Papers and Projects. Reports lists the Evo coverage and split strategies reports. The catalogue views use a collapsible Contents sidebar. It lists pages, shows the active page’s outline and highlights the current heading as you scroll. On narrow screens, Contents opens above the page. Older model, paper, project and split-detail URLs remain supported.
