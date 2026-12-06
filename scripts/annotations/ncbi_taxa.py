"""Resolve assembly and annotation identifiers using the NCBI taxdump, independently of TimeTree."""

from functools import cache
import sqlite3
import tarfile

import project


def snapshot(dump, target):
    if target.exists():
        raise FileExistsError(target)
    db = sqlite3.connect(target)
    db.executescript("""
        create table nodes (id integer primary key, parent integer, rank text);
        create table merged (id integer primary key, dest integer);
        create table names (id integer primary key, name text, common text);
    """)
    with tarfile.open(dump, "r:gz") as tf:

        def rows(k):
            for line in tf.extractfile(k + ".dmp"):
                yield line.decode().rstrip("\t|\n").split("\t|\t")

        db.executemany("insert into nodes values (?,?,?)", (r[:3] for r in rows("nodes")))
        db.executemany("insert into merged values (?,?)", rows("merged"))

        def taxa():
            old, attrs = None, {}
            for t, name, _, kind, *_ in rows("names"):
                if t != old and old:
                    yield (
                        old,
                        attrs.get("scientific name"),
                        attrs.get("genbank common name") or attrs.get("common name"),
                    )
                    attrs = {}
                attrs.setdefault(kind, name)
                old = t
            if old:
                yield (
                    old,
                    attrs.get("scientific name"),
                    attrs.get("genbank common name") or attrs.get("common name"),
                )

        db.executemany("insert into names values (?,?,?)", taxa())
    db.commit()
    db.close()


class Taxonomy:
    def __init__(self, path):
        self.db = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)
        self.merged = dict(self.db.execute("select * from merged"))

    @cache
    def info(self, t):
        return self.db.execute(
            "select parent,rank,name,common from nodes join names using(id) where id=?", (t,)
        ).fetchone()

    @cache
    def lineage(self, t):
        if t in self.merged:
            return self.lineage(self.merged[t])
        node = self.info(t)
        if node is None or t == 1:
            return ()
        return (t,) + self.lineage(node[0])

    def species(self, t):
        return next((s for s in self.lineage(t) if self.info(s)[1] == "species"), None)

    def name(self, t):
        return self.info(t)[2]


if __name__ == "__main__":
    p = project.CACHE / "ncbi"
    snapshot(p / "taxdump.gz", p / "taxa.sqlite")


def unspecified(name):
    """An NCBI species-rank bucket can still stand for unknown organisms."""
    return name.endswith((" sp.", " cyanobacterium", " bacterium", " archaeon")) or name.casefold() in {
        "uncultured virus",
        "uncultured marine virus",
        "uncultured marine phage",
        "uncultured densovirus",
    }


def named_species(name):
    """Accept a species-rank binomial, including named nothospecies.

    NCBI may insert a subgenus or append a nomenclature note. Strip these
    only for the check. Keep the original scientific name and TaxID.
    Unnamed isolates and crosses specified as two parents are not species.
    Viruses and prior project identities are handled separately by callers.
    """
    import re

    core = re.sub(r" \((?:subgen\. [^()]+|nom\. [^()]+|SeqCode)\)", "", name)
    m = re.fullmatch(r"(?:Candidatus |[x×] )?\[?[A-Z][A-Za-z.-]+\]? (?:[x×] )?([a-z][a-z.-]+)", core)
    placeholders = {"sp.", "bacterium", "cyanobacterium", "archaeon", "symbiont", "endosymbiont"}
    return m is not None and m[1] not in placeholders
