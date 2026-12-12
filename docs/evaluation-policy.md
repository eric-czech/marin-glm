# Published evaluations in Derived Evaluations

[Derived Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&evalView=derived) uses the whole-species [ID and OD assignments](annotation-policy.md). A cell shows distinct feature intervals and positive 2,048 bp windows at the selected cutoff. The counts combine the accepted annotations from all providers on the species’ project reference. Click a cell for the source evidence and any placement losses. The matrix summary counts the coverage shared by derived and published evaluations at the current cutoff.

## Published coverage

Public Evaluations, Derived Evaluations and the Evo coverage report share the [published feature mapping](../data/support/site/planning-features.json). Each assignment retains the cited source feature, the contributing population and its collections. Each symbol links to a task in the species’ [Evaluations cells](https://eric-czech.github.io/marin-glm/#view=evaluations&taxonDetail=allSpecies&featureDetail=individual).

Each task appears once per destination cell, including reused benchmarks, pooled studies, generation tasks and tasks with restricted inputs. Annotation cutoffs and protocol selections leave the public assignment in place. The Evo report shows these published tasks in its Evo and annotation-supported cells.

- A feature can be the target or the context of a task. Select the marker to see the scored target, column mapping and species evidence.
- Gene bodies and transcript structures share the conditional mapping to CDS, intron and both UTRs. Assign each component only when it is identified in the task. Splice sites map to intron and poly(A) sites to 3′ UTR as related boundaries.
- Markers summarize published coverage. A symbol does not establish that an independent species score, downloadable release or annotation interval exists.

## Species attribution

Use species of origin where documented. A broad population or an assay host alone cannot identify the source species. Unspecified populations remain separate records in Evaluations.

- The [Nucleotide Transformer files](https://huggingface.co/datasets/InstaDeepAI/nucleotide_transformer_downstream_tasks/tree/96d86d567d4cd33536e49b429dc7983121619a08) include species tags. Test and fitting counts are separate. Protein accessions disambiguate shared tags. Species with verified training rows and zero test examples remain in the task evidence and are excluded from evaluation coverage.
- The [DGEB panels](https://github.com/TattaBio/DGEB) contain identifiable sequences in pooled comparisons. For their ribosomal panels the reference accessions establish membership. A eukaryotic reference in a microbial panel can represent an organelle or an entry of uncertain origin. Species-specific notes record that distinction. Membership alone contributes no coordinate evidence.
- [tRNAscan-SE 2.0 Supplementary File S7](https://pmc.ncbi.nlm.nih.gov/articles/PMC8450103/#supplementary-material) identifies the mitochondrial reference accessions used in the pooled vertebrate comparison. Exact scientific-name matches, including explicit strains under a uniquely matched species, appear on species rows. The study reports pooled locus agreement and the comparison is mitochondrial.
- [Fruit-fly Silencer-seq](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE254775) provides assay-based annotations. The screen is available through Annotations and supplies labels for a possible derived evaluation.

## Planned published evaluations

ID informs development. OD is for the final model with a fixed protocol. For benchmarks that require fitting, the benchmark readout can use the specified fitting data. The gLM still treats the evaluation species as held out. Checked markers identify the selected protocols.

| Task | ID | OD | What it measures |
|---|---|---|---|
| [Carbon synonymous variants](https://huggingface.co/datasets/HuggingFaceBio/perturbation-bench/tree/a251a7e8316c1eac02cf70b8fc2a5d1540a61edc) | Human | House mouse | Likelihood preference in 20,000 sequence pairs per species |
| [Plant Genomic Benchmark](https://huggingface.co/datasets/InstaDeepAI/plant-genomic-benchmark/tree/78ec8156c2ffb3e5475277fdb7eb603294224e53/promoter_strength) | Maize | Sorghum | Leaf promoter activity. Splitting the pooled assay by insert origin modifies the published protocol. |
| [Botanic1](https://huggingface.co/datasets/kuleshov-group/cross-species-single-nucleotide-annotation/tree/ce38574d8a2aa8737167c6d5416a37a82d15eba4/TIS) | Maize | Sorghum | Translation-start classification. Use the released candidates. Sampling bias kept this task out of the paper’s aggregate. |
| [Evo 2](https://github.com/ArcInstitute/evo2/tree/53f195997257c56c00e5ef8d33a54f5baad143a6/scripts/gene_completion/data) | Human | Baker’s yeast | Direct gene completion. Only two examples per species, sufficient for a small diagnostic. |

The pinned leaf files have one sorghum training sequence matching a test sequence in reverse orientation. Drop that fitting row, leaving 19,982. Checking both orientations found no other exact match between partitions or between maize and sorghum.

The maize and sorghum [lncRNA evaluations](https://huggingface.co/datasets/InstaDeepAI/plant-genomic-benchmark/tree/78ec8156c2ffb3e5475277fdb7eb603294224e53/lncrna) assign opposite labels to some identical sequences. Derived Evaluations preserves the published task and explains the conflicts. We have not selected it for evaluation. No evaluation scores are claimed for the proposed model.
