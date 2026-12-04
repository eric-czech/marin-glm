# Annotation holdouts · 3 December 2026

[Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) compares species for [twelve window labels](../data/support/site/genomic-classes.json). A positive window overlaps at least one annotated base of the requested type. Missing coverage is unknown. The inventory does not certify neutral DNA.

## Decision

| Reservation | Focal species | Additional relatives | Use |
|---|---:|---:|---|
| ID | 85 | 30 | Development and distance monitoring |
| Buffered OD | 78 | 218 | Final model only |
| Distance-only OD | 7 | 0 | Final distance analysis, separate from buffered OD |

The [exclusion list](../data/support/site/species-reservations.tsv) contains 418 distinct species. The [atlas](../data/project.sqlite.gz) records each unit’s choices, each relative’s owner, sources, donor alternatives and ID controls. Of 220 cellular species identified in published evaluations, 201 have a dated genome candidate and 43 are reserved. Human, rat, maize and several scarce regulatory donors remain available. The 11 viral references have a separate display outside the cellular holdout policy.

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

The 1,455 reviewed species include the focal selections, relatives, published references and candidate donors. Label gaps use the 963 retained genome candidates placed in the detailed TimeTree subtree. The broader genome gaps and all 418 exclusions are unchanged. Eight previously placed, non-focal species lacked an exact match in this subtree. Their IDs are in `labelUnplaced`. Their evidence stays visible. No ages are published.

**Two units.** A region is a distinct sequence, start, end and strand where supplied. Repeated isoforms and identical intervals count once. Different boundaries can overlap. A positive window is a complete 2,048 bp tile touched by at least one base, on either strand. Start at zero on each sequence and omit partial tails. Count 131,072 bp contexts the same way. A later coordinate certifies a full tile when the reference length is unavailable. Such counts carry ≥. Short sequences can have regions and zero complete windows. Positive windows can overlap across classes. Neither count measures independent examples.

**One source per cell.** Annotations counts species. Planning displays a primary source with alternatives in the cell details. Prefer native coordinates and measured counts. Use the selected NCBI model first for transcript features, EPD or plant reporter maps where available, then SCREEN and the liver study for regulatory candidates. Keep releases separate, including earlier assemblies. Use the source assembly for sequence extraction. Native means the DNA belongs to the species. It says nothing about how well a particular biological function was established.

**Transcript models.** [NCBI GFF3](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/reference-docs/file-formats/annotation-files/about-ncbi-gff3/), [Ensembl](https://www.ensembl.org/info/data/ftp/index.html), [Phytozome](https://phytozome-next.jgi.doe.gov/) and [GENCODE](https://www.gencodegenes.org/) contribute separate gene-set counts. Use CDS pieces, introns between exons of a single transcript, and strand-aware exonic portions before and after the coding region for 5′ and 3′ UTR. Phytozome may describe exons as adjacent CDS and UTR pieces. Typed RNA labels use exons or explicitly annotated RNA segments. Skip pseudogenes, patches, alternative scaffolds and organelles when identifiable. Specialist [yeast transcript boundaries](https://zenodo.org/records/20828039) and bacterial start maps supplement these gene models. Aggregate UTR, unspecified RNA and microRNA counts cannot supply the new classes. [Carbon-A](https://huggingface.co/spaces/HuggingFaceBio/carbon-a-database-explorer/blob/main/data/coverage.json) remains an assembly-specific prediction cross-check.

**Regulatory sources.** The inspector links each release.

- [Liver peaks](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-2633) use 17 native references. Count H3K4me3 peaks overlapping H3K27ac for promoters and H3K27ac peaks without H3K4me3 overlap for enhancers. The paper's original counts are separate. [SCREEN](https://screen.encodeproject.org/downloads) uses promoter-like and enhancer-like signatures.
- [Plant reporter data](https://github.com/tobjores/plantGREP/tree/main/data/supplementary_data) use native numbered inserts with ≥2× activity in both orientations in maize protoplasts. [Rice](https://pmc.ncbi.nlm.nih.gov/articles/PMC6624190/) has a separate replicate-supported map. [Smar2C2](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE197144) uses exact stranded starts passing the authors’ isreal flag in both shoot or both root replicates. Rice and sorghum require ≥10 tags per replicate within 100 bp of a same-strand, non-partial RefSeq mRNA start. Maize and wheat have a broader ≥5-tag proxy. Soybean has no processed starts in the series archive.
- [Human](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE283488) and [mouse](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE274317) use reporter repression across the released cell lines. [Pig](https://pmc.ncbi.nlm.nih.gov/articles/PMC11668954/) uses Table S8 chromatin/expression candidates. Only 20 were directly tested. Mouse and pig support separate silencer readouts with different evidence. [Fly silencers](https://doi.org/10.1016/j.molcel.2024.10.041) form another assay family.

### How many focal species have positive windows?

The first three columns require a native source with at least one counted full 2-kb window. The last counts buffered OD cases with similar genome and same-family donor gaps to an ID control and ≥100 windows across ≥10 full contexts on each side. It describes potential distance comparisons in Annotations. It does not filter Planning or predict accuracy.

| Class | ID / 85 | Buffered OD / 78 | Distance only / 7 | Both gaps similar with coverage |
|---|---:|---:|---:|---:|
| CDS | 85 | 78 | 7 | 69 |
| 5′ UTR | 53 | 42 | 4 | 37 |
| 3′ UTR | 53 | 41 | 4 | 37 |
| Intron | 60 | 53 | 7 | 45 |
| Promoter | 10 | 7 | 1 | 3 |
| Enhancer | 7 | 6 | 0 | 3 |
| Silencer | 1 | 1 | 0 | 0 |
| tRNA | 79 | 75 | 6 | 35 |
| rRNA | 72 | 68 | 5 | 14 |
| lncRNA | 41 | 35 | 4 | 33 |
| snRNA | 42 | 36 | 3 | 17 |
| snoRNA | 42 | 36 | 3 | 22 |

### Reproducing the inventory

The site builds offline from the checked-in atlas. For a new count pass, `scripts/annotation_counts.py` streams the native NCBI references. `scripts/regulatory_counts.py` and `scripts/transcript_ends.py` summarize specialist releases. These collectors retain only counts. The [class atlas builder](../scripts/class_atlas.py) joins the count caches to the original selection inventory at commit `bf2e6db` and a local TimeTree subtree of the placed names. It reads the prior private genome ages, writes new label ages only under ignored `data/support/local/archives/`, and keeps the public matrix at species and source resolution.

## Useful species without dates

The page’s **Unplaced species** filter retains evidence even without a reliable placement. Among 14 unplaced cellular evaluation references, quinoa and Bathycoccus have gene models, Haloferax volcanii has mapped transcript ends and Rhodotorula toruloides has promoter evidence. Chondria armata has published evaluations but limited coding evidence. These remain outside the distance comparison and require clearance before any training use.
