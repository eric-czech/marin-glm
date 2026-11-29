# Evaluation policy: released-data selection

[Plan](https://eric-czech.github.io/marin-glm/#view=plan) contains step 1, **Define evaluation policy**. There are no later steps in the current plan.

The compact matrix starts from the default Evaluations projection: no filters, training-data columns and Clade rows. Both use `coverageProjection` and the shared row-index helpers. Plan has its own control for the same three organism resolutions and adds selection borders; it does not change task types, source shapes, training-data definitions or taxonomy assignments. One task can occur in several organism–training-data combinations; the summary counts distinct selected task IDs, not repeated symbols.

Selections are stored in SQLite through `plan_steps`, `evaluation_policies`, `policy_collections`, `policy_task_decisions`, `policy_tasks`, `policy_constructions` and `policy_protocols`. A decision is specific to a collection’s task membership and may be limited to particular identified organisms or training-data components. Source-specific protocol participation is recorded in `protocol_collections`. A selection border additionally requires a qualifying protocol from the selected source in that training-data column. Shared tasks do not make an unavailable protocol available through another collection. Selection is assessed before clade rollup; corner borders mark a task selected for only some recorded organisms in a row. See [organism views](organism-views.md) and [training-data definitions](training-data.md). The human Borzoi selection explicitly allows the 32-bp target/fold protocols while excluding native NTv3 1-bp comparisons. The human DNA Foundation TAD task is selected individually. The only construction annotation is the mouse chromatin-boundary context comparison, under Midtraining / Long contiguous genomic sequence.

## Released inputs and targets

An eligible task needs usable, already released nucleotide inputs and labels/reference targets. Fixed allele/reference-table joins and decoding/scoring supplied reference assemblies are input loading. Reconstructing a sampled cohort from prose, creating labels from raw assays or reconstructing DNA from amino-acid tables is outside this selection.

Computational generation can use released conditioning values, reporter templates, natural-reference corpora and scoring models. A new model produces its own designs; another model’s generated outputs are not required benchmark inputs. This does not establish availability of a separate experimental validation library or its measurements.

Automatic and manual HF gates do **not** disqualify a release. Accepting terms, reading a file and establishing that it was released are separate facts. No gated payload was downloaded in this review. Requester Pays GCS is likewise recorded as an access requirement rather than an absent release. Licensing restrictions remain attached to the original sources.

| Collection | Retained dataset–target tasks / indexed tasks | Released scope and limits |
| --- | ---: | --- |
| BOTANIC-1 | 15 / 28 | PGB and PlantCaduceus tasks; released maize accessibility benchmark; one ABI5 candidate-ranking locus. The 545-study causal background panels are not released. Gated 8-kb pretraining test shards do not supply the paired 8–128-kb context comparison. |
| SpliceAI2 | 5 / 16 | Three auto-gated TSVs: GTEx_GTAG, GTEx_sQTL and OpenSplice_MPRA. Other source-specific cohorts are not supplied in that release. |
| GENERator | 53 / 53 | Released prediction benchmarks, continuation inputs/reference suffixes, ClinVar alleles/labels and paired CDS/protein family corpora. Family-generation selection covers computational reference/novelty/coding checks; it does not reproduce an unprovided structural-analysis subset. |
| GENERator-v2 | 20 / 22 | Revised NT tasks, continuation and released ClinVar panel. Paper-specific UMAP examples and timing workload are not released. |
| NTv3 | 25 / 51 | Revised 11-species downstream benchmark, released annotation assemblies/references, human Borzoi target-resolution evaluation, processed K562 enhancer–gene source table, and computational fly-enhancer/plant-promoter design. Native 15-species targets and matched context-sweep panels are different protocols and are not supplied by the downstream release. |

These are overlapping memberships, not additive counts of independent tasks. Positive source variants are identified explicitly: the released whole-assembly mammal annotation variant differs from the paper’s staged-contig analysis; the 10,412-row K562 source table differs from NTv3’s retained 10,356/3,826-pair panels; the 40,976-row GENERator ClinVar release differs from other ClinVar cohorts. BOTANIC’s ABI5 release supports only its Arabidopsis gene-element ranking selection, not other species or splice/promoter panels from the larger claim.

The recheck of earlier exclusions found no confirmed HF-gated release excluded solely for its gate. The referenced `HuggingFaceBio/brca2-vep` endpoint returned 401 without a public file inventory or `gated` metadata. That response does not establish either private status or a confirmed public gated release. The unverified BRCA2 association remains outside selection, including through the Carbon collection. Previously retained gated DART/Synapse data remain selected.

[Release inspection metadata](../data/public-task-release-inspections.json) records pinned HF manifests, access status, annotation reference versions, sampled input/label schemas, ABI5 counts and the processed K562 table hash. Larger source payloads were not downloaded. Small table/GFF inspection used memory; raw rows and sequences are not redistributed in the repository. New source links and qualified variants appear in task details, with primary-source citations.

## Public microbial targets

The microbial-source addition selects **17 further dataset–target tasks**, increasing the distinct selected total from **381 to 398**, without removing prior selections. Task IDs remain stable; native release protocols are linked to the existing targets rather than duplicated under each model that used them.

| Source | Newly selected targets | Scope |
| --- | ---: | --- |
| iPro-MP | 1 | Promoter recognition using all 46 released Train/Test FASTA files. The 23 strain datasets represent 20 identified species-level/operational taxa, including four C. jejuni strains. Header-defined CDS and convergent-intergenic negatives supply labels directly. |
| GENERanno Prokaryotic Gener Tasks | 10 | Six-class gene-region classification, resistance-gene classification and eight nutrient/stress fitness regressions. Preserve the native HF test files; the evaluator creates validation only within native training data. |
| BacBench | 6 | Native 55-genome essentiality plus five public GIDEON phenotype columns: Gram-positive, anaerobe, motile, spore formation and beta hemolysis. Other BacBench targets are not added by this choice. |
| RNAGym | 0 | The 13 discussed assays were already selected within RNAGym. |
| BGC-Bench | 0 | Its five tasks, including biosynthetic-class prediction, were already selected. This does not select Genos-m's unreleased BGC-detection cohort. |

The public phenotype CSV has exactly the reported positive/negative counts for all five Genos-m targets, with a 1,175-genome union. Every required `genome_name` was verified against the released BacBench DNA: 1,175 matches, zero missing. Selection uses the native BacBench split/readout procedure, without asserting identity to an unpublished historical Genos-m fitted run. Genos-m's virulence, custom BGC and microbiome application panels remain outside selection, as does its collection-wide protocol set.

[Microbial release inspection metadata](../data/microbial-public-eval-inspections.json) records complete iPro-MP file counts/hashes, full GENERanno test reads and train-footer counts, exact phenotype-column counts, and the public DNA inventory and complete genome-ID joins. Projecting `genome_name` from all 50 DNA shards required 3.45 MB of HTTP range reads; DNA sequence columns were not read. Sequence payloads read for other inspections were not retained. iPro-MP FASTA-to-CSV decoding and genome-ID/label joins are input loading, not new assay or cohort construction.

## Verification

`tests/browser_plan.py` compares every ordered `(organism row, training-data component, task)` association, SVG source shape, task-type color class and protein/source-limit flag with the default Evaluations matrix. It independently checks collection/task eligibility scopes, construction annotations, gated retained tasks, distinct-task counts, filtering independence, Sources/Splits navigation, legacy source links, keyboard details and mobile scrolling. `tests/browser_splits.py` retains source-specific split rules, figures, examples, filters and exports after the subpage change.
