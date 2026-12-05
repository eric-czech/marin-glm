# Published tests on reserved species

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) uses the ID and OD species selected in [Annotations](annotation-policy.md). Derived evals show label coverage at the chosen evidence tier. Published evals show related tests in the [Evaluations catalog](https://eric-czech.github.io/marin-glm/#view=evaluations), including one-sided cases. A checkmark means at least one test in the cell is on the run list. The tier and protocol checkboxes leave each species’ published counts unchanged.

## Published coverage

The [outcome and task mapping](../data/support/site/planning-features.json) covers **32 tests on 28 species**. There are 31 species × test combinations on 16 ID species and 50 on 12 OD species. Two pooled design tasks supply seven additional native-reference entries. These carry **R** and contribute zero to the numeric counts. Select a cell to see the underlying tasks, scope and limitations. Columns with no entries among the visible species drop out.

- Include recognition, localization, generation and activity prediction for a primary element or its boundaries. Name the outcome actually scored. Splice sites, poly(A) sites, promoter strength and spliced lncRNA classification each have their own column. A broader ncRNA label cannot establish subtype coverage.
- Count a shared benchmark, multiclass prediction or set of linked scores once per species. Keep separately defined tests, such as donor and acceptor classification, distinct. The two GeneCAD releases use different targets. Model reuse and GENEB copies of the plant lncRNA sets add no tests.
- Require an identified sequence origin or explicit species-specific design target. Ordinary expression, accessibility, motif reconstruction at known sites, variant fitness and host-only reporter assays fall outside scope. Some included studies lack complete public splits or require adapting a pooled protocol. Coverage alone does not establish that a test can be run independently or used during ID development.

### Species attribution

- [Original Nucleotide Transformer test files](https://huggingface.co/datasets/InstaDeepAI/nucleotide_transformer_downstream_tasks/tree/96d86d567d4cd33536e49b429dc7983121619a08). Count each label by the organism tag in the sample name, match tags to [UniProt taxonomy](https://www.uniprot.org/taxonomy), then group subspecies under their species. Require both labels in the test split and omit ambiguous or unresolved tags. Eleven selected species qualify for donors and twelve for acceptors. The cells give the tag and both counts. For example, the ferret tag MUSPF maps to the European polecat species. These extra test-file assignments apply to Planning only.
- [NTv3 plant design](https://pmc.ncbi.nlm.nih.gov/articles/PMC13733737/). Promoters and enhancers have identifiable native references. Generated sequences are pooled by activity and assay context. **R** records reference membership without assigning the generated sequences to a species.
- [CENO, §§2.6 and 4.15](https://cladeteam.github.io/ceno.github.io/assets/paper/CENO_Technical_Report_Version.pdf). Mouse cortical cells are explicit enhancer design targets. The same scorer guides and evaluates designs. A separate retrospective activity test includes mouse-origin and mapped human enhancers. Only mouse-origin examples qualify here. Their exact count and separate scores are unavailable.

## Run list

Six species-specific protocols across three tests remain selected. The **On the run list** filter keeps species with a checked protocol and shows all their published coverage.

| Task | ID for development | OD for final reporting | Readout |
|---|---|---|---|
| Leaf promoter strength | Sorghum | Arabidopsis | Pearson correlation of reporter activity |
| lncRNA classification | Tomato | Soybean | Matthews correlation for noncoding versus coding transcripts |
| Gene completion | Baker’s yeast | Arabidopsis | Reference protein identity for each generated completion |

These pairs match the task and readout. They need not match the evolutionary gap. Use the larger annotation panel for the distance analysis. Keep the training mixture, backbone, sampling, fitting rules and metrics fixed before opening OD. For a supervised benchmark only, a fresh readout can use that species’ designated training split on a frozen backbone. Keep it isolated from the annotation head and other species.

## What the releases support

- [Plant Genomic Benchmark, pinned release](https://huggingface.co/datasets/InstaDeepAI/plant-genomic-benchmark/tree/78ec8156c2ffb3e5475277fdb7eb603294224e53). Species tags partition the leaf promoter splits by **insert origin**. The [assay](https://doi.org/10.1038/s41477-021-00932-y) used a common tobacco host. Sorghum has 19,983 train, 2,304 validation and 2,467 test records. Arabidopsis has 13,481, 1,569 and 1,686. In each, one training record also appears in test. Remove that training record. There was no train–validation or validation–test overlap. Report these as species-specific adaptations of the pooled benchmark.
- The same release has separate tomato and soybean transcript files. Their test sets contain 1,072 and 490 records, respectively, with 1,048 and 421 distinct sequences. Neither overlaps its training split. Report the released-record score and a sensitivity check that gives each distinct sequence equal weight. Transcript classification does not measure genomic element boundaries.
- [Evo 2 completion release](https://github.com/ArcInstitute/evo2/tree/53f195997257c56c00e5ef8d33a54f5baad143a6/scripts/gene_completion). Actual generation, two prompts per species. The published prefix and protein scoring setup give a small diagnostic. The external gene scorer has its own training history. Two genes are insufficient for a generalization estimate.

The overlap check normalized case, treated U as T and counted whole-sequence equality in either orientation. Neither plant task had an exact cross-role match across its splits. Homology and overlap with the eventual training corpus are separate questions.

## Why the run list is small

The run list prioritizes paired readouts for coding, noncoding and promoter use cases. For example, [Genomic Benchmarks](https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks) supplies a small mouse enhancer test with no corresponding ID mammal cohort. It appears under **Enhancer calls** without a checkmark.
