# RNA structural evaluations

The **RNA sequence + structural data** column contains two reviewed tasks.
Their structural observations are model inputs. Neither task is selected for
the [evaluation policy](evaluation-policy.md), so this column is absent from Derived Evaluations.

| Task | Input and scored output | Released partitions |
| --- | --- | --- |
| AIDO.RNA conditional-diffusion inverse folding | A target 3D backbone, gRNAde initialization and structural embeddings; generate sequence and average native-nucleotide recovery within each RNA. Recovery alone does not measure folding validity or activity. | 4,025 / 100 / 98 sequence indices. Current released training loader restricts length to ≤200 nt; 2,660 training metadata rows meet that filter. |
| BEACON structural-score imputation | 100-nt human HEK293 RNA fragments plus observed icSHAPE values; regress missing values. The released metric called `r^2` is squared Pearson correlation, with MSE also reported. | 14,049 / 1,756 / 3,095 fragments. Test scoring covers 123,314 missing nucleotide values across 1,780 fragments. |

AIDO.RNA's [conditional-diffusion method](https://www.cs.cmu.edu/~epxing/papers/2025/AIDO.RNA.pdf#page=21)
has an explicit structural adapter. Its paper also reports frozen sequence
refinement without that adapter; this collection covers the conditional-diffusion
protocol. The [pinned release instructions](https://github.com/genbio-ai/ModelGenerator/blob/bda6f2da297ba886e3662b49eea9928feacbfd98/docs/docs/tutorials/rna_inverse_folding.md)
link the public coordinate dataset, split manifest and inference pipeline. They
use newer GB.RNA naming and do not establish reproduction of the complete
historical training experiment.

BEACON's [paper describes the observed-score input](https://papers.nips.cc/paper_files/paper/2024/file/a8ea503d91320fcfe12cba61c8a6d285-Paper-Datasets_and_Benchmarks_Track.pdf#page=17).
Its [trainer selects only missing positions and defines the metrics](https://github.com/terry-r123/RNABenchmark/blob/da7f9c7ac3f39605af27e1dfcdf879adba963d79/downstream/train_structural_score_imputation.py#L232-L271).
This is sampled-position regression, rather than dense annotation or a
sequence-only structure probe. Of the 3,095 released test fragments, 1,315 have
no missing positions and contribute no scalar targets; 714 have all 100
positions missing. Complete target tracks do not establish that every position
is scored. Table 1 agrees with the released partition sizes; the initial counts
in Appendix A.2.4 do not fully reconcile with them.

The [inspection receipts](../data/support/research/catalog/rna-structure-inspections.json) retain hashes,
counts, score-track checks and example duplicate row numbers. All three official
BEACON CSVs were scanned. Seven exact strings cross training/validation; none
cross either fitting partition and test. The paper describes random fragment
splitting and BLAST-based test filtering, which do not establish a holdout of
whole transcripts or genes. Similarity filtering was not rerun.

AIDO's complete sequence table and integer manifest were inspected without
loading tensor objects. Indices and exact strings are disjoint, but twelve
released 80%-identity cluster IDs occur in both training and test. Cluster-ID
equality is not a new alignment measurement. The 2.02-GB coordinate archive was
not downloaded; its public link and size remain explicit. The inspected metadata
has PDB/Rfam identifiers but no organism column, so this task remains under
organisms not identified rather than receiving inferred species assignments.

A broad **RNA sequence** feature retains these RNA tasks
without claiming that every input is mRNA or ncRNA. It appears within the
existing RNA feature group; the 22 training-data columns are unchanged.

The catalogue import is deliberately limited to these two structural tasks.
It does not assert complete task coverage of either source paper, or independently
verified adoption sufficient to promote BEACON into the separate Projects list.
Temporary source data are removed after inspection; builds require only the
committed catalogue and receipts.
