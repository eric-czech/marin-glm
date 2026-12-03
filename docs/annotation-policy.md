# Annotation holdouts · 3 December 2026

[Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) compares species for five independent window labels. A positive window overlaps at least one annotated base of the requested type. Missing coverage is unknown. The inventory does not certify neutral DNA.

## Decision

| Reservation | Focal species | Additional relatives | Use |
|---|---:|---:|---|
| ID | 85 | 30 | Development and distance monitoring |
| Buffered OD | 78 | 218 | Final model only |
| Distance-only OD | 7 | 0 | Final distance analysis, separate from buffered OD |

The [exclusion list](../data/species-reservations.tsv) contains 418 distinct species. The [atlas](../data/annotation-atlas.json) records each unit’s choices, each relative’s owner, sources, donor alternatives and ID controls. Of 220 cellular species identified in published evaluations, 201 have a dated genome candidate and 43 are reserved. Human, rat, maize and several scarce regulatory donors remain available. The 11 viral references have a separate display outside the cellular holdout policy.

## Selection and exclusions

- Choose one ID and one OD per **exclusive taxonomy unit**. Pooling cattle with pig for display does not pool their roles. Prefer a versioned, well-assembled genome, substantial native coding evidence, broad feature coverage and comparable assays. RefSeq status, assembly level and another gene catalogue are quality indicators. Published use and familiar examples have smaller weight. Candidate intervals, curated subsets and predicted gene models carry different evidential weight.
- These are curated choices from a heuristic search. Rank pairs using the size and similarity of genome and coding gaps, shared features and exclusion cost. Protect scarce donors, favor effective OD buffers, and recompute gaps after applying **all** exclusions together. ID uses a 5 or 10 Myr buffer in 15 units where the closer match justifies the loss. Elsewhere only the ID species is removed.
- Exclude relatives with split age **strictly below 10 Myr** for OD. The nightshade, rose and flatworm cases use 5 Myr, reducing their extra removals from 13, 20 and 4 genomes to 1, 1 and 3. Only a widening of the genome gap qualifies as buffered OD. The seven exceptions are tree shrews and colugos, other invertebrates, green algae, bryophytes, other flowering plants, other basidiomycetes and other eukaryotes. No defensible additional exclusion was available for those selections. In other invertebrates the two Ciona species share a donor. A sea urchin alternative had an unresolved close-relative placement.
- Enforce the union by species ID across pretraining, mixture construction and annotation-head training. Include strains, cultivars, alternate assemblies, derived sequences and foreign-reference material. Check origin and sequence duplication even when filenames or taxon labels differ. A new genome requires a fresh comparison to **every** reserved radius. Quarantine ambiguous provenance or missing distances. Keep OD relatives out of development. The only same-species training exception is a separate [published readout](evaluation-policy.md).

## What distance measures

