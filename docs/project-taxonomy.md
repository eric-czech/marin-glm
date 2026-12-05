# Taxonomy

[Explore the taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy). **Clade** means the fixed level immediately above species. Every species belongs to exactly one clade. Branches can contain clades and other branches. Project clades can combine NCBI subtrees or exclude descendants assigned elsewhere. TimeTree supplies evolutionary distances.

## Identities and joins

[The database](data.md) stores 30 branches, 87 clades and 51,578 species. Stable string IDs join branches to their parents, clades to their branches and species to their clades. Paths in the [export](../data/support/site/project-taxonomy.json) are generated from those links. The [species registry](../data/support/site/project-species.tsv.gz) includes the NCBI TaxID, scientific and display names, clade ID, screen flags, dated genome pool membership before exclusions and optional atlas key.

For example, count species with a measured T1 or T2 CDS window in every clade beneath Land plants.

```sql
SELECT c.id, c.label, count(a.ncbi_taxid) AS species_with_windows
FROM branch_clades b
JOIN clades c ON c.id = b.clade_id
JOIN species s ON s.clade_id = c.id
LEFT JOIN annotation_coverage a
  ON a.ncbi_taxid = s.ncbi_taxid AND a.feature_id = 'cds'
 AND a.best_counted_tier <= 2
WHERE b.branch_id = 'land-plants'
GROUP BY c.id, c.label
ORDER BY c.sort_order;
```

`branch_clades` includes both direct and deeper descendants exactly once per branch. When comparing totals choose disjoint branches. Land plants already includes Monocots.

## NCBI mapping

`species.clade_id` is authoritative. For new taxa resolve merged IDs and subspecies using [NCBI Taxonomy](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/data-processing/taxonomy-processing/taxonomy/). A cellular clade matches when its rules include at least one ID on the complete lineage and exclude none. Use `registry.checkNcbiLineage(ncbiTaxid, lineage)` with the species itself included. An overlapping match throws. Unmatched species and changes to existing assignments require review. Leave incomplete lineages unresolved because a broad remainder can match a partial path. The check never changes membership.

`detail_ncbi_taxa` and `detail_ncbi_clade_rules` cover the 92 NCBI nodes referenced by the 85 cellular clades. The 11 viral references are assigned explicitly to DNA or RNA viruses. Taxonomy version and NCBI snapshot date are independent settings. ID/OD selections cover the 85 cellular clades. Unspecified species and non-species records are outside the tree.

## Presentation

The tree shows Root → Group → Clade → Species. Groups are the four branches immediately beneath Eukaryotes, plus Bacteria, Archaea and Viruses. The colored rail identifies the top branch. Clade details retain the full path. This layout leaves the underlying taxonomy and assignments unchanged.

Holdout bars divide reserved members of the selected pool by the size of that pool before exclusions. Hatching isolates the added cost of excluding relatives. Each reviewed or reserved species appears once. ID and OD bands join focal diamonds to their relatives. Hollow marks are outside the selected pool. Hover or focus a mark for names, radii and annotation tiers, or select it for details. Search also covers the wider genome registry. The full dated pool counts the entire registry with `in_dated_pool=1`. The default restricts it to reviewed species. Two narrower options require counted T1 or T1–2 windows on a named assembly. The species previews and clade coverage totals always use the same evidence and species as the default Annotations matrix.

`detail_settings` holds optional collections, representative rankings, branch examples and matrix breakouts. The 80 collections preserve older comparisons, including two that cross branch boundaries. They have no effect on membership. Human and the mixed-view remainder Non-human primates both belong to Primates. Other monocots is a permanent clade.

Representative tiers order familiar examples. Lead examples prioritize published tests, research models and economically important species. This ranking is independent of annotation quality. A display NCBI TaxID can identify a subspecies such as the domestic dog while evidence and counts stay with the species.

```js
import { loadRegistry } from './taxonomy/registry.mjs'
const registry = await loadRegistry()
const maize = registry.byTaxid.get(4577)
const familiar = registry.examples({clade: maize.clade}, 6)
const totals = registry.counts({branch: 'land-plants'})
```

The explorer accepts [species](https://eric-czech.github.io/marin-glm/#view=taxonomy&ncbi_taxid=4577), [clade](https://eric-czech.github.io/marin-glm/#view=taxonomy&clade=grasses) and [branch](https://eric-czech.github.io/marin-glm/#view=taxonomy&branch=land-plants) links.

## Species snapshot

The genome screen uses latest [GenBank and RefSeq assembly summaries](https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/) marked Full, collapsed to species using the [NCBI taxonomy dump](https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/). A binomial name filter accepts bracketed genera and the Candidatus prefix and excludes placeholders and hybrid names. Full includes drafts. The TSV retains 22 extra cellular records and 11 viral references outside that screen.

Each letter in `evidence` records a species-level finding. Different sources may refer to different assemblies.

| Flag | Meaning |
|---|---|
| G | Included in the named genome screen |
| C | Positive NCBI protein-coding gene count on a screened assembly |
| H | C on a chromosome-level or complete assembly |
| N | Positive NCBI non-coding gene count on a screened assembly |
| E | Gene build in [Ensembl 116](https://ftp.ensembl.org/pub/release-116/), [Genomes 63](https://ftp.ensemblgenomes.ebi.ac.uk/pub/release-63/) or [Rapid Release](https://ftp.ensembl.org/pub/rapid-release/) |
| P | Species matched to a [Phytozome bundle](https://portal.nersc.gov/cfs/plant/phytozome_bundle/) |
| A | Native CDS evidence in the original annotation screen (frozen flag) |

Genomes counts G. Gene sets counts G with any of C, E, P or A. Evals counts distinct identified eval species regardless of G. Missing evidence means coverage is unconfirmed. The gene-set screen does not assess annotation completeness or regulatory features.
