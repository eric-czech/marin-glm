# Organism views

Evaluations and Annotations share the three row views below. Annotations has twelve fixed functional columns. Planning uses the same species index, with one row per focal ID or OD species. Each page shows only rows that contribute to its current scope. Ancestors span rows. Point to a row to read its path.

| Row layout | Resolution |
|---|---|
| Species + taxonomy | Eight species breakouts, exclusive remainders and pooled branches. Expand a group for its members. |
| Taxonomy | One row per represented unit. Expand for individual species. |
| Species | One row per resolved organism. |

Layout counts reflect the current filters and any expanded rows. In Annotations, the Species included menu counts distinct species within the branch and search filters. Its six status columns are mutually exclusive, while the filter options overlap.

Each task appears once per cell, even when several species contribute. An expanded child also appears in its parent total. Published evidence limited to a broad population, subviral target, synthetic sequence or unknown organism stays separate. Experimental hosts do not determine origin.

The [project taxonomy](project-taxonomy.md) defines membership, branch labels and representative order. The source catalogue retains its original organism mappings. The offline builder adds a project row and unit row to each source assignment, validates the atlas join, and checks each [published selection](evaluation-policy.md) against the species, protocol and collection. Row changes do not alter the source inventory.

## PlantCAD2 species resolution

The MLM diagnostic includes all 65 species with positive test nucleotide counts and model scores in [Table S2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13576720/#mmc3). The [central-token loader](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/evolutionary_constraint/run_pretraining_test/main.py#L69) consumes the complete test table; its context metrics are pooled, rather than per-species. [Retained table inspection](../data/support/research/catalog/plantcad-organism-inspections.json) records all 65 rows and the independently checked manifest checksum. Historical partition-revision uncertainty does not make these organism identities unknown. Non-grass monocots, magnoliids and water lilies retain their actual placements.

Both Poaceae conservation tasks use **Pharus latifolius**: [preparation code](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/Poaceae_CDS_PhyloP/0_data_prep/process.R#L3) identifies ASM1935983, which [NCBI resolves to GCA_019359835.1](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_019359835.1/). Alignment-label taxa are not additional evaluated input species. Expression coverage uses the 26 maize NAM test genomes; fitting and validation species are retained separately. Supplemental rice/tomato transfer protocols have different label definitions and no released processed test cohorts, so they appear separately in Evaluations. None of these protocols is currently selected in Planning. The maximum-expression task also stays outside the released-data selection: Table S9 supplies aggregate results, not per-example evaluation data.
