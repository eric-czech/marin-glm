"""Index version-specific VALIDATED/REVIEWED RefSeq RNA or protein accessions."""

from collections import defaultdict
from intervals import CACHE


def extract():
    root = CACHE / "verified"
    root.mkdir(exist_ok=True)
    data = defaultdict(set)
    for line in (CACHE / "verified.tsv").open():
        t, _, status, tx, protein = line.strip().split("\t")
        if status not in ("REVIEWED", "VALIDATED"):
            continue
        if tx.startswith(("NM_", "NR_")):
            data[t].add(tx)
        elif protein.startswith("NP_"):
            data[t].add(protein)
    for tax, ids in data.items():
        (root / tax).write_text("\n".join(sorted(ids)) + "\n")
    assert data, "empty review set"


if __name__ == "__main__":
    extract()