Distance is the age of the most recent common ancestor on the [TimeTree 5 synthesis](https://doi.org/10.1093/molbev/msac174). Take the smallest such age among retained species. It measures divergence time, not sequence similarity. [NCBI Taxonomy](project-taxonomy.md) supplies identifiers and synonyms only. No taxonomic rank substitutes for a missing age.

The named genome screen has 51,545 species. The combined dated candidate pool has 30,664 genomes, including accession-backed atlas records outside the name screen. Pruned TimeTree trees cover each reserved species against the entire placed pool. Collapse varieties and subspecies to their species and use the closest resolved tip. Break equal-age donor ties by published reference status, assembly indicators and taxon ID. Candidate membership is provisional until a training mixture is fixed.

The inspector distinguishes the nearest **genome** from the nearest **same-family label donor** after exclusions. It also shows the result with only that buffer restored and with only retained evaluation species as training references. A wider genome gap can leave an assay gap unchanged. Standalone assays without donors still count as label evidence.

For each OD source family, seek an ID focal species in the same broad lineage. Prefer a similar label gap, then a similar genome gap, then the same unit and branch. Similar means within 5 Myr **or** a factor of 1.5. The same control can serve several species. Cross-unit matches are marked. These are descriptive criteria, not guarantees of comparable biology. The local edition shows exact ages and a plot under [TimeTree’s reuse terms](https://timetree.org/faqs).

## Evidence and reach

The detailed inventory targets published species, representative examples, focal species, relatives, candidate donors and specialist releases. It is smaller than the genome screen. A matrix cell counts each species once regardless of the number of sources. Native means the coordinates or tested DNA belong to the species. Limited evidence includes fragments, foreign-reference mappings and prediction-only records without a qualified native gene set.

- [NCBI assemblies](https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/), [Ensembl](https://www.ensembl.org/info/data/ftp/index.html) and [Phytozome](https://phytozome-next.jgi.doe.gov/) inform the gene-set screen. Feature tables and GFF3 distinguish coding models, untranslated ends and noncoding transcripts. UTR evidence can be explicit or inferred from a matched coding transcript extending beyond its CDS. Aggregate gene counts alone do not establish UTRs or spatial spread. [Carbon-A](https://huggingface.co/spaces/HuggingFaceBio/carbon-a-database-explorer/blob/main/data/coverage.json) is an exact assembly-accession cross-check for potentially partial predictions.
- [Mammal liver study](https://doi.org/10.1016/j.cell.2015.01.006) and [replicated peaks](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-2633). Seventeen species used their own reference. Three used another species’ assembly. For spatial estimates, count H3K4me3 peaks overlapping H3K27ac as promoter candidates and H3K27ac peaks without H3K4me3 overlap as enhancer candidates. This project rule gives different counts from the paper. Neither establishes activity in all tissues.
- [Plant reporter data](https://github.com/tobjores/plantGREP/tree/main/data/supplementary_data) identify native intervals active in both orientations in maize protoplasts. Insert species and assay host differ. [EPD](https://epd.expasy.org/epd/), [YeasTSS](https://doi.org/10.1093/database/baz048), [SCREEN](https://screen.encodeproject.org/), [FANTOM](https://fantom.gsc.riken.jp/5/), [Rfam](https://rfam.org/) and [MirGeneDB](https://mirgenedb.org/) supply distinct feature families. Structural RNAs and curated microRNAs are narrower than all ncRNA. Species records link to their actual sources.

Spread is the number of occupied coordinate bins. Feature starts or transcript-end anchors are counted in 2,048 bp tiles and complete 131,072 bp blocks. Where reference lengths are unavailable, a later coordinate on the same sequence certifies a complete block, giving a lower bound. Require at least 100 tiles and 10 full blocks in a single native source plus a compatible donor for the reach summary. Unknown spread stays unknown. These cutoffs screen for plausible coverage. They do not establish independent sample sizes. Estimate degradation within comparable source families and lineages, with separate genome and label distances.

### Which comparisons are strongest?

| Feature | Buffered OD with a donor | Matched ID on both gaps | Matched with spread on both sides |
|---|---:|---:|---:|
| CDS | 78 | 75 | 68 |
| UTR | 40 | 35 | 34 |
| ncRNA | 76 | 71 | 37 |
| Promoter | 7 | 3 | 3 |
| Enhancer | 5 | 3 | 3 |

Cattle–pig and dog–cat match within their units for liver candidates. Marmoset–cat crosses units and reuses the cat control. Arabidopsis and tomato share an enhancer donor and assay, but their genome gaps fall just outside the match rule. The additional relatives support 141 coding, 63 UTR and 74 ncRNA comparisons under the spread rule. None have native promoter or enhancer evidence in this inventory. Regulatory estimates therefore depend on a few focal species.

## Useful species without dates

The page’s **Unplaced species** filter retains evidence even without a reliable placement. Among 14 unplaced cellular evaluation references, quinoa and Bathycoccus have gene models, Haloferax volcanii has mapped transcript ends and Rhodotorula toruloides has promoter evidence. Chondria armata has published evaluations but limited coding evidence. These remain outside the distance comparison and require clearance before any training use.
