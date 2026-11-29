# Training-data columns

Coverage and Plan share **training stage → data group → column**. The twenty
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
| Pretraining | Gene and RNA sequence | Coding DNA; Gene bodies / splice boundaries; UTRs / mature mRNA; Noncoding RNA |
| Pretraining | Regulatory and chromatin-associated sequence | Promoters / terminators; Enhancers / TF-binding regions; Chromatin-associated DNA |
| Pretraining | Genomic loci and background | Operons / gene clusters / CRISPR loci; Repeats / mobile elements; Genome-wide sequence |
| Midtraining | Natural sequence context | Long gene-centered sequence; Long contiguous genomic sequence |
| Midtraining | Synthetic sequence context | Synthetic long-range dependencies |
| Posttraining | Evolutionary context | Sequence + homologous alignments (MSAs) |
| Posttraining | Functional measurements | DNA + expression profiles; DNA + chromatin / binding measurements; DNA + splice / transcript usage |
| Posttraining | Conditions and instructions | Sequence + cell-state information; Sequence + activity conditions; Sequence + text instructions |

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
- Carbon-X's DNA/text interface has its own posttraining column; the underlying
  phenotype can also have a separate sequence-only evaluation.

Primary definitions: [mRNABench methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC12265608/),
[NTv3 methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC13733737/),
[SpliceAI2 methods](https://assets.illumina.com/content/dam/illumina-marketing/images/genomics-research/articles/spliceai2/SpliceAI2.pdf#page=28),
[Carbon-X model card](https://huggingface.co/HuggingFaceBio/Carbon-X/blob/17de89165e25c49e7de4f845d0e5d464469de359/README.md).
Individual assignment records retain task/protocol-specific evidence.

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

## Plan and release eligibility

Coverage and Plan use the same default organism/column/task projection and the
same three header levels. A Plan border requires a selected, eligible source
**for a qualifying protocol in that column**. Selecting a shared sequence-only
task does not select its CENO-P or AlphaGenome protocol. Public gated releases
remain eligible. No collections are newly selected by this hierarchy.

The mouse TAD construction annotation moves to **Midtraining / Natural sequence
context / Long contiguous genomic sequence**. The selected released human TAD
attention diagnostic stays under **Pretraining / Chromatin-associated DNA**;
attention contrast is not boundary prediction. No gene-suffix construction is
introduced.

Database tables: `training_stages`, `training_groups`, `training_components`,
`protocol_training_components`, `protocol_collections`, and `policy_protocols`.
Source participation and released protocol restrictions are independent: the human
Borzoi selection allows the released 32-bp target/fold arm, not native NTv3 1-bp
target comparisons.
