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

- **gLM** has 1,123 retained DNA candidates in this inventory. Curated and Predicted annotations can inform sampling. Unlabeled DNA remains eligible.
- **Classifier head** has 410 retained candidates with a counted Curated window for at least one feature. Only the supported features are eligible for supervision. In particular, evidence for an intron does not certify coding boundaries.
- **Derived evaluation** should separate Curated and Predicted results. Performance on predictions measures agreement with the labeling method. Eligibility is provisional. No actual training mixture has been selected.

## What can be measured

All 170 focal species have counted CDS windows. Only 37 ID and 32 OD species have counted Curated windows for any class. Both focal species share at least one such class in 23 of 85 units. Preserve the broad panel for distance analysis and report that smaller overlap explicitly. A Predicted silencer test in pig and a reporter test in mouse have different interpretations.

Each entry is **Curated / either usable type**. A species needs at least one complete positive window on a named reference. The first number is a subset of the second. The matrix also lists documentary evidence when no window count is available.

| Class | ID (85) | OD (85) | Retained (1,123) |
|---|---:|---:|---:|
| CDS | 16 / 85 | 14 / 85 | 212 / 1028 |
| 5′ UTR | 17 / 54 | 14 / 45 | 205 / 581 |
| 3′ UTR | 16 / 53 | 13 / 44 | 205 / 578 |
| Intron | 33 / 60 | 30 / 56 | 403 / 686 |
| Promoter | 8 / 11 | 8 / 8 | 18 / 23 |
| Enhancer | 4 / 7 | 4 / 6 | 7 / 13 |
| Silencer | 0 / 1 | 1 / 1 | 2 / 2 |
| tRNA | 1 / 83 | 2 / 82 | 5 / 877 |
| rRNA | 2 / 82 | 2 / 77 | 6 / 830 |
| lncRNA | 3 / 41 | 4 / 39 | 18 / 504 |
| snRNA | 1 / 52 | 1 / 47 | 3 / 574 |
| snoRNA | 1 / 54 | 1 / 47 | 4 / 583 |

## Reading distances

Take the youngest [TimeTree 5](https://doi.org/10.1093/molbev/msac174) common-ancestor age between the held species and an eligible candidate. Collapse subspecies and synonyms by species ID. Do not substitute a taxonomic rank for a date.

The genome comparison uses the broader screen of 51,545 species with 30,664 dated genome candidates before exclusions. Feature comparisons use the 1,115 retained candidates resolved on the detailed trees. Require the same feature and counted windows. Compute the nearest Curated candidate for the head and the nearest Curated or Predicted candidate for sampling. Ties favor Curated evidence and published references.

The local matrix shows ages and ranges under [TimeTree's reuse terms](https://timetree.org/faqs). It compares ID and OD in the same broad lineage. Similar gaps differ by at most 5 Myr or a factor of 1.5. The coverage screen asks for 100 positive tiles in at least 10 full contexts in one release. These are descriptive thresholds. They establish neither independent sample size nor accuracy. Distances to the eventual training mixture must be recomputed.

## Counts and provenance

A **provider** distributes the annotation. A **source** is the provider plus an evidence type. A release retains its reference, version, producer and shared origin when known. A species counts once per feature across all releases and assemblies. Curated and Predicted can both be present. Other flags excluded records, even alongside usable ones.

Count distinct intervals by sequence, start, end and strand. Count complete nonoverlapping 2,048 bp tiles and 131,072 bp contexts touching any labeled base. Unknown sequence length gives a lower bound. Only verified compatible coordinates on one reference support a cross-provider window union. Two sources covering the same window need not agree at the same nucleotide.

Planning prefers Curated, then a counted release, then direct models over secondary projections, then the largest window count. Details retain alternatives. See the [provider review](annotation-sources.md) and [data dictionary](data.md).

## Useful species without dates

The **No TimeTree placement** filter covers 65 species. Examples include quinoa and Bathycoccus with gene models, Haloferax volcanii with transcript evidence and Rhodotorula toruloides with promoter evidence. The new entries include the diamondback moth, seven-spotted ladybird and sea anemone Exaiptasia diaphana. They remain visible and outside the training pool.
