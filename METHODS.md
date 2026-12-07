# Project methods

The project measures which species have evidence for functional DNA and how that evidence can support evaluations across evolutionary distances. A provider annotation reports a feature at an interval on a particular genome assembly. A species can have several assemblies, and different providers can annotate the same interval.

## Species and evolutionary distance

The project taxonomy groups species into exclusive clades. Each species has an NCBI TaxID and one project clade. Branches can be followed through their parent IDs. The site population includes every species with a positive T1–T3 annotation on an identified source assembly or an identified role in a published evaluation. It includes species for which the project has no TimeTree distance. A clade's species count counts each species once. [Taxonomy definitions](docs/project-taxonomy.md)

TimeTree supplies divergence estimates. A reserved species is held out of model training for evaluation. ID species guide development, and OD species are reserved for final evaluation. Each focal species reserves nearby relatives inside its selected radius. An already reserved relative can also supply evaluation labels. The species' reservation and TimeTree status are joined to reference results only when summarizing the evaluation plan. [Selection and distance methods](docs/annotation-policy.md)

## Evidence for a feature

The twelve classes describe coding sequence, untranslated regions, introns, regulatory elements and specific noncoding RNAs. Each provider release is evaluated independently for each feature using the evidence the provider supplies or explicitly adopts. The rule and source record stay associated with the interval. Overlapping predictions from other providers do not change a record’s tier. [Class definitions](data/support/site/genomic-classes.json) · [Provider methods](docs/annotation-sources.md)

| Tier | Interpretation |
|---|---|
| T1 | Strong feature-specific evidence from an experiment, expert assessment or rigorously selected reference set. Support for the feature can be stronger than support for its precise boundaries. |
| T2 | Partial support, such as an evidence-guided gene build, a matched family profile, or a documented prediction criterion validated by the provider under applicable conditions. |
| T3 | A traceable prediction on an identified sequence, with interpretable coordinates. |
| T4 | The source assertion is excluded as a positive label. Its reason is retained. |

## One reference per species

The goal is to keep as many distinct eligible intervals as possible on their native coordinates. We compare candidate assemblies for the species across providers and all three eligible tiers. Where releases may overlap, the largest release count per feature is a lower bound on the distinct interval count. Adding all releases gives an upper bound. Counts in this comparison are estimates until coordinate identity and overlap can be checked directly. When candidates preserve similar volumes, retention of otherwise missing strongly supported feature types matters. Current reference builds and consistent releases within related species help resolve close choices. A documented provider genome can be the primary assembly.

One exception protects high-confidence annotations. Suppose either choice requires comparing the same two genomes. If choosing the build with more annotations would make every substantial T1/T2 set depend on liftover, we choose the build on which the stronger annotations already have coordinates. We first count annotations on verified identical sequences as already placed. We define substantial coverage within one provider release, feature and tier as at least 100 distinct intervals or 100 occupied 2,048 bp windows. Counting intervals also protects densely packed short RNAs. For West African lungfish this rule selects the older RefSeq build, where the T1 coding and intron annotations retain their original coordinates. Species reservation plays no part in the decision.

A primary reference identifies the exact upstream file, its assembly version, the file checksum and the versioned sequence inventory with lengths. A release directory, species name or matching contig length alone does not establish identity. Taxonomy and evidence availability remain visible for species without a pinned reference.

The assembly accession alone can conceal differences between providers’ sequence files. For durum wheat Svevo 1.0, the lengths and sequence checksums of all 14 named chromosomes match between NCBI and Ensembl. Ensembl also supplies a 499 Mb sequence called `Un` under the same accession. The authors constructed it by joining 126,526 unassigned scaffolds. Matching a provider’s coordinate on that sequence does not establish that a genomic window crossing a scaffold junction is contiguous DNA. [Durum wheat assembly methods](https://doi.org/10.1038/s41588-019-0381-3)

The genome checksum covers the complete provider FASTA. For feature counts we use primary genomic coordinates, including unlocalized and unplaced primary scaffolds. A provider can also include alternate representations of a locus, patches or non-nuclear sequences in the same FASTA. The project excludes labels on those explicitly identified sequences. After a lift, check the destination as well as the source. A unique reciprocal placement can still land on an alternate haplotype.

## Placement and record provenance

Coordinates in accepted files are zero-based and half-open. A one-base feature at position 1 in GFF occupies the interval [0, 1). Verified identical molecules permit direct placement. Otherwise an assembly alignment must support an unambiguous placement on the target. Known feature strand reverses when the alignment reverses. Unknown strand stays unknown.

Multipart features retain their source transcript or model identifier. A surviving part is credited only for the feature and boundaries the mapping supports. A partial transcript cannot supply an intact coding model merely because some exons map. Coding annotations require checks on strand, segment order and reading frame. Missing parts, ambiguous placements and target discrepancies are recorded separately from the accepted assertions. Source evidence tiers remain attached throughout.

The internal reference files contain accepted assertions from all qualifying providers. More than one record may support the same locus. The catalog links the files to the assembly and associates each provider's evidence with its accepted count. Counts are reconciled to the actual files. Notes about unusually restrictive terms are attached to exact resources in `detail_data_licenses` and do not participate in reference selection, evidence assignment or interval counting.

## Evaluation and window counts

A derived evaluation uses accepted intervals for a specific feature. A published evaluation is linked through its documented species and task. Both can cover one Planning cell. Published tasks contribute no intervals to the derived counts. An unannotated window supplies no positive evidence for the selected features and by itself cannot establish biological neutrality. [Published evaluation mapping](docs/evaluation-policy.md)

For each window size, the grid begins at the first base of each chromosome or contig. A window counts once when it intersects at least one qualifying interval. Multiple records, providers, strands and feature classes cannot multiply the overall example count. Counts for one feature take the union just within that feature. A final short window contributes its actual bases, including flanking DNA, with one token per nucleotide. The Planning matrix also gives a per-feature count of complete 2,048 bp windows and distinct intervals on the primary assembly. Interval identity includes strand. The three Data grid widths are 8,192, 131,072 and 1,048,576 bp. Tiers are accumulated before taking the union. ID, OD and potential training totals then sum the relevant species at the requested cutoff.
