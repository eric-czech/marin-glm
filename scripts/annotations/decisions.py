"""Evidence criteria used in the December inventory. Applied rules live in the snapshot."""

CATEGORIES = {"C": "Curated", "P": "Predicted", "O": "Other"}
GFF = "https://www.ncbi.nlm.nih.gov/datasets/docs/v2/reference-docs/file-formats/annotation-files/about-ncbi-gff3/"
RULES = {
    "C.review": (
        "Exact version of the RefSeq transcript or coding product is REVIEWED or VALIDATED. Protein review applies only to CDS.",
        "https://www.ncbi.nlm.nih.gov/books/NBK50679/",
    ),
    "C.mane": ("Expert-agreed MANE transcript.", "https://www.ncbi.nlm.nih.gov/refseq/MANE/"),
    "C.havana": (
        "GENCODE level 1 or 2, or explicit manual HAVANA annotation.",
        "https://www.gencodegenes.org/pages/data_format.html",
    ),
    "C.sgd": (
        "SGD locus on the community reference, excluding dubious ORFs.",
        "https://www.yeastgenome.org/",
    ),
    "C.pombase": (
        "Gene structure maintained by PomBase on its reference chromosomes.",
        "https://www.pombase.org/",
    ),
    "C.dicty": ("dictyBase-linked coding model in the manually curated reference.", "https://dictybase.org/"),
    "C.ecocyc": (
        "EcoCyc-linked feature on the curated MG1655 chromosome.",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC10729931/",
    ),
    "C.junction": (
        "The model explicitly reports support for all annotated introns. This supports the splice gaps only.",
        GFF,
    ),
    "C.init": (
        "Transcription initiation was measured or curated. Start sites or clusters mark promoter presence.",
        "",
    ),
    "C.reporter": (
        "Positive functional reporter or perturbation assay on this species’ DNA. Activity can depend on assay context.",
        "",
    ),
    "C.ends": ("Transcript boundary evidence on the native reference supports this feature.", ""),
    "C.rap": (
        "Representative transcript has a RAP curation date, AK cDNA and protein accession for the coding model.",
        "https://rapdb.dna.naro.go.jp/download/irgsp1.html",
    ),
    "C.cdna": (
        "The rice representative transcript cites an AK cDNA. Exon gaps identify the introns.",
        "https://rapdb.dna.naro.go.jp/download/irgsp1.html",
    ),
    "C.longread": (
        "Junctions from the Iso-Seq subset of AtRTD3.",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC9264592/",
    ),
    "C.sno": (
        "snoDB reports measured expression of this snoRNA.",
        "https://bioinfo-scottgroup.med.usherbrooke.ca/snoDB/about/",
    ),
    "C.tiling": (
        "Good array signal and individually verified transcript end. Positions are approximate, rounded to the nearest base.",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC2710873/",
    ),
    "P.model": (
        "Gene model without feature-specific proof of manual review or direct experimental support. Includes inferred exon gaps and coding flanks.",
        "",
    ),
    "P.orf": (
        "Coding boundaries inferred from a transcript model. Transcript detection alone does not verify translation or UTR limits.",
        "",
    ),
    "P.sno": ("Catalogued snoRNA without the measured-expression flag.", ""),
    "P.scan": (
        "Computational tRNAscan-SE call, excluding pseudogenes and unresolved isotypes.",
        "https://gtrnadb.ucsc.edu/",
    ),
    "P.rfam": (
        "Rfam covariance-model hit on an exact versioned sequence in the primary assembly.",
        "https://docs.rfam.org/",
    ),
    "P.carbon": (
        "Complete discrete CDS call from Carbon-A. No probability threshold applied.",
        "https://huggingface.co/collections/HuggingFaceBio/carbon-annotation-database",
    ),
    "P.projection": (
        "Intact TOGA coding projection from the documented reference species. Gaps between coding blocks give internal introns.",
        "https://genome.senckenberg.de/download/TOGA/README.txt",
    ),
    "P.cage": ("Enhancer function inferred from bidirectional initiation.", ""),
    "P.chromatin": (
        "Function inferred from chromatin state, marks or linked expression. The full set lacks direct functional confirmation.",
        "",
    ),
    "O.partial": ("Incomplete coding model or unresolved transcript boundary.", ""),
    "O.mapping": ("Flagged assembly, strand, frameshift or alignment discrepancy.", ""),
    "O.nonprimary": (
        "Organelle, alternative locus or patch outside the primary genomic coordinate inventory.",
        "",
    ),
    "O.range": ("Invalid, inconsistent or out-of-range interval.", ""),
    "O.provenance": ("Submitted annotation without an identifiable model method or review basis.", ""),
    "O.pseudo": ("Annotated pseudogene.", ""),
    "O.dubious": ("The provider flags the locus as dubious.", ""),
    "O.microgap": (
        "The gap is 1–5 bp. Such gaps can correct alignment or reading-frame errors. We exclude them from intron labels.",
        GFF,
    ),
    "O.short": ("The entire coding model contains fewer than three distinct bases.", ""),
    "O.projection": ("TOGA did not classify the projected transcript as intact.", ""),
    "O.trna": ("The tRNA isotype or anticodon could not be resolved.", ""),
    "O.fragment": ("Fragment or clone without a verified coordinate on this species’ genome.", ""),
    "O.foreign": ("Coordinates were released on another species’ genome. No verified native interval.", ""),
    "O.unlocated": ("No usable reference-linked positive intervals identified for this class.", ""),
    "O.proxy": ("A predicted transcript start alone does not establish a promoter.", ""),
    "O.empty": ("Release contains no discrete CDS records. This does not establish biological absence.", ""),
    "O.missing": ("Coverage index lists the assembly but no discrete CDS file was identified.", ""),
    "O.rna": ("RNA genome outside the DNA inventory.", ""),
    "O.summary": (
        "Aggregate total for the same experiment. The genomic calls are represented separately.",
        "",
    ),
    "O.raw": ("Raw measurements without usable positive labels for this feature.", ""),
}
RULES.update(
    {
        "C.pol3": (
            "Pol III binding passes the study threshold on both flanks and the tRNA locus. Exact same-build gene and strand match.",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC3184141/",
        ),
        "O.confirm": (
            "Measured locus could not be reconciled exactly to the tRNA model on the study reference.",
            "",
        ),
    }
)
RULES.update(
    {
        "C.cap": (
            "RefSeq explicitly reports experimental cap analysis for the transcript. Its strand-specific start is a promoter anchor, not a measured promoter width.",
            GFF,
        ),
        "P.helminths": (
            "WTSI comparative helminth gene annotation.",
            "https://www.nature.com/articles/s41588-018-0262-1",
        ),
        "P.timema": (
            "Lausanne stick insect comparative genome annotation.",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC8865771/",
        ),
        "P.jgi": (
            "Joint Genome Institute annotation pipeline.",
            "https://jgi.doe.gov/sites/default/files/2024-12/SP_FungalAlgal_SOP2024.pdf",
        ),
    }
)
RULES.update(
    {
        "O.dolphin": (
            "Common and white-beaked dolphin DNA was aligned to the bottlenose dolphin reference. The latter was not the assayed species.",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC4313353/",
        ),
        "C.summit": (
            "Reporter summit with ≥2-fold enrichment and p < 0.001 in two replicates within 250 bp. Counts locate activity without defining its width.",
            "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE40739",
        ),
    }
)
