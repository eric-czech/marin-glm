# Training-data columns

Coverage and Planning share **training stage → data group → column**. The twenty-two
columns describe candidate training-mixture components. Assignments identify
relevant sequence content, context or additional information; they do not prove
that increasing a component's weight improves performance.

Stages name the curriculum intended for this project, not every source model's
original training history. Earlier-stage evaluations continue to be monitored
later without duplicating their columns. GPN-Star is alignment-native; it is a
reference for our MSA posttraining branch, not a model that acquired MSAs after
single-sequence pretraining.

| Stage | Data group | Columns |
| --- | --- | --- |
| Pretraining | Gene and RNA sequence | Coding sequences (CDS); Gene bodies / splice boundaries; UTR sequences; Mature mRNA; Noncoding RNA |
| Pretraining | Regulatory and chromatin-associated sequence | Promoters / terminators; Enhancers / TF-binding regions; Chromatin-associated DNA |
| Pretraining | Genomic loci and background | Operons / gene clusters / CRISPR loci; Repeats / mobile elements; Genome-wide sequence |
| Midtraining | Natural sequence context | Long genes / transcripts; Long contiguous genomic sequence |
| Midtraining | Synthetic sequence context | Synthetic long-range dependencies |
| Posttraining | Evolutionary context | Sequence + homologous alignments (MSAs) |
| Posttraining | Structural information | RNA sequence + structural data |
| Posttraining | Functional measurements | DNA + expression profiles; DNA + chromatin / binding measurements; DNA + splice / transcript usage |
| Posttraining | Conditions and instructions | Sequence + cell-state information; Sequence + design conditions; Sequence + text instructions |

The genomic-feature filter and optional **Columns: Genomic features** view remain
independent. CDS-only, dense versus isolated labeling, connected structures,
prediction versus generation, and source availability remain explicit attributes.
Source-limited claims retain their precise missing-field notes.

## Assignment rules

Each `protocol_training_components` record has a protocol, column, optional
population restriction, curatorial rationale and primary-source evidence. Every
protocol is assigned. The renderer uses these materialized records; it does not
classify task names at runtime. Species-specific restrictions are preserved in
the compiled mapping. Ordinary probes and downstream fine-tunes do not
automatically become posttraining, including dense gene annotation, quantitative
reporter prediction and the standardized NTv3 backbone benchmark.

- CDS-only sequence remains separate from mixed gene-body/annotation tasks.
  GeneCAD complete structures and NTv3 annotation remain pretraining evaluations.
- mRNABench uses mature transcript representations and ordinary probes; its
  labels do not imply native functional-track training.
- UTR sequence is separate from mature-transcript context. Sample reporter
  libraries vary the UTR with a fixed primer/reporter backbone, so their supplied
  full reporter strings do not imply coverage across complete transcripts.
  Bohn and mRNABench TraitGym targets are UTR variants with supplied transcript
  context: both columns apply. All 4,558 rows in those four pinned files have
  transcript IDs and nonzero CDS/splice input annotations whose lengths match
  the sequence. These are inputs, not reconstruction targets. The ordinary
  genomic-window TraitGym protocols do not inherit mature-transcript coverage.
- Julien/Ke RNAGym assays score supplied short exon fragments. They remain
  gene/splice-sequence evaluations rather than mature-transcript evaluations.
- Explicit context comparisons qualify for midtraining. Long input alone does
  not. Architecture/checkpoint changes, synthetic backgrounds, matched scored
  positions and population restrictions remain attached to the protocol.
- Native functional-track context sweeps stay with their measurement target.
  They do not create another posttraining retrieval column.
- SpliceAI2 joint transcript/usage protocols differ from ordinary splice-site
  benchmarks. Tissue-signature variants also have cell-state assignments.
- Learned activity-conditioned generation differs from inference-only ranking
  or optimization with an external oracle. Generating DNA does not by itself
  establish functional conditioning.
- Design conditions also include learned RNA-class and taxonomic controls.
  Record the actual condition type; identity labels are not activity measurements.
  Stages describe this project's curriculum rather than the original source's
  training chronology.
