"""Release conditions for applying the published Carbon-A score threshold."""

DIVISIONS = {
    "fungi",
    "invertebrate",
    "plant",
    "protozoa",
    "vertebrate_other",
    "vertebrate_mammalian",
}


def benchmark_applies(division, genetic_code, warning):
    return division in DIVISIONS and str(genetic_code) == "1" and warning is False
