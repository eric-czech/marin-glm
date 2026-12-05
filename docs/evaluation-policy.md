# Published tests on reserved species

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) uses the ID and OD species selected in [Annotations](annotation-policy.md). Each of the twelve columns shows annotation counts at the chosen tier and symbols for related [published evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&featureDetail=individual). Color indicates task type and shape indicates source, as in Evaluations. A checkmark marks a planned run. Changing the tier or run list leaves the published coverage of each species unchanged.

## Published coverage

Planning copies **every task ID** from the selected species’ mapped [Evaluations columns](https://eric-czech.github.io/marin-glm/#view=evaluations&taxonDetail=allSpecies&featureDetail=individual). The [mapping](../data/support/site/planning-features.json) yields **104 tasks on 28 species**, with 96 species × task combinations on 15 ID species and 152 on 13 OD species. The 248 combinations produce 381 symbols in 114 species × feature cells.

- The feature can be the target, an input or the context of a test. Task type, release status, annotation tier and run-list membership never suppress a marker. Select a symbol to see the scored target and links to the source cells. A dash indicates a missing derived count.
- Different task IDs always get separate symbols, including linked scores and reused datasets. If multiple source columns lead to the same task in one cell, display it once. For example, mouse CDS shows four tasks from CDS and a fifth from translation initiation and termination.
- Gene bodies and transcript structures share the same conditional mapping to CDS, Intron and both UTRs. An outer gene span alone identifies none of those parts. Planning uses explicit classes in the same task and species or documented components of the task. Splice sites map to Intron and poly(A) sites to 3′ UTR as related boundaries.
- Show a broad or combined label only under confirmed components. [Botanic1 Table S17](https://huggingface.co/spaces/living-models/botanic1-report/resolve/1a1826804938e6320e20f037956b3818b9c40700/botanic1-report-v3.pdf) gives separate UTR probe scores. [DeepD’s maize example](https://github.com/biomap-research/DeepD-website/blob/86c4d3d3f0fe9357b2cd64514859464a8848a90d/assets/fig/f5-maize-tb1.webp) labels both sides of the CDS. Its [combined score](https://github.com/biomap-research/DeepD-website/blob/86c4d3d3f0fe9357b2cd64514859464a8848a90d/assets/fig/f5-maize-auprc.webp) appears under both ends, with no split counts by end. The undifferentiated DeepD regulatory label and Botanic1 ncRNA label do not establish subtype coverage.

### Species attribution

Markers follow the species assignments in Evaluations, including studies with pooled scores. The [NTv3 plant design study](https://pmc.ncbi.nlm.nih.gov/articles/PMC13733737/) names species for native references only. The [CENO mouse enhancer activity study](https://cladeteam.github.io/ceno.github.io/assets/paper/CENO_Technical_Report_Version.pdf) includes mapped human candidates. The task notes explain both cases.

The project retains counts by organism tag from the [Nucleotide Transformer donor and acceptor test files](https://huggingface.co/datasets/InstaDeepAI/nucleotide_transformer_downstream_tasks/tree/96d86d567d4cd33536e49b429dc7983121619a08). Thirteen species × task combinations found only in those files have no corresponding Evaluations cell. Their counts remain in the database, outside the matrix.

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

The run list prioritizes paired readouts for coding, noncoding and promoter use cases. For example, [Genomic Benchmarks](https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks) supplies a small mouse enhancer test with no corresponding ID mammal cohort. It appears under **Enhancer** without a checkmark.
