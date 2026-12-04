# Species holdouts and annotation coverage · 4 December 2026

[Planning](https://eric-czech.github.io/marin-glm/#view=plan) proposes one development species (ID) and one final-only species (OD) in each of 85 cellular clades. Two already-reserved relatives contribute one feature each. [Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) shows the evidence, exclusions and nearest training candidates. No training corpus or test examples have been built.

## What changed

75 clades changed at least one focal assignment. Of 170 slots, 52 kept the same species and role, 14 switched sides and 104 went to species that were previously nonfocal. The table compares the old choices and radii to the new ones on **the same verified tree and evidence inventory**. The third column repeats the search without requiring the five species in the [published suite](evaluation-policy.md). All measurements exclude supplemental features unless indicated.

| Planning measure | Previous choices | Selected | Without published requirements |
|---|---:|---:|---:|
| Clades sharing any counted T1 feature | 24 | **41** | 41 |
| Clades sharing a T1 feature with spatial support | 22 | **41** | 41 |
| Clades sharing a T1 or T2 feature with spatial support | 78 | **85** | 85 |
| Clades with similar genome gaps | 76 | **79** | 79 |
| Supported, distance-matched clade × feature comparisons, T1 eval and head | 21 | **67** | 67 |
| Same measure, T1 + T2 eval and head | 243 | **311** | 313 |
| OD focal species whose genome gap widens | 78 | **68** | 68 |
| Species reserved from both training stages | 417 | **399** | 392 |
| Retained species with counted T1 labels | 397 | **394** | 394 |
| Retained species with counted T1 or T2 labels | 1,009 | **1,100** | 1,100 |

The old manifest had 418 species. One former relative lacks a verified tip and stays outside the candidate pool. Relative to that manifest, 187 species remain reserved, 212 join and 230 become eligible again. The six published selections remain aligned. With no published requirements, four clades change and the paired T1 result stays the same.

## How the choices were made

- **Evidence first.** Consider dated candidates with counted CDS labels from at least one provider beyond Carbon-A or TOGA. Favor shared T1 coverage with spatial support, then T1 + T2 breadth, then one-sided coverage. Give promoters and enhancers extra weight, especially with a shared provider. Silencers contribute no selection weight. Published reference status is a small preference. No tier is raised by agreement between providers.
- **Comparable development and final tests.** Measure each species’ gap to the nearest retained genome and separately to the nearest retained donor with counted labels for the feature. Compare ID and OD under T1 and T1 + T2 head training. A match means the two gaps differ by at most 5 Myr or by a factor of at most 1.5. Similarity at long distances counts too.
- **Preserve training options.** Penalize losing genomes, annotated relatives, evaluation references and the last local donors. Keep human, fission yeast, *E. coli* and rice eligible for their scarce T1 labels. Human and fission yeast are the only counted T1 snRNA and snoRNA donors. Every clade retains at least two counted T1 or T2 CDS candidates beyond Carbon-A and TOGA.
- **Search.** [The selection code](../scripts/annotations/selection.py) ranks feasible ordered pairs and radius choices in each clade. It starts with the smallest candidate pools and recalculates distances with other clades’ reservations in place until the choices stabilize. The numerical weights are planning judgments. This is a local search. Starting with the largest pools instead produced identical pairs and radii. The sparse residual eukaryote clade permits two sister species closer to each other than to retained genomes. Both are well outside each other’s exclusion radius.

## What stays out of training

| Role | Focal | Other reserved species | Of those, selected for a feature |
|---|---:|---:|---:|
| ID · development | 85 | 45 | 1 |
| OD · final only | 85 | 184 | 1 |

Exclude all [399 reserved species](../data/support/site/species-reservations.tsv) from gLM and annotation-head training, including their strains and assemblies. Screen additions against every focal species, including across clade boundaries. Require separate clearance for undated species. Conserved sequence and documented label transfers alone trigger no additional exclusions. Keep OD and its relatives sealed until the model and protocols are fixed. An isolated published benchmark readout can fit on its designated training split.

**OD** excludes splits strictly younger than 10 Myr in 84 clades. Nightshades use 5 Myr, preserving 43 more candidates and separating the tomato and potato reservations. **OD\*** marks 17 natural gaps where no additional genome is removed. Seven of those clades lack any reference-backed candidate with a buffer. In ten, broader evidence or a better comparison outweighs creating a buffer. **ID** holds out the species alone in 74 clades. Seven use 5 Myr and four use 10 Myr.

**Training remains provisional.** Of 51,557 screened genome species, 24,753 have verified dates and 24,355 remain eligible. One reserved species, *Miscanthus sinensis*, has a date but falls outside the genome screen. Among 1,616 species reviewed for annotations, 1,197 remain DNA candidates. Another 95 reservations come from the genome screen alone. Their annotation coverage is unknown. The published-evaluation inventory contributes 38 focal species, three relatives and 156 retained genome candidates. The remaining 34 lie outside the eligible pool.

For gLM sampling, unlabeled DNA remains eligible. Stratify labeled windows by provider and T1–3. For the annotation head, start with T1 positives and compare adding T2. Missing labels remain unsupervised. T4 and unresolved evidence supply no positive labels.

### Decisions worth reviewing

- **Grasses.** Sorghum ID and maize OD give the only spatially supported T1 enhancer pair within a clade. The same Plant STARR-seq assay supplies both sides. Rice retains 12,597 T1 enhancer windows from a different assay. The alternative wheat OD plan reserved ten fewer species but lacked this pair. Sorghum’s ID buffer includes sugarcane. All four species with counted Plant STARR-seq labels in this inventory are held out.
- **Mammals.** Rhesus macaque ID and common marmoset OD retain human as a training candidate. Rat ID and mouse OD share multiple T1 targets. Pig ID and cattle OD share regulatory evidence. Pig’s inferred T2 silencer labels and mouse’s T1 reporter labels form an exploratory cross-clade comparison. Assay and tier differ. Silencers have no within-clade pair.
- **Other concentrated costs.** The wild apple OD buffer excludes 25 relatives, including domestic apple. Wild apple has stronger coding evidence. A 5 Myr rule would still exclude the same relatives. The primate pair removes 22 relatives. Bryophytes, gymnosperms, budding yeasts and residual eukaryotes lose their last local counted T1 CDS donor and retain T2 alternatives.
- **Six mismatched genome gaps.** Marsupials retain a shared liver assay. The remaining ray-finned fish pair covers more RNA classes than the matched cod–pollack alternative and removes fewer genomes. Ferns and gymnosperms preserve shared T1 features. Dothideomycetes and the remaining ascomycetes keep broader shared labels. These six pairs still support within-clade coverage comparisons. The site also looks for other ID controls in the same broad lineage.

### Selected relatives

| Role | Relative | Supported addition | Windows / full contexts on one RefSeq reference |
|---|---|---|---:|
| ID+ | *Solanum pennellii* | T1 CDS. Tomato has only 19 T1 windows. | 55,007 / 3,394 |
| OD+ | *Arabidopsis lyrata* | T2 lncRNA. *A. thaliana* lacks counted T1 or T2 windows. | 4,185 / 1,089 |

These two fill gaps opposite an already-supported focal species. Their **own** genome and label gaps match that species under both head policies. Each side has a qualifying release from a shared provider. No new species is excluded. Planning includes only the listed features for these relatives. Annotations retains all their evidence.

## What the panel can measure

41 clades have two dated species with counted T1 evidence for the same feature. The panel reaches all 41, comprising 28 animal and 13 green-plant clades. CDS and introns dominate. Fold in T2 for broader RNA coverage and the remaining lineages. Focal coverage grows from 215 to 1,162 counted species × feature cells. The two supplements bring these to 216 and 1,164. Each focal cell has a counted option beyond Carbon-A and TOGA.

Each entry below is **T1 / T1 + T2**. The species columns require a named reference and a counted positive 2,048 bp window. “Paired” counts clades with such labels on both focal species. “Supported” requires at least 100 positive windows and 10 positive 131,072 bp contexts in a single release on each side. “Matched” additionally requires similar genome and feature gaps, using the indicated threshold for both evaluation and head training.

| Feature | ID | OD | Retained | Paired | Supported | Matched |
|---|---:|---:|---:|---:|---:|---:|
| CDS | 42 / 85 | 43 / 85 | 354 / 1,077 | 41 / 85 | 40 / 85 | 30 / 71 |
| 5′ UTR | 2 / 55 | 1 / 53 | 5 / 606 | 1 / 50 | 1 / 50 | 1 / 33 |
| 3′ UTR | 7 / 54 | 5 / 52 | 28 / 601 | 3 / 50 | 2 / 49 | 1 / 33 |
| Intron | 41 / 60 | 43 / 60 | 384 / 720 | 41 / 60 | 41 / 56 | 30 / 43 |
| Promoter | 6 / 10 | 8 / 10 | 18 / 21 | 4 / 6 | 4 / 6 | 3 / 4 |
| Enhancer | 5 / 8 | 4 / 7 | 9 / 13 | 2 / 6 | 1 / 6 | 1 / 5 |
| Silencer | 0 / 1 | 1 / 1 | 2 / 2 | 0 / 0 | 0 / 0 | 0 / 0 |
| tRNA | 2 / 83 | 2 / 83 | 4 / 874 | 1 / 82 | 1 / 48 | 1 / 33 |
| rRNA | 0 / 81 | 0 / 80 | 3 / 842 | 0 / 78 | 0 / 27 | 0 / 21 |
| lncRNA | 2 / 41 | 1 / 41 | 2 / 463 | 1 / 40 | 0 / 40 | 0 / 29 |
| snRNA | 0 / 54 | 0 / 52 | 2 / 581 | 0 / 51 | 0 / 31 | 0 / 20 |
| snoRNA | 0 / 55 | 0 / 51 | 2 / 592 | 0 / 50 | 0 / 28 | 0 / 19 |

At least one supported feature matches both gaps in **32 clades at T1** and **75 at T1 + T2**. Of the 67 and 311 matched comparisons, respectively, 65 and 292 also have a shared provider beyond Carbon-A and TOGA with spatial support on each side. A provider can use different assays, tissues or evidence rules. Compare these before interpreting differences as effects of divergence.

| Supported, matched clade × feature comparisons | T1 head | T1 + T2 head |
|---|---:|---:|
| T1 evaluation | 67 | 70 |
| T1 + T2 evaluation | 363 | 311 |

A larger head pool can shorten only one side’s gap. Conversely, a match can arise because both species are far from the same sparse T1 pool. Adding T2 to head training shortens the gap in 89 of the 215 T1 evaluation cells and 976 of the 1,162 T1 + T2 cells. Recompute distances against the actual training mixture. Counts describe positive coverage. They establish neither independent sample size, verified negatives nor prediction accuracy.

## TimeTree placements

Distance is the **youngest common-ancestor age on [TimeTree 6](https://timetree.org/downloads)** between a species and any eligible training species. [NCBI Taxonomy](https://www.ncbi.nlm.nih.gov/taxonomy) resolves species identity, aliases and named infraspecific tips. It supplies no dates.

The [TimeTree FAQ](https://timetree.org/faqs) describes substitutions in uploaded lists. An exported Newick label can still show the requested name. This review used five native species trees, checked remaining uploaded labels against the actual tip names, rejected substitutions and verified that shared anchors join consistently. The broader screen includes 51,545 original species and 12 additional accession-backed records. The older 30,664 dated-genome estimate used a different screen and more permissive matching.

The private distance report gives the full ranges, density and species at the extremes. The public site displays donor identities and comparison decisions. Raw trees, tip crosswalks and numerical ages stay local under TimeTree’s reuse terms. See the [data dictionary](data.md), [provider review](annotation-sources.md) and [synthesis methods for TimeTree 5](https://doi.org/10.1093/molbev/msac174).

## Focal choices by clade

Radii and relatives are **ID / OD**. An asterisk marks a natural OD gap. Shared counts require spatial support and are **T1 / T1 + T2**. Matched counts also require both gaps to agree at the corresponding head threshold. Retained CDS counts dated, screened species with counted T1 or T2 labels. Species link to their evidence.

| Clade | ID | OD | Radius (Myr) | Relatives | Shared | Matched | Genome gaps | Retained CDS |
|---|---|---|---:|---:|---:|---:|---|---:|
| Primates | [Macaca mulatta](https://eric-czech.github.io/marin-glm/#view=annotations&species=9544) | [Callithrix jacchus](https://eric-czech.github.io/marin-glm/#view=annotations&species=9483) | 5/10 | 14/8 | 3/11 | 1/4 | Similar | 31 |
| Rodents & rabbits | [Rattus norvegicus](https://eric-czech.github.io/marin-glm/#view=annotations&species=10116) | [Mus musculus](https://eric-czech.github.io/marin-glm/#view=annotations&species=10090) | 0/10 | 0/8 | 6/10 | 6/10 | Similar | 22 |
| Tree shrews & colugos | [Tupaia belangeri](https://eric-czech.github.io/marin-glm/#view=annotations&species=37347) | [Galeopterus variegatus](https://eric-czech.github.io/marin-glm/#view=annotations&species=482537) * | 0/10 | 0/0 | 2/6 | 0/4 | Similar | 2 |
| Hoofed mammals & whales | [Sus scrofa](https://eric-czech.github.io/marin-glm/#view=annotations&species=9823) | [Bos taurus](https://eric-czech.github.io/marin-glm/#view=annotations&species=9913) | 5/10 | 1/8 | 4/11 | 2/10 | Similar | 26 |
| Carnivorans | [Felis catus](https://eric-czech.github.io/marin-glm/#view=annotations&species=9685) | [Mustela putorius](https://eric-czech.github.io/marin-glm/#view=annotations&species=9668) | 5/10 | 2/10 | 2/10 | 0/2 | Similar | 23 |
| Bats | [Phyllostomus discolor](https://eric-czech.github.io/marin-glm/#view=annotations&species=89673) | [Myotis davidii](https://eric-czech.github.io/marin-glm/#view=annotations&species=225400) | 0/10 | 0/1 | 2/9 | 2/9 | Similar | 14 |
| Other mammals | [Sarcophilus harrisii](https://eric-czech.github.io/marin-glm/#view=annotations&species=9305) | [Monodelphis domestica](https://eric-czech.github.io/marin-glm/#view=annotations&species=13616) * | 0/10 | 0/0 | 2/10 | 0/0 | Differ | 17 |
| Landfowl & waterfowl | [Oxyura jamaicensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=8884) | [Coturnix japonica](https://eric-czech.github.io/marin-glm/#view=annotations&species=93934) | 0/10 | 0/1 | 2/7 | 2/7 | Similar | 11 |
| Perching birds | [Cyanistes caeruleus](https://eric-czech.github.io/marin-glm/#view=annotations&species=156563) | [Parus major](https://eric-czech.github.io/marin-glm/#view=annotations&species=9157) | 0/10 | 0/1 | 2/7 | 2/7 | Similar | 12 |
| Other birds | [Pygoscelis adeliae](https://eric-czech.github.io/marin-glm/#view=annotations&species=9238) | [Buteo buteo](https://eric-czech.github.io/marin-glm/#view=annotations&species=30397) | 0/10 | 0/4 | 2/7 | 2/7 | Similar | 18 |
| Carp, catfish, herring & relatives | [Sinocyclocheilus rhinocerous](https://eric-czech.github.io/marin-glm/#view=annotations&species=307959) | [Carassius auratus](https://eric-czech.github.io/marin-glm/#view=annotations&species=7957) | 0/10 | 0/2 | 2/9 | 2/9 | Similar | 13 |
| Percomorph fish | [Oryzias latipes](https://eric-czech.github.io/marin-glm/#view=annotations&species=8090) | [Austrofundulus limnaeus](https://eric-czech.github.io/marin-glm/#view=annotations&species=52670) | 0/10 | 0/2 | 2/8 | 2/8 | Similar | 35 |
| Salmon, trout, pike & relatives | [Salmo trutta](https://eric-czech.github.io/marin-glm/#view=annotations&species=8032) | [Oncorhynchus gorbuscha](https://eric-czech.github.io/marin-glm/#view=annotations&species=8017) | 0/10 | 0/2 | 2/9 | 2/9 | Similar | 8 |
| Other ray-finned fish | [Scleropages formosus](https://eric-czech.github.io/marin-glm/#view=annotations&species=113540) | [Anguilla anguilla](https://eric-czech.github.io/marin-glm/#view=annotations&species=7936) | 0/10 | 0/1 | 2/8 | 0/0 | Differ | 9 |
| Other fish | [Petromyzon marinus](https://eric-czech.github.io/marin-glm/#view=annotations&species=7757) | [Lampetra fluviatilis](https://eric-czech.github.io/marin-glm/#view=annotations&species=7748) | 0/10 | 0/2 | 2/9 | 2/9 | Similar | 10 |
| Amphibians | [Lithobates pipiens](https://eric-czech.github.io/marin-glm/#view=annotations&species=8404) | [Rana temporaria](https://eric-czech.github.io/marin-glm/#view=annotations&species=8407) * | 0/10 | 0/0 | 2/9 | 2/8 | Similar | 11 |
| Non-avian reptiles | [Lepidochelys kempii](https://eric-czech.github.io/marin-glm/#view=annotations&species=8472) | [Thamnophis elegans](https://eric-czech.github.io/marin-glm/#view=annotations&species=35005) | 5/10 | 1/5 | 2/8 | 2/5 | Similar | 13 |
| Butterflies & moths | [Vanessa cardui](https://eric-czech.github.io/marin-glm/#view=annotations&species=171605) | [Spodoptera litura](https://eric-czech.github.io/marin-glm/#view=annotations&species=69820) | 0/10 | 0/2 | 2/7 | 0/7 | Similar | 32 |
| Flies & mosquitoes | [Drosophila ficusphila](https://eric-czech.github.io/marin-glm/#view=annotations&species=30025) | [Drosophila elegans](https://eric-czech.github.io/marin-glm/#view=annotations&species=30023) | 0/10 | 0/1 | 2/6 | 2/6 | Similar | 30 |
| Bees, wasps & ants | [Habropoda laboriosa](https://eric-czech.github.io/marin-glm/#view=annotations&species=597456) | [Pogonomyrmex barbatus](https://eric-czech.github.io/marin-glm/#view=annotations&species=144034) | 0/10 | 0/1 | 2/7 | 2/7 | Similar | 41 |
| Beetles | [Dendroctonus ponderosae](https://eric-czech.github.io/marin-glm/#view=annotations&species=77166) | [Ips typographus](https://eric-czech.github.io/marin-glm/#view=annotations&species=55986) | 0/10 | 0/1 | 2/6 | 2/6 | Similar | 13 |
| True bugs & relatives | [Acyrthosiphon pisum](https://eric-czech.github.io/marin-glm/#view=annotations&species=7029) | [Diuraphis noxia](https://eric-czech.github.io/marin-glm/#view=annotations&species=143948) * | 0/10 | 0/0 | 2/7 | 2/7 | Similar | 12 |
| Other hexapods | [Chrysoperla carnea](https://eric-czech.github.io/marin-glm/#view=annotations&species=189513) | [Ischnura elegans](https://eric-czech.github.io/marin-glm/#view=annotations&species=197161) * | 0/10 | 0/0 | 2/8 | 2/8 | Similar | 13 |
| Crustaceans | [Homarus americanus](https://eric-czech.github.io/marin-glm/#view=annotations&species=6706) | [Daphnia pulicaria](https://eric-czech.github.io/marin-glm/#view=annotations&species=35523) | 0/10 | 0/1 | 2/8 | 0/0 | Similar | 10 |
| Other arthropods | [Ixodes scapularis](https://eric-czech.github.io/marin-glm/#view=annotations&species=6945) | [Parasteatoda tepidariorum](https://eric-czech.github.io/marin-glm/#view=annotations&species=114398) * | 0/10 | 0/0 | 2/8 | 0/4 | Similar | 9 |
| Mollusks | [Euprymna scolopes](https://eric-czech.github.io/marin-glm/#view=annotations&species=6613) | [Octopus bimaculoides](https://eric-czech.github.io/marin-glm/#view=annotations&species=37653) | 0/10 | 0/3 | 2/8 | 2/8 | Similar | 14 |
| Roundworms | [Caenorhabditis remanei](https://eric-czech.github.io/marin-glm/#view=annotations&species=31234) | [Caenorhabditis brenneri](https://eric-czech.github.io/marin-glm/#view=annotations&species=135651) * | 0/10 | 0/0 | 0/3 | 0/3 | Similar | 10 |
| Flatworms | [Schistocephalus solidus](https://eric-czech.github.io/marin-glm/#view=annotations&species=70667) | [Taenia asiatica](https://eric-czech.github.io/marin-glm/#view=annotations&species=60517) | 0/10 | 0/5 | 0/3 | 0/2 | Similar | 7 |
| Cnidarians | [Acropora palmata](https://eric-czech.github.io/marin-glm/#view=annotations&species=6131) | [Acropora millepora](https://eric-czech.github.io/marin-glm/#view=annotations&species=45264) | 0/10 | 0/1 | 2/8 | 2/8 | Similar | 10 |
| Other invertebrates | [Saccoglossus kowalevskii](https://eric-czech.github.io/marin-glm/#view=annotations&species=10224) | [Amphimedon queenslandica](https://eric-czech.github.io/marin-glm/#view=annotations&species=400682) * | 0/10 | 0/0 | 2/5 | 2/5 | Similar | 15 |
| Green algae | [Volvox carteri](https://eric-czech.github.io/marin-glm/#view=annotations&species=3067) | [Ostreococcus sp. 'lucimarinus'](https://eric-czech.github.io/marin-glm/#view=annotations&species=242159) * | 0/10 | 0/0 | 0/4 | 0/1 | Similar | 7 |
| Mosses & relatives | [Ceratodon purpureus](https://eric-czech.github.io/marin-glm/#view=annotations&species=3225) | [Physcomitrium patens](https://eric-czech.github.io/marin-glm/#view=annotations&species=3218) * | 0/10 | 0/0 | 0/7 | 0/7 | Similar | 3 |
| Ferns & lycophytes | [Adiantum capillus-veneris](https://eric-czech.github.io/marin-glm/#view=annotations&species=13818) | [Azolla caroliniana](https://eric-czech.github.io/marin-glm/#view=annotations&species=39631) | 0/10 | 0/2 | 2/7 | 0/0 | Differ | 6 |
| Gymnosperms | [Cupressus sempervirens](https://eric-czech.github.io/marin-glm/#view=annotations&species=13469) | [Taxus baccata](https://eric-czech.github.io/marin-glm/#view=annotations&species=25629) * | 0/10 | 0/0 | 2/9 | 0/0 | Differ | 6 |
| Grasses | [Sorghum bicolor](https://eric-czech.github.io/marin-glm/#view=annotations&species=4558) | [Zea mays](https://eric-czech.github.io/marin-glm/#view=annotations&species=4577) | 10/10 | 15/1 | 4/11 | 4/11 | Similar | 37 |
| Other monocots | [Curcuma longa](https://eric-czech.github.io/marin-glm/#view=annotations&species=136217) | [Zingiber officinale](https://eric-czech.github.io/marin-glm/#view=annotations&species=94328) | 0/10 | 0/1 | 2/8 | 2/8 | Similar | 24 |
| Mustard family | [Camelina sativa](https://eric-czech.github.io/marin-glm/#view=annotations&species=90675) | [Arabidopsis thaliana](https://eric-czech.github.io/marin-glm/#view=annotations&species=3702) | 5/10 | 1/6 | 2/7 | 2/7 | Similar | 13 |
| Legumes | [Phaseolus vulgaris](https://eric-czech.github.io/marin-glm/#view=annotations&species=3885) | [Glycine max](https://eric-czech.github.io/marin-glm/#view=annotations&species=3847) | 10/10 | 2/3 | 2/9 | 2/9 | Similar | 22 |
| Rose family | [Prunus avium](https://eric-czech.github.io/marin-glm/#view=annotations&species=42229) | [Malus sylvestris](https://eric-czech.github.io/marin-glm/#view=annotations&species=3752) | 0/10 | 0/25 | 2/9 | 2/9 | Similar | 13 |
| Other rosids | [Carya illinoinensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=32201) | [Juglans regia](https://eric-czech.github.io/marin-glm/#view=annotations&species=51240) | 0/10 | 0/1 | 2/9 | 2/8 | Similar | 53 |
| Nightshades | [Solanum lycopersicum](https://eric-czech.github.io/marin-glm/#view=annotations&species=4081) | [Solanum tuberosum](https://eric-czech.github.io/marin-glm/#view=annotations&species=4113) | 5/5 | 5/2 | 1/9 | 1/9 | Similar | 9 |
| Daisy family | [Cynara cardunculus](https://eric-czech.github.io/marin-glm/#view=annotations&species=4265) | [Lactuca sativa](https://eric-czech.github.io/marin-glm/#view=annotations&species=4236) | 0/10 | 0/3 | 2/9 | 2/2 | Similar | 7 |
| Other asterids | [Salvia splendens](https://eric-czech.github.io/marin-glm/#view=annotations&species=180675) | [Ipomoea nil](https://eric-czech.github.io/marin-glm/#view=annotations&species=35883) | 0/10 | 0/1 | 2/9 | 2/9 | Similar | 20 |
| Other eudicots | [Papaver somniferum](https://eric-czech.github.io/marin-glm/#view=annotations&species=3469) | [Chenopodium album](https://eric-czech.github.io/marin-glm/#view=annotations&species=3559) | 0/10 | 0/1 | 2/9 | 1/0 | Similar | 17 |
| Other flowering plants | [Nuphar pumila](https://eric-czech.github.io/marin-glm/#view=annotations&species=38861) | [Nymphaea micrantha](https://eric-czech.github.io/marin-glm/#view=annotations&species=288675) * | 0/10 | 0/0 | 2/9 | 2/1 | Similar | 5 |
| Budding yeasts | [Saccharomyces cerevisiae](https://eric-czech.github.io/marin-glm/#view=annotations&species=4932) | [Saccharomyces eubayanus](https://eric-czech.github.io/marin-glm/#view=annotations&species=1080349) | 10/10 | 2/1 | 0/2 | 0/2 | Similar | 8 |
| Sordariomycetes | [Chaetomium globosum](https://eric-czech.github.io/marin-glm/#view=annotations&species=38033) | [Trichoderma reesei](https://eric-czech.github.io/marin-glm/#view=annotations&species=51453) | 0/10 | 0/1 | 0/3 | 0/3 | Similar | 12 |
| Eurotiomycetes | [Aspergillus nidulans](https://eric-czech.github.io/marin-glm/#view=annotations&species=162425) | [Aspergillus oryzae](https://eric-czech.github.io/marin-glm/#view=annotations&species=5062) | 0/10 | 0/5 | 0/3 | 0/3 | Similar | 7 |
| Dothideomycetes | [Aureobasidium pullulans](https://eric-czech.github.io/marin-glm/#view=annotations&species=5580) | [Zymoseptoria tritici](https://eric-czech.github.io/marin-glm/#view=annotations&species=1047171) | 10/10 | 1/1 | 0/5 | 0/0 | Differ | 7 |
| Other ascomycetes | [Schizosaccharomyces cryophilus](https://eric-czech.github.io/marin-glm/#view=annotations&species=866546) | [Schizosaccharomyces octosporus](https://eric-czech.github.io/marin-glm/#view=annotations&species=4899) | 0/10 | 0/1 | 0/5 | 0/0 | Differ | 9 |
| Agaricomycotina | [Coprinopsis cinerea](https://eric-czech.github.io/marin-glm/#view=annotations&species=5346) | [Schizophyllum commune](https://eric-czech.github.io/marin-glm/#view=annotations&species=5334) | 0/10 | 0/1 | 0/5 | 0/0 | Similar | 12 |
| Other basidiomycetes | [Mycosarcoma maydis](https://eric-czech.github.io/marin-glm/#view=annotations&species=5270) | [Moesziomyces antarcticus](https://eric-czech.github.io/marin-glm/#view=annotations&species=84753) * | 0/10 | 0/0 | 0/2 | 0/2 | Similar | 3 |
| Other fungi | [Phycomyces nitens](https://eric-czech.github.io/marin-glm/#view=annotations&species=269771) | [Podila humilis](https://eric-czech.github.io/marin-glm/#view=annotations&species=64523) | 0/10 | 0/1 | 0/4 | 0/4 | Similar | 2 |
| Stramenopiles | [Phaeodactylum tricornutum](https://eric-czech.github.io/marin-glm/#view=annotations&species=2850) | [Thalassiosira pseudonana](https://eric-czech.github.io/marin-glm/#view=annotations&species=35128) * | 0/10 | 0/0 | 0/4 | 0/4 | Similar | 5 |
| Alveolates | [Tetrahymena thermophila](https://eric-czech.github.io/marin-glm/#view=annotations&species=5911) | [Plasmodium falciparum](https://eric-czech.github.io/marin-glm/#view=annotations&species=5833) | 0/10 | 0/2 | 0/4 | 0/2 | Similar | 14 |
| Discoba | [Leishmania mexicana](https://eric-czech.github.io/marin-glm/#view=annotations&species=5665) | [Leishmania infantum](https://eric-czech.github.io/marin-glm/#view=annotations&species=5671) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 8 |
| Other eukaryotes | [Dictyostelium purpureum](https://eric-czech.github.io/marin-glm/#view=annotations&species=5786) | [Dictyostelium discoideum](https://eric-czech.github.io/marin-glm/#view=annotations&species=44689) * | 0/10 | 0/0 | 0/3 | 0/3 | Similar | 3 |
| Hyphomicrobiales | [Mesorhizobium opportunistum](https://eric-czech.github.io/marin-glm/#view=annotations&species=593909) | [Nitratireductor aquibiodomus](https://eric-czech.github.io/marin-glm/#view=annotations&species=204799) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 9 |
| Other Alphaproteobacteria | [Qipengyuania flava](https://eric-czech.github.io/marin-glm/#view=annotations&species=192812) | [Qipengyuania aquimaris](https://eric-czech.github.io/marin-glm/#view=annotations&species=255984) | 5/10 | 1/1 | 0/1 | 0/1 | Similar | 6 |
| Enterobacterales | [Serratia symbiotica](https://eric-czech.github.io/marin-glm/#view=annotations&species=138074) | [Gibbsiella dentisursi](https://eric-czech.github.io/marin-glm/#view=annotations&species=796890) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 10 |
| Pseudomonadales | [Marinobacter daqiaonensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=650891) | [Marinobacter litoralis](https://eric-czech.github.io/marin-glm/#view=annotations&species=187981) | 0/10 | 0/2 | 0/1 | 0/1 | Similar | 11 |
| Vibrionales | [Vibrio gallicus](https://eric-czech.github.io/marin-glm/#view=annotations&species=190897) | [Aliivibrio fischeri](https://eric-czech.github.io/marin-glm/#view=annotations&species=668) | 0/10 | 0/5 | 0/1 | 0/1 | Similar | 7 |
| Alteromonadales | [Alteromonas hispanica](https://eric-czech.github.io/marin-glm/#view=annotations&species=315421) | [Alteromonas macleodii](https://eric-czech.github.io/marin-glm/#view=annotations&species=28108) | 0/10 | 0/5 | 0/1 | 0/1 | Similar | 6 |
| Other Gammaproteobacteria | [Xanthomonas campestris](https://eric-czech.github.io/marin-glm/#view=annotations&species=339) | [Methylophaga nitratireducenticrescens](https://eric-czech.github.io/marin-glm/#view=annotations&species=754476) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 8 |
| Other Proteobacteria | [Neisseria animalis](https://eric-czech.github.io/marin-glm/#view=annotations&species=492) | [Chromobacterium violaceum](https://eric-czech.github.io/marin-glm/#view=annotations&species=536) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 10 |
| Micrococcales | [Micrococcus luteus](https://eric-czech.github.io/marin-glm/#view=annotations&species=1270) | [Frondihabitans cladoniiphilus](https://eric-czech.github.io/marin-glm/#view=annotations&species=715785) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 6 |
| Kitasatosporales | [Streptomyces radiopugnans](https://eric-czech.github.io/marin-glm/#view=annotations&species=403935) | [Kitasatospora griseola](https://eric-czech.github.io/marin-glm/#view=annotations&species=2064) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 7 |
| Mycobacteriales | [Rhodococcus wratislaviensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=44752) | [Corynebacterium glutamicum](https://eric-czech.github.io/marin-glm/#view=annotations&species=1718) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 15 |
| Other Actinomycetota | [Saccharopolyspora taberi](https://eric-czech.github.io/marin-glm/#view=annotations&species=60895) | [Bifidobacterium longum](https://eric-czech.github.io/marin-glm/#view=annotations&species=216816) | 0/10 | 0/2 | 0/1 | 0/1 | Similar | 5 |
| Caryophanales | [Salisediminibacterium selenitireducens](https://eric-czech.github.io/marin-glm/#view=annotations&species=85683) | [Psychrobacillus psychrotolerans](https://eric-czech.github.io/marin-glm/#view=annotations&species=126156) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 18 |
| Lactobacillales | [Lactococcus lactis](https://eric-czech.github.io/marin-glm/#view=annotations&species=1358) | [Streptococcus pyogenes](https://eric-czech.github.io/marin-glm/#view=annotations&species=1314) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 16 |
| Clostridia | [Clostridium perfringens](https://eric-czech.github.io/marin-glm/#view=annotations&species=1502) | [Enterocloster clostridioformis](https://eric-czech.github.io/marin-glm/#view=annotations&species=1531) | 0/10 | 0/5 | 0/1 | 0/1 | Similar | 10 |
| Other Bacillota | [Helcococcus kunzii](https://eric-czech.github.io/marin-glm/#view=annotations&species=40091) | [Megasphaera sueciensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=349094) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 8 |
| Flavobacteriia | [Psychroflexus tropicus](https://eric-czech.github.io/marin-glm/#view=annotations&species=197345) | [Zunongwangia mangrovi](https://eric-czech.github.io/marin-glm/#view=annotations&species=1334022) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 8 |
| Bacteroidia | [Bacteroides thetaiotaomicron](https://eric-czech.github.io/marin-glm/#view=annotations&species=818) | [Porphyromonas gingivicanis](https://eric-czech.github.io/marin-glm/#view=annotations&species=266762) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 7 |
| Other Bacteroidota | [Dyadobacter fermentans](https://eric-czech.github.io/marin-glm/#view=annotations&species=94254) | [Spirosoma linguale](https://eric-czech.github.io/marin-glm/#view=annotations&species=108) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 9 |
| Cyanobacteria | [Halotia branconii](https://eric-czech.github.io/marin-glm/#view=annotations&species=1620816) | [Microcystis aeruginosa](https://eric-czech.github.io/marin-glm/#view=annotations&species=1126) | 0/10 | 0/5 | 0/1 | 0/1 | Similar | 8 |
| Thermodesulfobacteriota | [Desulfocurvus vexinensis](https://eric-czech.github.io/marin-glm/#view=annotations&species=399548) | [Desulfobacter hydrogenophilus](https://eric-czech.github.io/marin-glm/#view=annotations&species=2291) | 0/10 | 0/3 | 0/1 | 0/1 | Similar | 9 |
| Mycoplasmatota | [Spiroplasma citri](https://eric-czech.github.io/marin-glm/#view=annotations&species=2133) | [Acholeplasma laidlawii](https://eric-czech.github.io/marin-glm/#view=annotations&species=2148) * | 0/10 | 0/0 | 0/1 | 0/0 | Similar | 9 |
| Campylobacterota | [Campylobacter hyointestinalis](https://eric-czech.github.io/marin-glm/#view=annotations&species=198) | [Helicobacter pylori](https://eric-czech.github.io/marin-glm/#view=annotations&species=210) | 0/10 | 0/9 | 0/1 | 0/1 | Similar | 8 |
| Spirochetes | [Brachyspira pilosicoli](https://eric-czech.github.io/marin-glm/#view=annotations&species=52584) | [Treponema denticola](https://eric-czech.github.io/marin-glm/#view=annotations&species=158) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 5 |
| Other bacteria | [Thermus thermophilus](https://eric-czech.github.io/marin-glm/#view=annotations&species=274) | [Deinococcus radiodurans](https://eric-czech.github.io/marin-glm/#view=annotations&species=1299) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 9 |
| Halobacteria | [Halobacterium salinarum](https://eric-czech.github.io/marin-glm/#view=annotations&species=2242) | [Natrinema longum](https://eric-czech.github.io/marin-glm/#view=annotations&species=370324) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 8 |
| Other Methanobacteriota | [Methanolacinia petrolearia](https://eric-czech.github.io/marin-glm/#view=annotations&species=54120) | [Methanobrevibacter ruminantium](https://eric-czech.github.io/marin-glm/#view=annotations&species=83816) | 0/10 | 0/1 | 0/1 | 0/1 | Similar | 11 |
| Other archaea | [Saccharolobus solfataricus](https://eric-czech.github.io/marin-glm/#view=annotations&species=2287) | [Nitrosopumilus maritimus](https://eric-czech.github.io/marin-glm/#view=annotations&species=338192) * | 0/10 | 0/0 | 0/1 | 0/1 | Similar | 11 |

## Useful species without a verified date

Two of the original 54 undated cellular species were recovered through infraspecific names. Celery adds T1 CDS and introns. *Mycobacterium tuberculosis* adds T2 coverage. Both remain training candidates. The recheck withdrew 43 old placements, including 36 with explicit substitutions and seven without a verified tip. All previous focal species still have dates.

The unplaced filter now contains **95 cellular species and 11 viral references**. Of the 95, 26 have counted T1 labels and 88 have counted T1 or T2. The lost T1 opportunities are CDS and introns, especially in insects, sea anemones, echinoderms and quinoa. The two *Rattus rattus* complex lineages are ambiguous. *Haloferax volcanii* and *Rhodotorula toruloides* have T1 transcription-start evidence without counted regulatory windows. Their evidence remains visible. No rare T1 regulatory or RNA windows would be gained by guessing these placements.
