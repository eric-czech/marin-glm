# Organism views

Public Evaluations, Derived Evaluations and Annotations share the row layouts below. Add `taxonDetail=branches` to a page URL to open it in Branch layout. Annotations has twelve fixed functional columns. Derived Evaluations defaults to Species. Grouped clade rows show positive windows and related published evaluations separately for ID above OD. Each selected species has a single ID or OD role for all its features, including species chosen from within an existing radius. Published symbols are independent of the annotation tier. Each species retains its own release and exact counts. Each page shows only rows that contribute to its current scope. Point to a row to read its path.

| Row layout | Resolution |
|---|---|
| Species + Clade | Up to eight species breakouts and exclusive remainders within each clade. Expand a group for its members. |
| Clade | One row per represented clade. Expand for individual species. |
| Species | One row per resolved organism. |
| Branch | One row per branch, based on its directly assigned clades. Expand for clades. In Derived Evaluations the branch row shows how many selected species have positive windows and how many distinct published tasks map to each feature. |

The layout menu counts rows after filtering. Annotations and Taxonomy start with exactly the same species. Their **Species included** menu counts distinct species within the branch. In Annotations, Find filters the rows and counts. In Taxonomy, Find locates a species or clade inside the tree. **All species** is the union of species with T1–T3 coordinates and named participants in published evaluations. **ID & OD selections** is contained in **All reserved species**, which also includes relatives held out of training to protect evaluations. **No TimeTree match** and **Published evaluations only** flag missing dates and missing usable coordinates respectively. These subsets can overlap.

Each task appears once per cell, even when several species contribute. An expanded child also appears in its parent total. Published evidence limited to a broad population, subviral target, synthetic sequence or unknown organism stays separate. Experimental hosts do not determine origin.

The [project taxonomy](project-taxonomy.md) defines membership, branch labels and representative order. The offline builder assigns each source record to the corresponding mixed, clade and branch rows, validates the join to the annotation records, and checks each [published selection](evaluation-policy.md) against the species, protocol and collection.

## PlantCAD2 species resolution

The MLM diagnostic includes all 65 species with positive test nucleotide counts and model scores in [Table S2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13576720/#mmc3). The [central-token loader](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/evolutionary_constraint/run_pretraining_test/main.py#L69) consumes the complete test table and reports pooled context metrics. [Retained table inspection](../data/support/research/catalog/plantcad-organism-inspections.json) records all 65 rows and the independently checked manifest checksum. Historical partition-revision uncertainty does not make these organism identities unknown. Non-grass monocots, magnoliids and water lilies retain their actual placements.

Both Poaceae conservation tasks use **Pharus latifolius**. The [preparation code](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/Poaceae_CDS_PhyloP/0_data_prep/process.R#L3) identifies ASM1935983, which [NCBI resolves to GCA_019359835.1](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_019359835.1/). Alignment-label taxa are not additional evaluated input species. Expression coverage uses the 26 maize NAM test genomes. Fitting and validation species are recorded separately. Supplemental rice/tomato transfer protocols have different label definitions and no released processed test cohorts, so they appear separately in Evaluations. These protocols are not among the planned published evaluations. The maximum-expression task supplies only aggregate results in Table S9. Derived Evaluations still shows every marker that maps to a selected species and class.
