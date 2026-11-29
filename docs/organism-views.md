# Organism views

Evaluations and Plan use one default coverage projection: no filters, training-data columns, **Clade** rows. Plan adds policy selections and construction annotations to that projection. Changing Evaluations filters or organism resolution does not change the Plan projection. Plan has its own Organisms control for exploring the same three resolutions; its initial view matches the default Evaluations configuration.

The index has three columns: **Division**, **Clade / group**, and **Organism / subgroup**. Ancestors span rows instead of introducing additional horizontal bands. The display does not assume equal taxonomic rank at every level. Full ancestry and taxonomy sources remain available under Taxonomy details; names link to their taxonomy source.

## Resolution

| View | Row definition |
| --- | --- |
| Clade | Forty-four recorded biological groups/targets, plus ten broad-population or context entries. Humans remain separate; rodents, non-human primates and remaining mammals have distinct groups. Common names describe examples of recorded members. |
| Model species | Selected experimental models and production organisms have individual rows, with common and full scientific names. Other identified organisms remain grouped within the same scaffold; selecting a remainder opens Identified organisms at that group. Single-organism groups also show their organism directly. Currently 90 rows. |
| Identified organisms | Every organism explicitly resolved in the catalogue has a row. This includes operational bacterial names, identifiable strains and subviral targets; it is not an exhaustive inventory of every organism in every evaluation. Broad source populations remain explicit. Currently 189 rows, including 177 explicit taxon IDs. |

Resolution comes from released metadata, cited source identities, documented accessions and reviewed taxonomy. An experimental host is not the origin of its target sequence. Pretraining organisms are not automatically evaluation organisms. The view does not require inferring organism identity from all released DNA strings.

The explicit taxon IDs are not a count of formally named species. In particular, bacterial `sp.`/isolate labels remain as supplied, the hepatitis-delta target is an unranked taxon, and a satellite RNA is a subviral target. Their stable identifiers and source links are retained.

## Group scaffold

| Division | Compact biological rows |
| --- | --- |
| Eukaryota / Animals | Humans; rodents; non-human primates; other mammals; birds; teleost fishes; amphibians; insects; roundworms; cnidarians. |
| Eukaryota / Green plants | Grasses, palms and screwpine relatives within flowering plants / monocots; eudicots within flowering plants; mosses and liverworts; lycophytes; chlorophyte algae; streptophyte algae. |
| Eukaryota / Fungi | Budding yeasts and fission yeasts within ascomycetes; basidiomycetes. The recorded basidiomycete target is from Rhodotorula yeast. |
| Eukaryota / Other eukaryotic lineages | Ciliates; apicomplexans; diatoms; amoebozoans; red algae. This navigation group is not a clade. Red algae are not green plants. |
| Bacteria | Proteobacteria/Pseudomonadota; Firmicutes/Bacillota; Actinobacteria/Actinomycetota; Cyanobacteria; Bacteroidota; Spirochaetota; Mycoplasmatota; Chlorobiota; Thermodesulfobacteriota. |
| Archaea | Methanobacteriota; Nitrososphaerota; Thermoproteota; Nanobdellota. Methanobacteriota includes the recorded halophiles, methanococci and Thermococcus; it is not labeled “methanogens.” |
| Viruses and subviral targets | Tailed DNA phages; RNA-virus lineages including retroviruses; AAV; hepatitis-delta lineage; RNA satellite. |

Humans, non-human primates and other mammals are deliberate presentation partitions. Their names do not assert additional formal taxa. Mosses/liverworts, non-flowering land plants and green-algal lineages are also explicitly combined display groups.

Eight identified species previously placed directly under flowering plants are now within eudicots. Ciliates and diatoms have their own taxonomy nodes beneath Alveolata and Stramenopiles respectively. [Retained NCBI inspections](../data/organism-view-inspections.json) verify newly introduced taxonomic boundaries; [earlier inspections](../data/taxonomy-inspections.json) retain species ancestry. The relevant mapping evidence is also linked in SQLite and task details.

## Scope and aggregation

A source that identifies only mammals, flowering plants, fungi, bacteria, archaea or eukaryotes stays at that supported ancestor, with **Species not specified** as its row label. It does not populate every descendant. Source names remain in row titles and task tooltips/details: for example, the grass source population includes Andropogoneae and Poaceae labels; the viral source population includes unspecified bacteriophages as well as broad virus claims.

When a broad population is exactly within a compact leaf group, it can aggregate there in Clade view. For example, a Poaceae-only claim rolls into Grasses. Its separate population entry returns in expanded views. Synthetic constructs without a more informative origin and records whose organisms are not specified appear under Other records. Empty template rows are not retained.

Each task appears once per displayed row and column. The same task can appear in multiple rows or training-data columns when its cited assignments support them. Aggregation preserves species-specific feature and protocol restrictions. Unique task totals are not numbers of independent assays or released organism-specific cohorts.

## Policy selection

Policy restrictions refer to stable identified-organism keys, independent of the displayed view. Selection is evaluated on the underlying organism/protocol assignment before clade aggregation. A full border selects a task for all its recorded organism assignments in that row; a corner border selects it for only some. Protocol and release restrictions remain in the tooltip even for a full border.

Construction annotations follow their actual organism scope. The mouse chromatin-boundary context comparison appears within Rodents in Clade view, but its tooltip explicitly identifies mouse; it does not propose a rat evaluation.

Summary coverage counts combinations with at least one selected task. It does not assert evaluation coverage for every species in a clade. Distinct selected tasks and evaluation collections are also counted separately.

## Implementation and validation

`scripts/curation/organism_views.py` authors the row definitions and destinations in `data/catalogue.json`. It is an idempotent curation operation, not a migration chain invoked by builds. SQLite retains the view metadata, population links and cited mappings. `coverageProjection` and the shared index helpers in `site/coverage.js` provide both graphics.

Tests verify that all 740 tasks survive every view; all 1,422 source mappings and 177 organism keys are retained; broad claims do not spread to species; remainders match their identified members; Plan matches every default marker and preserves organism/protocol selection; and the index remains scrollable on narrow screens.
