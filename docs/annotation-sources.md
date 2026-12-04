# Annotation evidence · 4 December 2026

The [provider index](https://eric-czech.github.io/marin-glm/#view=sources&sourceView=providers) lists 56 providers, 3,575 releases and 122 applied decisions. It links the actual data, originating projects, methods, example records and reasons. [Annotations](https://eric-czech.github.io/marin-glm/#view=annotations) counts distinct species. Its coverage includes documented studies. [Planning](https://eric-czech.github.io/marin-glm/#view=plan) distinguishes reports from counted windows.

## What the tiers mean

Assess the individual feature using the originating provider’s results, methods and adopted evidence. A distributor can incorporate several projects. T1 requires strong feature-specific support or a rigorously assessed reference set. T2 has meaningful partial support. T3 has a traceable but uncorroborated method. T4 has a reason for exclusion. An unresolved claim is left without a tier. Tier definitions and examples live in the snapshot. These are editorial evidence judgments, not measured probabilities of correctness.

Of 1,616 species, **528** have a counted T1 window, **1,470** a T1 or T2 window and **1,483** a T1–3 window. A species can have both good and withheld records. The 3,440 placement ledgers retain identifiers or source rows and native fields. Another 17 files retain selected or derived intervals without original multiplicity. The remaining 118 releases are documentary. Counts from reports keep their original units.

## Why the counts changed

The prior categories cannot be translated one-to-one. Across the inventory, 250 species had counted Curated CDS and 481 now have counted T1 CDS. Newly qualifying species include 78 arthropods, 47 mammals, 31 rosids and 27 fish. Other species lost eligibility for the strongest tier. Counted 5′ UTR coverage fell from 244 to 8 at the strongest tier. This includes losses in 64 mammals, 46 arthropods and 33 fish. Most transcript placements lack evidence for a complete 5′ end. Strong intron coverage changed less, from 520 to 514 species.

| Provider | Decision that matters |
|---|---|
| [RefSeq](https://www.ncbi.nlm.nih.gov/refseq/annotation_euk/process/) | Separate REVIEWED and VALIDATED accessions. Assess Gnomon RNA coverage, protein similarity and all-junction support together for CDS. End completeness, cap analysis and splice evidence apply to their own features. Reference-set selection for some submitted eukaryotes is T2 and marked as inferred when propagation is not stated. |
| [GenBank](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/reference-docs/file-formats/annotation-files/about-ncbi-gff3/) and [Ensembl](https://www.ensembl.org/info/genome/genebuild/index.html) | Read original submission notes, versioned products, project references and species-specific genebuilds. A named algorithm alone often supports only T3. A source tag without an identifiable method stays unresolved. |
| [Phytozome](https://phytozome-next.jgi.doe.gov/pz/portal.html) | All 92 species now have counted CDS through T2. Seven have T1. Match transcript and PAC IDs for family annotations or a named non-self protein hit. A match supports coding potential. Stronger classifications use the originating project’s own structure, filtering and evidence. |
| [Carbon-A](https://www.biorxiv.org/content/10.64898/2026.10.20.760448v1.full) | 870 species have T2 and 875 have T3. The authors’ 0.10 cutoff supports T2 for complete calls in the applicable divisions under the standard code. Their pooled gene-level precision of 0.792 is not a species-specific error rate. No independent agreement was used. |
| [GENCODE](https://www.gencodegenes.org/pages/tags.html) and specialist RNA projects | Transcript tags, coding review, splice evidence, copy ambiguity and transcript ends receive separate decisions. Rfam covariance hits and GtRNAdb high-confidence structures support plausibility. Pol III occupancy on an exact model supports activity at the locus. |
| [TOGA](https://genome.senckenberg.de/download/TOGA/README.txt) | 270 releases for 175 species. Pair intact status and orthology in the same export. Record donor species and retain loss, ambiguity and paralogy separately. No additional species exclusions follow from transfer. |
| Regulatory projects | Measured initiation often locates an anchor or cluster. Chromatin states and bidirectional CAGE infer candidate function. Reporter tests assess activity of the tested region under a specific assay. They do not establish every base as functional. |

## Cases worth checking

- [SpudDB DM v6.1](https://spuddb.uga.edu/dm_v6_1_download.shtml) has 35,923 T1 CDS models, 8,859 T2 and 69 unresolved. Every T1 model here has positive TPM in a project library and an accepted T-flagged Pfam match in the project’s InterProScan output. These are later, version-matched companion results. The original HC filter allowed either kind of support. Among the T1 models, 94 have a best E-value above 0.01, 152 have hits spanning under 5% of the protein and 235 meet either condition. Retain the provider’s accepted signature and preserve these values. This rule does not apply to other plant projects.
- Without the original [diatom](https://doi.org/10.1111/mec.17320), [yew](https://doi.org/10.1038/s41477-021-00963-5) and [spider](https://pmc.ncbi.nlm.nih.gov/articles/PMC8346794/) methods, three OD species appeared to rely exclusively on Carbon-A for CDS. Their GenBank submissions now yield 23,529, 6,910 and 26,673 T2 coding models respectively. Withhold partial yew CDS. In the larger spider export require a named product on the same placement and protein version. This does not establish that the model passed the authors’ expression filter.
- [Human reporter files](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE283488) have 93 malformed or implausibly long silencer rows. Keep them in T4. Eligible calls cover 290,611 complete positive windows in human and 160,671 in [mouse](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE274317).
- Exclude 1–5 bp intron gaps conservatively. [NCBI](https://www.ncbi.nlm.nih.gov/datasets/docs/v2/reference-docs/file-formats/annotation-files/about-ncbi-gff3/) describes artificial gaps in some alignments. Short segments of a longer intact CDS remain eligible.
- We verified reference lengths for seven sparse VISTA tracks using UCSC chromosome sizes or versioned NCBI contigs. Cat, tropical clawed frog and Burmese python have one counted enhancer window each. The lancelet count remains a lower bound.
- The [tomato reporter study](https://www.biorxiv.org/content/10.64898/2026.04.26.720828v1.full) used a preliminary M82 build. These enhancer coordinates require the matching DNA reference before use.

## Boundaries of the review

The survey rechecked the existing references and screened 204 more RefSeq assemblies with versioned RNA review records. It admitted the 160 with qualifying feature evidence, plus the Iberian mole. It does not exhaust every species, alternative strain, release, tissue or composite database. No additional independent count is assigned to an aggregator or specialist portal merely for listing a genome.

In particular, the survey has no independent coordinate tally from ANISEED or MarpolBase. Their portals could not be verified or reached during the review. Family membership without a placed gene, isolated literature entries and unknown locations cannot supply dense labels. The matrix distinguishes reported evidence from recounted windows. Regional or start-site evidence alone cannot establish every nucleotide boundary.

The [snapshot](../data/project.sqlite.gz) retains the adjudication, reference and counts for each source. [Local storage and updates](data.md) describe the supporting intervals.
