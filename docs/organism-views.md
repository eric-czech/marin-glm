# Organism views

Evaluations and Planning use one default coverage projection: no filters, training-data columns, **Clade** rows. Planning adds policy selections and construction annotations to that projection. Changing Evaluations filters or organism resolution does not change the Planning projection. Planning has its own Organisms control for exploring the same three resolutions; its initial view matches the default Evaluations configuration.

The index has three columns: **Division**, **Clade / group**, and **Organism / subgroup**. Ancestors span rows instead of introducing additional horizontal bands. The display does not assume equal taxonomic rank at every level. Full ancestry and taxonomy sources remain available under Taxonomy details; names link to their taxonomy source.

## Resolution

| View | Row definition |
| --- | --- |
| Clade | Forty-eight recorded biological groups/targets, plus nine broad-population or context entries. Humans remain separate; rodents, non-human primates and remaining mammals have distinct groups. Common names describe examples of recorded members. |
| Model species | Selected experimental models and production organisms have individual rows, with common and full scientific names. Other identified organisms remain grouped within the same scaffold; selecting a remainder opens Identified organisms at that group. Single-organism groups also show their organism directly. Currently 92 rows. |
| Identified organisms | Organisms resolved in the catalogue have individual rows. This includes operational bacterial names, identifiable strains and subviral targets; inventories are not exhaustive. Other records remain at their supported resolution. Currently 243 rows, including 233 distinct explicit taxon IDs. |

Resolution comes from released metadata, cited source identities, documented accessions and reviewed taxonomy. An experimental host is not the origin of its target sequence. Pretraining organisms are not automatically evaluation organisms. The view does not require inferring organism identity from all released DNA strings.

The explicit taxon IDs are not a count of formally named species. In particular, bacterial `sp.`/isolate labels remain as supplied, the hepatitis-delta target is an unranked taxon, and a satellite RNA is a subviral target. Their stable identifiers and source links are retained.

## Group scaffold

| Division | Compact biological rows |
| --- | --- |
| Eukaryota / Animals | Humans; rodents; non-human primates; other mammals; birds; teleost fishes; amphibians; insects; roundworms; cnidarians. |
| Eukaryota / Green plants | Grasses, palms, screwpine relatives and remaining monocots within flowering plants / monocots; eudicots, magnoliids and water lilies within flowering plants; mosses and liverworts; lycophytes; chlorophyte algae; streptophyte algae. |
| Eukaryota / Fungi | Budding yeasts and fission yeasts within ascomycetes; basidiomycetes. The recorded basidiomycete target is from Rhodotorula yeast. |
| Eukaryota / Other eukaryotic lineages | Ciliates; apicomplexans; diatoms; amoebozoans; red algae. This navigation group is not a clade. Red algae are not green plants. |
| Bacteria | Proteobacteria/Pseudomonadota; Campylobacterota; Firmicutes/Bacillota; Actinobacteria/Actinomycetota; Cyanobacteria; Bacteroidota; Spirochaetota; Mycoplasmatota; Chlorobiota; Thermodesulfobacteriota. |
| Archaea | Methanobacteriota; Nitrososphaerota; Thermoproteota; Nanobdellota. Methanobacteriota includes the recorded halophiles, methanococci and Thermococcus; it is not labeled “methanogens.” |
| Viruses and subviral targets | Tailed DNA phages; RNA-virus lineages including retroviruses; AAV; hepatitis-delta lineage; RNA satellite. |

Humans, non-human primates and other mammals are deliberate presentation partitions. Their names do not assert additional formal taxa. Mosses/liverworts, non-flowering land plants and green-algal lineages are also explicitly combined display groups.

Eight identified species previously placed directly under flowering plants are now within eudicots. Ciliates and diatoms have their own taxonomy nodes beneath Alveolata and Stramenopiles respectively. [Retained NCBI inspections](../data/organism-view-inspections.json) verify newly introduced taxonomic boundaries; [earlier inspections](../data/taxonomy-inspections.json) retain species ancestry. The relevant mapping evidence is also linked in SQLite and task details.

