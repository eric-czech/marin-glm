# Published tests on reserved species

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) highlights six species slices of three tasks. Each inherits its focal ID or buffered OD role from [Annotations](annotation-policy.md). The Derived evals block reports annotation coverage at the selected tier. The Published evals block counts selected tests for each species and links to the protocol and collection. Its [three outcomes](../data/support/site/planning-features.json) are gene completion, promoter strength and lncRNA versus mRNA transcript classification. Genomic lncRNA overlap has its own derived column. Published columns appear when at least one visible species has a selected test. Checkboxes change the visible plan without changing the holdouts.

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

## Why so few

The panel covers coding, noncoding and promoter use cases. It has no direct UTR or enhancer test. Mammal regulatory comparisons are stronger in the annotation panel. For example, the [Genomic Benchmarks](https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks) mouse enhancer task has a small dummy test set and no corresponding ID mammal cohort. A pooled multispecies score without per-example species labels cannot inherit a species holdout. Neither can a synthetic design scored in a host be assigned that host’s species role from the assay alone.