- RNA structural data means an explicit structural adaptation or conditioning
  interface, including observed structural inputs. Sequence-only structure probes
  and benchmark fine-tunes remain with their sequence component. Measured versus
  predicted structures, secondary versus tertiary structure, and external folding
  scores remain distinct protocol attributes.
- Carbon-X's DNA/text interface has its own posttraining column; the underlying
  phenotype can also have a separate sequence-only evaluation.

Primary definitions: [mRNABench methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC12265608/),
[NTv3 methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC13733737/),
[SpliceAI2 methods](https://assets.illumina.com/content/dam/illumina-marketing/images/genomics-research/articles/spliceai2/SpliceAI2.pdf#page=28),
[Carbon-X model card](https://huggingface.co/HuggingFaceBio/Carbon-X/blob/17de89165e25c49e7de4f845d0e5d464469de359/README.md).
Individual assignment records retain task/protocol-specific evidence.

The structural-information column includes AIDO.RNA's 3D-conditioned inverse
folding and BEACON's experimental structural-score imputation. Their public
resources, scored outputs, partition checks and source limitations are documented
in [RNA structural evaluations](rna-structural-evaluations.md). These catalogue
additions do not change the selected evaluation policy.

The UTR/mature-transcript review reuses the pinned
[Sample construction code](https://github.com/morrislab/mRNABench/blob/778d691ab91c51c03addeb9219229f2ec81d195c/mrna_bench/datasets/mrl_sample.py)
and [TraitGym transcript adapter](https://github.com/morrislab/mRNABench/blob/778d691ab91c51c03addeb9219229f2ec81d195c/mrna_bench/datasets/vep_traitgym.py).
[Input inspection metadata](../data/rna-column-inspections.json) records complete
bounded reads of the four UTR-variant tables; source sequences were not retained.
`scripts/curation/rna_column_review.py` updates these assignments without modifying
policy choices, organism mappings or protocol/source participation.

## CENO-P and alignment conditioning

Independent homologs/haplotypes contribute sampling diversity within pretraining
components. Target-plus-alignment processing is a different input and objective.
CENO-P uses real packed MSA rows, row-local and cross-row fusion layers, weighted
causal next-token loss, and ref/alt target-row likelihood differences with fixed
homologous rows. It does not fit a supervised phenotype classifier.

CENO-P is recorded separately, with eleven source-specific protocol/variant arms
on existing dataset–target identities: BRCA1, BRCA2, COSMIC, OMIM/TraitGym
Mendelian, coding and noncoding GWAS, and rare variants in Arabidopsis, worm, fly,
chicken and wild mouse. Exact CENO-P scored row manifests and homologous tensors
are not supplied by the inspected report; GPN-Star score-cohort counts are not
inherited as CENO-P denominators.

[CENO Fig.5 and §2.5](https://cladeteam.github.io/ceno.github.io/assets/paper/CENO_Technical_Report_Version.pdf#page=15),
[MSA architecture/objective/scoring, §§4.9–4.12](https://cladeteam.github.io/ceno.github.io/assets/paper/CENO_Technical_Report_Version.pdf#page=27),
[GPN-Star](https://www.nature.com/articles/s41586-026-11005-5).

## Planning and release eligibility

Coverage and Planning use the same default organism/column/task projection and the
same three header levels. A Planning border requires an explicitly selected source
**and protocol in that column**. Selecting a shared sequence-only
task does not select its CENO-P or AlphaGenome protocol. Public gated releases
remain eligible. The hierarchy does not select entire collections.

The current policy selects Carbon's decoded genomic NIAH under **Midtraining /
Synthetic sequence context / Synthetic long-range dependencies**. The former
human TAD selection and mouse TAD construction annotation are no longer selected;
their scientific definitions remain in the catalogue. BRCA2 input preparation is a
requirement on its OD selection, not a separate construction marker.

Database tables: `training_stages`, `training_groups`, `training_components`,
`protocol_training_components`, `protocol_collections`, and `policy_selections`.
Source participation and released protocol restrictions remain independent. The
catalogue distinguishes human Borzoi 32-bp target/fold arms from native NTv3 1-bp
comparisons even though neither is selected in the current small policy.