## Scope and aggregation

A record resolved only to mammals, flowering plants, fungi, bacteria, archaea or eukaryotes stays at that supported ancestor, with **Species not identified** as its row label. This describes the catalogue's resolution, rather than asserting that the source omitted identifiable species. It does not populate every descendant. Source population names remain in row titles and task tooltips/details.

When a broad population is exactly within a compact leaf group, it can aggregate there in Clade view. For example, a Poaceae-only claim rolls into Grasses. Its separate population entry returns in expanded views. Synthetic constructs without a more informative origin and records whose organisms have not been identified appear under Other records. Empty template rows are not retained.

Each task appears once per displayed row and column. The same task can appear in multiple rows or training-data columns when its cited assignments support them. Aggregation preserves species-specific feature and protocol restrictions. Unique task totals are not numbers of independent assays or released organism-specific cohorts.

## PlantCAD2 species resolution

The MLM diagnostic includes all 65 species with positive test nucleotide counts and model scores in [Table S2](https://pmc.ncbi.nlm.nih.gov/articles/PMC13576720/#mmc3). The [central-token loader](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/evolutionary_constraint/run_pretraining_test/main.py#L69) consumes the complete test table; its context metrics are pooled, rather than per-species. [Retained table inspection](../data/plantcad-organism-inspections.json) records all 65 rows and the independently checked manifest checksum. Historical partition-revision uncertainty does not make these organism identities unknown. Non-grass monocots, magnoliids and water lilies retain their actual placements.

Both Poaceae conservation tasks use **Pharus latifolius**: [preparation code](https://github.com/plantcad/plantcad2/blob/badeff54189cbc3011d6a530947e2601c73f4582/pipelines/Poaceae_CDS_PhyloP/0_data_prep/process.R#L3) identifies ASM1935983, which [NCBI resolves to GCA_019359835.1](https://www.ncbi.nlm.nih.gov/datasets/genome/GCA_019359835.1/). Alignment-label taxa are not additional evaluated input species. Expression coverage uses the 26 maize NAM test genomes; fitting and validation species are retained separately. Supplemental rice/tomato transfer protocols have different label definitions and no released processed test cohorts, so they appear in Evaluations without inheriting the released NAM selection in Planning. The maximum-expression task also stays outside the released-data selection: Table S9 supplies aggregate results, not per-example evaluation data.

## Policy selection

Policy restrictions refer to stable identified-organism keys, independent of the displayed view. Selection is evaluated on the underlying organism/protocol assignment before clade aggregation. A full border selects a task for all its recorded organism assignments in that row; a corner border selects it for only some. Protocol and release restrictions remain in the tooltip even for a full border.

Construction annotations follow their actual organism scope. The mouse chromatin-boundary context comparison appears within Rodents in Clade view, but its tooltip explicitly identifies mouse; it does not propose a rat evaluation.

Summary coverage counts combinations with at least one selected task. It does not assert evaluation coverage for every species in a clade. Distinct selected tasks and evaluation collections are also counted separately.

## Implementation and validation

`scripts/curation/organism_views.py` authors the row definitions and destinations in `data/catalogue.json`. It is an idempotent curation operation, not a migration chain invoked by builds. SQLite retains the view metadata, population links and cited mappings. `coverageProjection` and the shared index helpers in `site/coverage.js` provide both graphics.

Tests verify that all 740 tasks survive every view; the 1,506 source mappings cover 233 distinct explicit taxon IDs; broad claims do not spread to species; remainders match their identified members; Planning matches every default marker and preserves organism/protocol selection; and the index remains scrollable on narrow screens. PlantCAD-specific tests check the complete test-species inventory, reference assembly, expression protocol scopes, label overrides and release restrictions.
