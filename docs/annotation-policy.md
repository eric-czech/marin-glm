# Species selection and annotation coverage

[Derived Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&evalView=derived) shows species selected for development (ID) and final evaluation (OD) across **143 of 144 cellular taxa**. The ten viral taxa have no verified TimeTree distances. These are proposals for what to evaluate. No model performance has been measured. The original hoofed-mammal pair sits in Ungulates. Its former group also included Cetaceans, which now has its own taxon without a designated evaluation pair.

## One species population

[Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) and [Taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy) use the same **60,401 species**. Of these, 59,974 have usable T1–3 genomic intervals and 1,660 belong to a published evaluation. **427 have only the latter**. A species counts once across references and providers. Of the 427 with no usable intervals, 425 participate in [DGEB panels](evaluation-policy.md#species-attribution). A pooled benchmark can identify a species without reporting its score.

| Division | Taxa | Species | With T1 | T1–2 | T1–3 | TimeTree match | Selected | Other reserved relatives |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Animals | 47 | 10,553 | 1,047 | 9,723 | 10,369 | 6,720 | 93 | 95 |
| Plants | 26 | 3,182 | 165 | 2,653 | 3,147 | 2,554 | 52 | 92 |
| Fungi | 13 | 4,021 | 15 | 3,780 | 3,979 | 1,600 | 26 | 28 |
| Protists | 7 | 961 | 2 | 764 | 816 | 275 | 14 | 4 |
| Bacteria | 46 | 24,461 | 1,847 | 24,446 | 24,446 | 9,727 | 92 | 106 |
| Archaea | 5 | 998 | 135 | 993 | 993 | 412 | 10 | 5 |
| Viruses | 10 | 16,225 | 32 | 3,918 | 16,224 | 0 | 0 | 0 |
| Total | 154 | 60,401 | 3,243 | 46,277 | 59,974 | 21,288 | 287 | 330 |

The tier columns are cumulative and count any positive interval. T4 alone cannot qualify. The [provider rules](https://eric-czech.github.io/marin-glm/#view=sources&sourceView=providers) and [examples](annotation-sources.md) explain the decisions.

## How ID and OD were chosen

Rebuild the [taxa](project-taxonomy.md) first. Within each taxon, compare species with a verified date and positive T1 or T2 windows. Choose an ID and OD pair with at least one class in common. Prefer stronger evidence on **both** sides, examples spread across each genome, similar distances, and useful published evaluations. The preference for rare classes is capped at 25%. Silencers get no rarity bonus.

The [search](../scripts/annotations/selection.py) also weighs the cost of reserving annotated relatives. It revisits each taxon in light of species reserved in other taxa until the choices stabilize. This is a tradeoff, with no guarantee of a global optimum. The [planned published evaluations](evaluation-policy.md) follow the species choices.

- **143 ID and 144 OD species** are selected. Each has one role across all classes. An already reserved relative can join the same side only if it adds a well-represented class or tier shared with the opposite side, has a similar distance and requires no further reservations.
- **617 species** are reserved in total, including 330 relatives that were not selected. Of the 143 OD radii, 137 use 10 million years and 6 use 5. ID reserves the species alone in 135 taxa, uses 5 million years in 6 and 10 in 2.
- **135 of 143 primary pairs** have similar nearest distances. The difference is at most 5 million years or the larger distance is at most 1.5 times the smaller. In 115 taxa the OD radius increases this distance. In the remainder the separation already exists.

The one additional selection from among reserved relatives is [Helicoverpa armigera](https://eric-czech.github.io/marin-glm/#view=annotations&species=29058) (OD).

## What it means to reserve a species

**Reserved** means held out of gLM pretraining and supervised head training to protect evaluation. This applies to every assembly of the species. The policy reserves both the selected species and nearby relatives. It leaves annotation tiers unchanged. **T4 · Excluded** applies only to annotation evidence that cannot serve as a positive label.

A radius includes the focal species and all primary species with a verified split **strictly younger** than that radius, even across taxon boundaries. The [reserved species table](../data/support/site/species-reservations.tsv) names the species setting each radius. Check any newly added species against the same radii. Conserved sequence or an annotation donor relationship alone does not reserve a species.

Distance is the age of the most recent common ancestor from [TimeTree](https://timetree.org/). Resolve names and unambiguous synonyms through NCBI, reject substitute species and use the youngest split if a species has multiple verified tips. For each selected species find the closest dated species with T1–3 intervals that is **not reserved**. This approximates distance to possible training data. Training membership is undefined.

**39,113 species lack a verified distance**, including 814 with T1 evidence. They keep their annotation and evaluation coverage. We cannot check the reservation radii for these species, and their presence could shorten the actual distance to training. See [No TimeTree match](https://eric-czech.github.io/marin-glm/#view=annotations&subset=unplaced).

## What the panel can measure

143 primary pairs share a class with counted T1 or T2 windows. **85 share a T1 class**. Require at least 100 positive 2,048 bp windows and 10 positive 131,072 bp contexts in one release per species, and those counts fall to **142** and **75** respectively.

Each entry below counts **ID / OD species** with positive windows, including additional selections. All counts use the complete window and a single reference per threshold. The final column screens for volume. Overlapping elements, shared ancestry and repeated loci can still reduce the number of independent examples.

| Class | T1 | T1–2 | T1–2 with ≥100 windows |
|---|---:|---:|---:|
| CDS | 69 / 68 | 143 / 143 | 143 / 143 |
| 5′ UTR | 5 / 1 | 91 / 93 | 91 / 93 |
| 3′ UTR | 8 / 5 | 90 / 92 | 90 / 92 |
| Intron | 68 / 68 | 96 / 97 | 90 / 91 |
| Promoter | 23 / 16 | 27 / 19 | 27 / 19 |
| Enhancer | 6 / 5 | 12 / 9 | 12 / 9 |
| Silencer | 3 / 1 | 3 / 1 | 2 / 1 |
| tRNA | 19 / 26 | 139 / 138 | 82 / 80 |
| rRNA | 3 / 0 | 142 / 142 | 63 / 60 |
| lncRNA | 3 / 1 | 83 / 84 | 71 / 75 |
| snRNA | 2 / 0 | 85 / 83 | 45 / 48 |
| snoRNA | 2 / 0 | 95 / 93 | 47 / 50 |

CDS offers the widest scope for studying how performance varies with divergence. Regulatory classes cover fewer species. Silencers have too few for a meaningful distance curve. A positive label inventory cannot establish a false-positive rate or identify neutral windows.

The local report at `data/support/local/timetree/annotation-holdouts.html` gives the species by distance range and the maximum per class, strength and role. Individual ages and source trees stay local under [TimeTree’s terms](https://timetree.org/faqs).

## Rechecking the original omissions

The previous species list was assembled before the large provider inventories were searched. It missed valid references. Rechecking the three affected subsets gives the following outcomes. These historical groups have no role in site membership.

| Former status | Species | T1–3 coordinates | Published only | Neither |
|---|---:|---:|---:|---:|
| Appeared only through the old reservation radius | 95 | 85 | 0 | 10 |
| Had evidence but no T1–3 label | 43 | 38 | 1 | 4 |
| Had no evidence entry | 87 | 48 | 0 | 39 |

Species with neither remain outside the site. [Black pepper and wild rice](annotation-sources.md#examples-of-decisions) illustrate why searching specialist releases as well as general archives mattered.

## Useful species without dates

- [Haloferax volcanii](https://eric-czech.github.io/marin-glm/#view=annotations&species=2246) has T1–2 intervals for 7 classes, including 2 with T1.
- [Strongylocentrotus purpuratus](https://eric-czech.github.io/marin-glm/#view=annotations&species=7668) has T1–2 intervals for 10 classes, including 2 with T1.
- [Chenopodium quinoa](https://eric-czech.github.io/marin-glm/#view=annotations&species=63459) has T1–2 intervals for 8 classes, including 2 with T1.

These are candidates for studying feature recognition. None can support an evolutionary distance comparison with the current TimeTree reference.
