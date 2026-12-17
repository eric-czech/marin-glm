# Planning

## Abstract

[Open full-size figure](../site/planning-abstract.html)

## Objectives

### Primary

* Match or exceed SOTA on recognition of select non-coding genomic elements
  * Remain competitive on others and demonstrate a net-gain on taxa x function composite
  * Evaluate on derived taxa x function evals as well as select published evals
    * See [Derived x Published Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&evalView=derived&taxonDetail=mixed), which demonstrates where this is likely possible given the current choice in held-out species
    * Derived evals will be a much lower bar since, like MarinDNA, we are moving the goal posts in defining balanced measures of performance across evolutionary and functional diversity
  * Focus on promoters, enhancers and lncRNA to start
* Produce a base model capable of 131kbp inference across a genome at X% the cost of sequencing that same genome
  * X TBD, but ideally \< 15% assuming \$100 is about as much an academic would want to spend on the human genome (16% \* \$600 for 30x sequencing in 2025 \[[1](https://onlinelibrary.wiley.com/doi/10.1002/mbo3.70104)\] \= \~\$100)
* Produce a high-quality sequence (not nucleotide) classifier for junk detection
  * “Can this 131kbp DNA sequence be ignored?” is the kind of fastText-like building block that would greatly aid in curating high-quality genomic datasets
  * Draft design for this model: [Classifier Architecture](https://eric-czech.github.io/marin-glm/#view=architecture)

### Secondary

* Produce a pre-training dataset optimized over taxa x function
  * Aiming for something analogous to DCLM but a bit more opinionated on balance
  * Stratify by \~30x12 cell matrix as in [Annotations](https://eric-czech.github.io/marin-glm/#view=annotations&taxonDetail=branches) (by “Branch”)
  * Estimated max size is 5.8T tokens (\~4.5T animals, \~1T plants)
    * See [Potential training data](https://eric-czech.github.io/marin-glm/#view=data) pool
* Produce evaluations over the same taxa x function grid
  * I wish this was possible with published evals, but it does not appear to be
    * See [Evaluations](https://eric-czech.github.io/marin-glm/#view=evaluations&sourceView=models&mode=coverage&taxonDetail=mixed&featureDetail=individual) and  [Evo 1 and Evo 2 Evaluation Coverage](https://eric-czech.github.io/marin-glm/#view=reports&report=evo-coverage)
    * The latter report shows that annotations exist to cover what Evo 2 did if limited to only recognition/generation of functional elements
  * Time-permitting, produce generative variants of these evals in addition to the discriminative ones
    * I.e. they are “is an enhancer in this window” by default, but many examples could likely be recast as unconditional “complete this enhancer” tasks
* Produce a normalized annotations dataset that enables projection to a single reference assembly for any species
  * This is effectively a “map” of pre-training data worth generating across the tree of life, but in an unmaterialized form
  * This anchor costs \~1% of what it costs to generate an opinionated dataset from it
  * This makes it much more amenable to research than a giant dataset like OpenGenome2 with poor (or maybe completely absent?) record-level provenance and no annotations
* Demonstrate scaling on OpenGenome2 vs a balanced datasets
  * OG2 at Evo 2 mix weights would be a good control for crafting a dataset better matching a balanced eval
* Demonstrate degradation beyond training data up to 10M years in divergence
  * 10M year is roughly the time between humans and gorillas (short)
  * See [Taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy) for how species within taxa could be assigned to ID and OD splits such that plenty is left for training, development evals and final evals
  * Representative species for each clade above are chosen based on annotation availability and quality (i.e. T1 and T2 per the definitions in [Annotation Evidence Tiers](https://eric-czech.github.io/marin-glm/#view=sources&sourceView=providers))
* Summarize results from interesting technical ablations e.g.:
  * Rho-1 loss vs. token weighting schemes
  * Explicit mRNA inclusion vs. token weighting over transcripts
  * Mmseqs2-derived batch ordering in training (a la PoET)
  * Curriculum-based batch ordering vs random shuffle
  * Loop scaling (possibly w/ Mamba?)
  * [NSA](https://arxiv.org/abs/2502.11089) vs Mamba
* Run in silico validation of novel, sparsely annotated, non-coding genomic elements
  * Cherry-pick novel predictions to complement empirical validation via evals on OD species
  * This may not be possible – it depends on where any predictions like this fall
* Demonstrate at least one productive semi-supervised SAM-like “engine” iteration involving prediction curation and mixture/model re-optimization
  * A process like this for expanding the known world of non-coding functional sequence would be very valuable IMO, even if it only works for a single functional type

## Implementation

### Data

* Define the initial universe of training data entirely relative to known annotations
  * There is a lot available this way, e.g. 131kbp windows extracted around annotations from [88 providers](https://eric-czech.github.io/marin-glm/#view=sources&sourceView=providers) apparently spans roughly [10T unique tokens](https://eric-czech.github.io/marin-glm/#view=data)
* Build an organism taxonomy by flattening subtrees within NCBI to a fixed length tree
  * This is more important in this project than most gLM projects given the focus on finding practical aggregations across tax for mix optimization and composite evals
  * The current proposed [Taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy) has 5 levels: Domain \-\> Division \-\> Branch \-\> Taxon \-\> Species
    * A flattened structure is necessary for usable aggregations
      * The “flattening” is largely a choice of dominant NCBI subtrees with all other paths relegated to an “Other” group for better overall balance
    * Using NCBI directly provides no good way to do this
      * Here is a comparison of NCBI to the proposed taxonomy for Mammals: [ncbi-and-marin-mammal-taxonomy.png](https://gist.githubusercontent.com/eric-czech/80def12cedb6584b8b994f5d5451922b/raw/ncbi-and-marin-mammal-taxonomy.png)
      * Similarly, this shows what it would look like to pick two levels within NCBI to model mammals: [mammal-taxonomy-rollups.md](https://gist.github.com/eric-czech/007bbad16f322dd8ebaae8ad6461011e)
* Materialize a control dataset from OpenGenome2 for scaling ladder development
  * Build base models, isoflop experiments, data pipeline, etc. templates against this while developing the optimized dataset
* Training sequences clustered and deduplicated by mmseqs2
  * Cluster serialized randomly a la PoET-1 \[[1](https://arxiv.org/abs/2306.06156)\] and PoET-2 \[[2](https://arxiv.org/abs/2508.04724)\]
  * Ablation: compare to random ordering by small samples from random blocks
* Training sequences softmasked by repeat caller

### Evaluation

* Define all train/test splits at species level
* Evaluate base model scaling on PPL over ID species sequences by functional class
  * Mask sequence outside of annotations
  * Composite by taxa x function
  * PPL avoids needing to fine-tune online
* Evaluate classifier primarily on ID species sequence classification
  * Composite by taxa x function

### Modeling

* Assume bi-directional, bi-mamba, MoE backbone as base case
  * Compare: Transformer/NSA hybrid backbone; see [Base Model Architecture](https://eric-czech.github.io/marin-glm/#view=architecture&archView=base)
  * Compare: Looping w/ Mamba; see [Schone 2025 MSR](https://arxiv.org/abs/2502.07827v3), [Deng 2026](https://arxiv.org/abs/2605.20670), [Yu 2026](https://arxiv.org/abs/2607.10110)
  * Compare: Mixed (bi-mamba + MLM) & (uni-mamba + CLM) objectives (a la GPT-BERT, HPLT 3)
* Train reference model and use for Rho-1 loss
  * Ablation: Ordinal (exon, intron, intergenic, repeat) weighting
    * Proxy for inclusion of mRNA sequences as DNA a la Evo 2
  * Ablation: Binary repeat mask weight
* Overlay a curriculum onto clustered batches
  * Repeat this ordering of data X times, using 1/X as much of the associated data each time:
    * Loop1: taxa ordering e.g. bacteria \-\> archaea \-\> eukaryotes
    * Loop2: function ordering e.g. ncRNA \-\> transcripts \-\> UTRs \-\> regulatory elements
  * Ablation: X=1 vs X=3
  * Ablation: Random order of clustered batches
* Pre-train at 1bp resolution, distill to other tokenizations providing 1bp logits
  * Assume N_t = teacher size, N_s = student size
  * Assume scaling ladder starting at same model size (same arch, N_t=N_s, 1bp as ceiling)
  * Distill to h-net at N_t=N_s
  * Compare: 1bp, 6-mers and maybe BPE
  * Assess degredation with decreasing N_s using winner
* Each “engine” iteration continues the last with newly upweighted mixture components
  * I.e. no de novo training after first round; future iterations start there
  * Candidate windows from predictions filtered by compbio, AI and gLM approaches depending on the functional element
    * The purpose is primarily to show that the classifier provides flop-matched curation gains over continued training with last mixture
    * Broadly assess annotation providers by species based on divergence with predictions
      * Remove providers+species with exceptionally high perplexity in hold-outs, if any
  * Consider expanding to miRNA, TERC, siRNA, tmRNA and maybe silencers in iteration 2

## Motivation

### Problem statement

* Methods for balancing functional AND evolutionary diversity have not been established for gLM training
  * Current gLMs curate datasets through coarse and sparsely crossed strata by DNA origin and function
    * Evo 2 and many related gLMs mix data largely based on highly frequent or easily reproducible annotations across the tree of life, namely CDS regions and ncRNA (tRNA and rRNA in particular)
    * By “sparsely crossed”, I mean that they choose kingdoms to split data alone, or function alone (e.g. dedicated ncRNA or promoter data), and important but limited combinations of the two (e.g. eukaryotic genes)
  * For example, OpenGenome2 splits on Metagenomes, Eukaryotic genes, and ncRNA to name a few mixture components \[[1](https://huggingface.co/datasets/arcinstitute/opengenome2#training-data-composition)\]
    * For Metagenomes this roughly means finding ORFs with Prodigal and sampling around them
    * For Eukaryotes, the core logic for data prep is leveraging exon annotations, ignoring long introns (the large “stitched” subset)
    * For ncRNA (not kingdom/clade-specific), little significant prep was done beyond a dedupe application much like the rest (e.g. mmseqs 90% identity filter)
  * Notably, regulatory elements like promoters are not intentionally balanced within the flanking gene regions beyond inclusion of a dedicated promoter DB at very low frequency (EPDnew @ .01%)
  * Similarly, FineDNA mixes across kingdoms \[[1](https://huggingface.co/datasets/HuggingFaceBio/FineDNA#the-mix)\] but does nothing explicit to balance across functional elements.  Carbon relies on the Generator RefSeq data \[[2](https://arxiv.org/abs/2502.07272v1)\], which is balanced fairly well across kingdoms \[[3](https://huggingface.co/datasets/HuggingFaceBio/carbon-pretraining-corpus?utm_source=chatgpt.com#5-eukaryote_generator_10b_subset--10b-token-eukaryote-subsample), [2](https://arxiv.org/abs/2502.07272v1) Table S1\], poorly by gene type \[[2](https://arxiv.org/abs/2502.07272v1) Table S2\], excludes regulatory elements, and does not make an explicit effort to jointly balance between species and functional elements
* To my knowledge, there are still no gLMs widely adopted for use across the (non-viral) tree of life beyond Evo 2
  * Evo 2 is too expensive, specialist models are sufficient but specialized, other broad gLMs aren’t as good or are similarly expensive
* Published gLM evaluations are still surprisingly behind coverage of Evo 2 when you map them to a 2D taxa x function view
  * See [Evo 1 and Evo 2 Evaluation Coverage](https://eric-czech.github.io/marin-glm/#view=reports&report=evo-coverage)
  * This is showing:
    * What Evo 1/2 evaluated, and which of these they made public (very little)
    * What you could likely evaluate based on the union of annotations from 88 different [providers](https://eric-czech.github.io/marin-glm/#view=sources&sourceView=providers) like RefSeq/GenBank (broad), Phytozome (clade-specific), FlyBase (species-specific), etc.
    * What public evaluations cover over the same taxa x function view
  * The gist is that there is no simple way to get the same breadth as Evo 2 from existing evals, but it does seem possible to get at least the same coverage from existing annotation sources
* Too little attention has been given to generating highly curated gLM training datasets rather than building gLMs on what exists already
  * This likely needs to happen first, before the adoption and applicability problem above can be addressed with a sufficiently small and fast model
* Methods for model-data co-design to identify and upsample rare, important data have not been explored in DNA language modeling as they have in computer vision and language
  * I see this as a strategy worth pursuing to expand coverage on sparsely known regulatory elements, intergenic lncRNA, and maybe Telomerase RNA genes, miRNA, tmRNA or other quickly evolving or otherwise hard-to-find (but useful) ncRNAs

### Background

#### Functional genomic elements

* A functional genomic element (FGE) is a definable region of a genome whose nucleotide sequence, encoded product, molecular structure, or sequence-dependent interactions contribute to one or more biological processes \[[1](https://www.nature.com/articles/nature11247)\].
* There are many kinds of FGEs \[[2](https://pmc.ncbi.nlm.nih.gov/articles/PMC8744684/)\] and ways to find them \[[3](https://www.pnas.org/doi/full/10.1073/pnas.1318948111)\]
* See [Functional Genomic Elements](https://eric-czech.github.io/marin-glm/#view=reports&report=functional-genomic-elements) for a more exhaustive list, categories of elements, discovery methods, mappings to controlled vocabularies (SO/SOFA) and which of these are most likely relevant for this project
* Some of these are much easier to detect than others
  * CDS
    * Tools like Prodigal (prokaryotes) \[[2](https://github.com/hyattpd/prodigal)\] use very simple patterns like codon/nucleotide frequency statistics and start/stop codons bounding a plausible ORF for detection
    * Tools like AUGUSTUS (eukaryotes) \[[1](https://github.com/Gaius-Augustus/Augustus)\], and GeneMark (both) \[[3](https://genemark.bme.gatech.edu/)\] use more advanced, but still relatively easy to train HMMs or CRFs
  * tRNA
    * Tools like tRNAscan-SE \[[1](https://pmc.ncbi.nlm.nih.gov/articles/PMC8450103/)\] detect these with near 100% accuracy
    * They look for a nearly universal "cloverleaf" structure of RNA implied by complementary bases
    * This is still not perfect though and even the most recent version of tRNAscan-SE has special branches for edge cases like “archaeal tRNA genes with noncanonical introns” requiring dedicated covariance models
  * rRNA
    * These evolve very slowly and are relatively easy to capture with covariance-based methods like Infernal \[[1](https://github.com/EddyRivasLab/infernal)\]
  * Tandem repeats and TEs
    * Highly repetitive patterns lead to fairly reliable identification
  * Telomeres
    * Easily localized to chromosome extremes and consist of highly conserved motifs like TTAGGG (many eukaryotes) or TTTAGGG (most plants)
* Most others are relatively rare, specific to clades, or difficult to find through anything other than experimental means, or easy to find but hard to localize precisely
  * E.g. enhancers/silencers/insulators, lncRNAs, UTR boundaries, snoRNA (absent in bacteria)
* See [Annotations](https://eric-czech.github.io/marin-glm/#view=annotations&taxonDetail=clades) for a summary of select FGE annotation coverage by taxon

#### Model-data co-design

* Methods for model-data co-design are common in computer vision and language
  * The best way to curate a better dataset in many settings is to use your latest model, make a better dataset+model, then repeat
* For CV:
  * Identifying rare segmentation classes in CV is expressed as an “engine” in SAM2/SAM3
    * SAM 3 \[[1](https://arxiv.org/abs/2511.16719v2)\] breaks development into 4 phases where each expands the “visual domain” (i.e. adds more classes to find) and uses increasingly AI-led curation to build the next training dataset
    * The model is updated at least 13 times through those 4 phases based on updates to training data from the last, best model
  * DINOv3 \[[1](https://arxiv.org/abs/2508.10104)\] follows an analogous approach where DINOv2 training recipes are used heavily for curation of new training datasets
    * DINOv2 is used to embed and cluster \~1.7B images in a way that “guarantees a balanced coverage of all visual concepts appearing on the web”
  * Florence-2 \[[1](https://arxiv.org/abs/2311.06242v1)\] is another relevant example where an early model is fine-tuned on rare annotation classes and then fed back into training for the next model over multiple iterations
* For LLMs/VLMs, there are many examples of preceding models used at scale to curate the next generation of training data:
  * Open weight models
    * Qwen2.5 \[[1](https://arxiv.org/abs/2412.15115v2)\], Qwen2.5-Math \[[2](https://arxiv.org/abs/2409.12122v1)\], and Qwen3-VL \[[3](https://arxiv.org/abs/2511.21631v2)\] all mention the use of previous Qwen models for extensive curation
    * Llama 3 \[[1](https://arxiv.org/abs/2407.21783v3)\] used Llama 2 to build data curation classifiers
  * Dedicated studies on iteration
    * [Data Selection Through Iterative Self-Filtering for Vision-Language Settings](https://arxiv.org/html/2606.23611) (MILA 2026\)
      * Explicitly analyzes an iterative cycle where a trained model is used to curate data for the next model
      * 4 rounds of this showed continued improvements on CLIP training
    * [VILA2: VLM Augmented VLM with Self-Improvement](https://arxiv.org/pdf/2407.17453v2)  (NVIDIA 2024\)
      * This also shows continued improvement over 4 rounds of retraining where the prior model is used to generate new synthetic data for the next round
* There are many competing alternatives to this:
  * One is to spend the same budget training on a bigger dataset from the original token pool
    * The 2026 MILA paper above shows that this is actually better
  * Another is to epoch on a limited dataset more
    * The 2024 NVIDIA paper above shows that this was worse
  * “Distillation through data”, e.g. SigLIP 2 \[[1](https://arxiv.org/abs/2502.14786v1)\]
    * A large model is used to heavily curate a training dataset for a smaller model rather than through more direct distillation
  * “Cross-distillation”, e.g. AlphaFold3 \[[1](https://www.nature.com/articles/s41586-024-07487-w)\]
    * “we enrich the training data with structures predicted by AlphaFold-Multimer (v.2.3)”
    * “This cross-distillation greatly reduced the hallucination behaviour of AF3”
  * Indirect approaches like Olmo 3 \[[1](https://arxiv.org/abs/2512.13961)\] where in mid-training, checkpoints are evaluated against multiple mixture possibilities and the best ones chosen from that point on (“microannealing”)
* For genomics, there are also quite a few documented semi-supervised approaches to iterative development; here are a few based on pseudo-labeling as simple analogs to what it might look like using a similar approach with gLMs to identify enhancers, e.g.:
  * [A semi-supervised deep learning approach for predicting the functional effects of genomic non-coding variations](https://link.springer.com/article/10.1186/s12859-021-03999-8) (June 2021\)
    * Uses pseudo-labeling of non-coding variants
  * [Semi-supervised learning with pseudo-labeling compares favorably with large language models for regulatory sequence prediction](https://academic.oup.com/bib/article/25/6/bbae560/7863775) (Nov 2024\)
    * Uses pseudo-labeling to predict TF binding
  * [REUNION: transcription factor binding prediction and regulatory association inference from single-cell multi-omics data](https://pmc.ncbi.nlm.nih.gov/articles/PMC11211829/?utm_source=chatgpt.com) (Jun 2024\)
    * Also uses pseudo-labeling to predict TF binding
  * [DNA augmentations for semi-supervised learning in genomic sequence classification](https://academic.oup.com/nargab/article/8/4/lqag123/8937181?utm_source=chatgpt.com) (Oct 2026\)
    * Uses pseudo-labeling for antimicrobial resistance (AMR) drug-class prediction and multi-class oncovirus family classification

## Execution

### Resources

* Assume 4B-160M model trained for 1e22 FLOPs (5-6k H100 hours @ 50% MFU \[dense\]) in each base model iteration
  * This should take \~3 weeks at past rates \[[1](https://openathena.slack.com/archives/C0CFE9EHVC0/p1795445007231699?thread_ts=1794848654.810219&cid=C0CFE9EHVC0)\]
  * I’d like to do at least 2 iterations, but the later iterations may be significantly cheaper
    * It depends on the prediction \-\> curation \-\> training mix funnel and how many new tokens that produces
* Need storage for \~3T unique token pool with overhead for derivatives of it (so maybe \~5T total)
  * TODO: think of ways to conservatively pre-stratify the token pool defined in [Data](https://eric-czech.github.io/marin-glm/#view=data) so that only a fraction of it needs to be materialized
  * 3T is currently a very rough estimate that guessing at stratification will reduce 5.8T by \~50%
* Need \$500 of CPU compute (GCP rates) for normalization of annotations and alignment to a single reference assembly by species
  * This is 20% done after \~3 days so I think \$500 is pretty accurate for one pass \+ some iterations
  * This appears feasible at the scale proposed [here](https://eric-czech.github.io/marin-glm/#view=annotations)
* Need an unknown amount of CPU compute for clustering, dedupe and sampling
  * TODO: see if Gonzalo can help me guesstimate this

### Risks

* Not enough CW H100 compute
  * My current estimates are all status quo, which may change a lot with Mochi post-training
  * I’m currently not even budgeting for mid-training, but my hope is that Mamba/NSA are faster enough than the MoE-only estimates I’m using that it creates enough surplus to do it
  * This is mitigated some by the fact that I’m intentionally structuring this project around “iterations” on the same model so that I can work at any reasonable budget, and try to extrapolate improvements (i.e. SAM-like “iterations” is a scaling axis)
* Not enough CPU compute
  * I have a poor sense of what compute is necessary to cluster/dedupe \~3T tokens with mmseqs2
* Not possible to get isoflop sweeps fast enough to support this many ablations
  * Mitigate with fall-back to sweeps at largest rung instead
  * Inform by compute-optimality estimates from earlier sweeps
* Guiding pre-training data selection by existing annotations is highly biased
  * E.g. bacterial sequences can’t be sourced in large quantities this way
  * It may make sense to “import” parts of OpenGenome2, much [like HF did with Carbon](https://huggingface.co/datasets/HuggingFaceBio/carbon-pretraining-corpus#description)
  * This should be mitigated somewhat by the fact that we don’t want every bacterial sequence in the world because 1\) it is not balanced by function and 2\) we’re already implicitly compromising on performance in some domains for the sake of better balance so having [\~45%](https://huggingface.co/datasets/arcinstitute/opengenome2#phase-1-pretraining) of our data come purely from Metagenomes like Evo 2 is not likely what we want

## Discussion

* OpenGenome2 contributions
  * Develop first against this as control
  * Publish sequence embeddings and classifications?
    * Rather than build on OpenGenome2, focus on making it curatable
  * Is it even possible to get sequence provenance for it?
  * What other corpora would embeddings be useful for, if used for heuristic screening?
* Safety considerations?
  * Currently all non-viral pathogens are in scope
* Marin DNA 2 (mdna2) is a good fit, given current scope and state of paper
  * Marin DNA 1 "freezes" with "News" of paper?
* Discuss orientation around annotations and implied token pools
* Where do we draw the line on what is "functional"?
  * E.g. can we binarize SO terms to better define hard negatives?
    * See [Functional Genomic Elements](https://eric-czech.github.io/marin-glm/#view=reports&report=functional-genomic-elements)
  * More useful now would be simply deciding if keeping something like psuedogenes is a good hedge on epistemic uncertainty
    * i.e. they're more likely to code for RNAs that we can't model or identify
  * Is "functional" still enough if using a decomposition like "functional", "structural", "repetitive", "vestigial", "neutral"?
    * functional: coding, transcribed and regulatory elements
      * coding: protein-coding genes, coding exons, functional open reading frames (ORFs)
      * noncoding transcribed: rRNA, tRNA, miRNA, siRNA, piRNA, snRNA, snoRNA, functional lncRNA
      * transcriptional regulatory: promoters, enhancers, silencers, insulators, operators, transcription factor binding sites
      * pos-transcriptional regulatory: 5′ and 3′ UTRs, splice sites, branch points, polyadenylation signals, riboswitches, RNA stability elements
    * structural: centromeres, telomeres, chromatin-organizing sequences, replication origins, spacers
    * repetitive: tandem repeats, microsatellites, minisatellites, transposons, retrotransposons
    * vestigial: pseudogenes, fragments, remnants of endogenous viruses, decayed transposons
* Discuss Evo 2 coverage compared to others and emulation of it
  * Do we actually believe what I’m seeing in [Evo 1 and Evo 2 Evaluation Coverage](https://eric-czech.github.io/marin-glm/#view=reports&report=evo-coverage)?
* Discuss ID/OD hold-out strategy
  * Is 10M yrs too short for taxa hold-outs?
  * The scope is basically "tree of life" so the goal is for as little as possible to be OOD
* What are better phylogenetic embeddings than TimeTree?
  * Match rates for 60k species is only \~35% (39k) in [Taxonomy](https://eric-czech.github.io/marin-glm/#view=taxonomy)
* What are good ways to evaluate a heavily recall-optimized project like this?
  * Recall on novel gene detection is one
  * Score whole contigs rather than samples?
  * Check recall over loci covered by CRISPRi experiments (like ENCODE)?
* What are better ways to prioritize individual functional elements to find?
  * Adding more means we’re more likely to beat other models by “balanced” measures
  * This risks overweighting unimportant things
* What are ways to identify hard negatives, i.e. “junk” confidently?
