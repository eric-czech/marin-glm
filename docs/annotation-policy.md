# Annotation and holdout policy · 4 December 2026

[Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) inventories twelve features. [Planning](https://eric-czech.github.io/marin-glm/#view=plan) shows the focal species and six [published test selections](evaluation-policy.md). An unannotated window has unknown status. The inventory supplies no verified neutral negatives.

## Holdouts and training

| Group | Focal | Additional relatives | Use |
|---|---:|---:|---|
| ID | 85 | 30 | Development |
| Buffered OD | 78 | 218 | Final evaluation |
| Distance-only OD | 7 | 0 | Final evaluation at a natural gap |

Keep all [418 reserved species](../data/support/site/species-reservations.tsv) out of both training stages, including their strains and alternate assemblies. A separate readout for a published benchmark may use its designated within-species training split. OD stays sealed during development.

Each exclusive taxonomy unit keeps its original ID and OD choice. The selection balanced label quality and breadth, similarity of evolutionary gaps, and loss of scarce training references. OD excludes splits strictly younger than 10 Myr, or 5 Myr in nightshades, roses and flatworms. Fifteen units also have an ID buffer. In seven units the OD radius removes no closer genome.

Screen additions against **every** focal radius. The expanded review adds 160 species with RefSeq evidence and the Iberian mole from VISTA. Of these, 152 have usable placements. None changes an exclusion or nearest genome. A missing placement requires separate clearance. Keep the origin of DNA distinct from the origin of an annotation. Documented transfers and conserved sequence cause no additional exclusions.

- **gLM** has 1,123 retained DNA candidates. Sample by provider and T1–3, keeping unlabeled DNA eligible. Labels are optional for this stage.
- **Head training** has 405 retained species with counted T1 windows for some feature. T1 + T2 reaches 1,043. Use T1 as a baseline and compare adding T2, especially for RNA classes and UTRs. Supervise only the features and positions the evidence supports.
- **Derived evaluation** should prioritize T1. Include a distinct T2 supplement when the primary panel is sparse. Restrict comparisons to like evidence and coordinate targets where possible. No training mixture or actual test examples have been selected.

## What can be measured

With T1, 37 ID and 32 OD species have counted windows for any feature. **24 of 85 units** share at least one counted feature across ID and OD, including 21 for CDS and 23 for introns. With T1 + T2 all 85 share CDS. This extends the panel from **169 to 1,106** species–feature cells. Every one of these cells has an option outside Carbon-A and TOGA. This diversity of sources does not guarantee independence.

Only five groups share promoter evidence and five share enhancer evidence at T1 + T2. None shares silencer evidence. Pig has inferred candidates and mouse has direct reporter evidence. These enable distinct tests but provide no controlled silencer distance curve. T3 adds only one newly covered focal cell. Keep it outside the baseline tests.

Each pair is **T1 / T1 + T2**. Count each species once per feature with at least one complete positive window on a named reference. The last column counts focal species with a strictly closer same-feature training candidate when T2 is admitted to training, at the two evaluation thresholds.

| Class | ID (85) | OD (85) | Retained (1,123) | Closer with T2 training |
|---|---:|---:|---:|---:|
| CDS | 33 / 85 | 29 / 85 | 367 / 1023 | 36 / 136 |
| 5′ UTR | 1 / 54 | 1 / 45 | 6 / 596 | 2 / 96 |
| 3′ UTR | 7 / 53 | 5 / 44 | 29 / 591 | 11 / 93 |
| Intron | 33 / 60 | 30 / 59 | 397 / 695 | 25 / 67 |
| Promoter | 7 / 11 | 8 / 8 | 18 / 23 | 1 / 3 |
| Enhancer | 5 / 7 | 4 / 6 | 9 / 15 | 4 / 6 |
| Silencer | 0 / 1 | 1 / 1 | 2 / 2 | 0 / 0 |
| tRNA | 1 / 82 | 2 / 80 | 5 / 859 | 3 / 161 |
| rRNA | 0 / 79 | 0 / 77 | 3 / 823 | 0 / 155 |
| lncRNA | 1 / 36 | 1 / 35 | 3 / 463 | 2 / 70 |
| snRNA | 0 / 51 | 0 / 47 | 2 / 570 | 0 / 97 |
| snoRNA | 0 / 53 | 0 / 47 | 2 / 579 | 0 / 99 |

At fixed T1 evaluation coverage, adding T2 to training shortens the nearest-label gap in **84 of 169** cells. At fixed T1 + T2 evaluation coverage it shortens the gap in **983 of 1,106**. All already have some T1 donor, sometimes in a distant lineage. Compare training policies on the same evaluation labels so changes in label quality and distance can be distinguished.

## Reading distances

Take the youngest [TimeTree 5](https://doi.org/10.1093/molbev/msac174) common-ancestor age between the held species and an eligible candidate. Collapse subspecies and synonyms by species ID. Do not substitute a taxonomic rank for a date.

The genome comparison uses the broader screen of 51,545 species with 30,664 dated genome candidates before exclusions. Feature comparisons use the 1,115 retained candidates resolved on the detailed trees. Require the same feature and counted windows. Compute nearest candidates independently for T1 and T1 + T2 training. Ties favor species with T1 evidence and published references.

The local matrix shows ages and ranges under [TimeTree's reuse terms](https://timetree.org/faqs). It compares ID and OD in the same broad lineage. Similar gaps differ by at most 5 Myr or a factor of 1.5. The coverage screen asks for at least 100 positive tiles and 10 positive full contexts in one release. These are descriptive thresholds. They establish neither independent sample size nor accuracy. Distances to the eventual training mixture must be recomputed.

## Counts and provenance

A **provider** distributes the annotation. A **source** is the provider plus the evidence tier. A release retains its reference, version, producer and shared origin when known. A species counts once per feature across all releases and assemblies. The strip shows the strongest matching tier. Exact-tier counts overlap. T4 and unresolved records remain visible alongside usable ones.

Count distinct intervals by sequence, start, end and strand. Count complete nonoverlapping 2,048 bp tiles and 131,072 bp contexts touching any labeled base. Unknown sequence length gives a lower bound. Only verified compatible coordinates on one reference support a cross-provider window union. Two sources covering the same window need not agree at the same nucleotide.

Planning prefers a release with counted T1 windows, then other counted references, then Carbon-A or TOGA, then documentary evidence. Within each preference group it shows the largest window count at the selected threshold. Details retain alternatives. See the [provider review](annotation-sources.md) and [data dictionary](data.md).

## Useful species without dates

The **No TimeTree placement** filter covers 65 species. Examples include quinoa and Bathycoccus with gene models, Haloferax volcanii with transcript evidence and Rhodotorula toruloides with promoter evidence. The new entries include the diamondback moth, seven-spotted ladybird and sea anemone Exaiptasia diaphana. They remain visible and outside the training pool.
