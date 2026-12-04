# Project taxonomy

[Explore the taxonomy](https://eric-czech.github.io/marin-glm/taxonomy/). Evaluations, Planning and Annotations use the same species registry. The matrix policy specifies individual breakouts, pooled branches and residual labels. The builder projects source records through these rules. The original published organism scope is preserved, including viral and unresolved records.

## Keys and joins

- [Taxonomy](../data/support/site/project-taxonomy.json) holds 23 readable branch paths, 80 comparison groups and 85 exclusive units. A unit belongs to one comparison group and one branch. The primate and rodent group has three units for primates, rodents and rabbits, and tree shrews and colugos. Use the string keys as stable IDs. Labels and paths can change.
- [Species](../data/support/site/project-species.tsv.gz) is a gzipped UTF-8 TSV. Join on NCBI species `taxid`. Each cellular record has one `unit`. Look up its `branch` and `group` in the taxonomy. The three non-flowering land plant units share one group, and two remaining flowering plant units share another. Sum by group for comparisons.
- `atlas_key` joins to `species` in the [annotation atlas](../data/project.sqlite.gz), including `ref` for identified evaluation species and `tasks` for their catalogue counts. Atlas keys preserve original names. Atlas records without taxonomy IDs were matched by exact name. The 11 viral references live in a separate JSON list outside the cellular groups.
- For new taxa, resolve merged IDs and subspecies to the current species with [NCBI Taxonomy](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/data-processing/taxonomy-processing/taxonomy/). Supply the complete lineage **including the species** to `classifyLineage(definition, taxids)`. A unit matches any included ID and no excluded ID. Overlaps throw, unmatched lineages return null. Leave incomplete lineages unresolved because broad remainder groups can match partial paths.

## Display order

Two tier 1 examples lead each unit. At least one has a catalogued eval wherever one is known. Other choices emphasize research models, crops, domesticated species and recognizable examples. Tier 2 adds breadth. Within each tier, array order matters. Branches pin two of their units’ leads. Other catalogued eval species follow automatically, ordered by task count. Other species remain searchable. These tiers are editorial and say nothing about annotation quality or training eligibility.

The optional `label`, `alias` and `synonyms` are display or search names. A `displayTaxid` can identify a subspecies, such as domestic dog, while the counts and evidence belong to the parent species. Microbes without familiar names may have short descriptive labels.

## Browser API

```js
import { loadRegistry } from './taxonomy/registry.mjs'
const registry = await loadRegistry()
const maize = registry.byTaxid.get(4577)
const familiar = registry.examples({group: maize.group}, 6)
const totals = registry.counts({branch: maize.branch})
```

Both helpers accept a unit, group or branch filter. The registry also exposes `byAtlasName`. Display `label || alias || name` and use `name` for the NCBI scientific name. The preview accepts links such as [maize](https://eric-czech.github.io/marin-glm/taxonomy/#taxid=4577) and [monocots](https://eric-czech.github.io/marin-glm/taxonomy/#branch=monocots).

## Species snapshot

The genome screen uses latest [GenBank and RefSeq assembly summaries](https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/) marked Full, collapsed to species using the [NCBI taxonomy dump](https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/). A binomial name filter accepts bracketed genera and the Candidatus prefix and excludes placeholders and hybrid names. Full includes drafts. The TSV retains 22 extra atlas or example records outside that screen.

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
