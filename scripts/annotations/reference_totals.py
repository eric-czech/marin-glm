"""Build exact Data-page totals from the internal reference files."""

import json
import sqlite3
import tempfile
from collections import defaultdict
from contextlib import closing
from itertools import groupby
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from annotations.data_windows import WIDTHS
from annotations.reference_regions import index_regions, planning_counts
from annotations.reference_windows import count_species_windows
from reference_catalog import _transaction, _verified_artifact, validate_release


def _annotation_batches(db, root, manifest):
    for (path, checksum), group in groupby(manifest, key=lambda r: (r[0], r[1])):
        ids = [r[2] for r in group]
        with _verified_artifact(db, root, path, checksum, "annotations") as stream:
            yield from pq.ParquetFile(stream).iter_batches(
                row_groups=ids,
                columns=[
                    "ncbi_taxid",
                    "assembly_id",
                    "sequence",
                    "strand",
                    "start",
                    "end",
                    "feature_id",
                    "tier_id",
                ],
                use_threads=False,
            )


def reference_counts(db, project_root):
    """Yield one role-independent union per pinned species, including empty unions."""
    root = Path(project_root).resolve(strict=True)
    feature_ids = [
        r[0]
        for r in db.execute(
            "SELECT id FROM functional_classes WHERE id!='neutral' ORDER BY \"index\""
        )
    ]
    references = db.execute("""
        SELECT s.ncbi_taxid,s.primary_assembly_id,a.sequence_manifest_path,a.sequence_manifest_sha256
        FROM species s JOIN assemblies a ON a.ncbi_taxid=s.ncbi_taxid AND a.id=s.primary_assembly_id
        ORDER BY s.ncbi_taxid""")
    for taxid, assembly, path, digest in references:
        with _verified_artifact(db, root, path, digest, "sequences") as stream:
            table = pq.ParquetFile(stream).read(columns=["sequence", "length"])
            names, sizes = table.column("sequence"), table.column("length")
            if (
                names.null_count
                or sizes.null_count
                or not pa.types.is_integer(sizes.type)
            ):
                raise ValueError(f"Invalid sequence inventory for species {taxid}")
            lengths = dict(zip(names.to_pylist(), sizes.to_pylist()))
            if len(lengths) != table.num_rows or not all(
                isinstance(n, str) and n for n in lengths
            ):
                raise ValueError(
                    f"Duplicate or missing sequence name for species {taxid}"
                )
        manifest = db.execute(
            """
            SELECT path,sha256,row_group FROM annotation_files
            WHERE ncbi_taxid=? ORDER BY path,row_group""",
            (taxid,),
        )

        scratch = root / "data/support/cache"
        scratch.mkdir(parents=True, exist_ok=True)
        with (
            tempfile.TemporaryDirectory(dir=scratch) as temporary,
            closing(sqlite3.connect(Path(temporary) / "regions.sqlite")) as cache,
            closing(_annotation_batches(db, root, manifest)) as batches,
            closing(
                index_regions(cache, batches, list(lengths), feature_ids)
            ) as indexed,
        ):
            counts = count_species_windows(
                taxid, lengths, feature_ids, indexed, assembly_id=assembly
            )
            counts["reference_features"] = planning_counts(
                cache, feature_ids, list(lengths.values())
            )
        yield taxid, counts


def summarize_species(db, counts):
    """Join roles only after each species' windows have been measured.

    Every pinned species must have one result. Species without a pinned reference
    contribute to the displayed denominator and carry zero reference examples.
    """
    groups = {}
    population = defaultdict(int)
    for taxid, assembly, dated, role in db.execute("""
        SELECT p.ncbi_taxid,s.primary_assembly_id,s.timetree_match,h.role
        FROM primary_species p JOIN species s USING(ncbi_taxid) LEFT JOIN holdouts h USING(ncbi_taxid)"""):
        group = role or ("outside" if dated else "unmapped")
        population[group] += 1
        if assembly is not None:
            groups[taxid] = group
    out = {}
    for group in ("ID", "OD", "outside", "unmapped"):
        tiers = (1, 2) if group in ("ID", "OD") else (2, 3)
        out[group] = {
            str(k): {
                "species": 0,
                "total_species": population[group],
                "counts": {str(w): [0, 0] for w in WIDTHS},
            }
            for k in tiers
        }
    for taxid, result in counts:
        group = groups.pop(taxid, None)
        if group is None:
            raise ValueError(f"Unexpected or repeated reference species {taxid}")
        for k, row in out[group].items():
            windows = result["all"][int(k)]
            row["species"] += windows[WIDTHS[0]][0] > 0
            for w, (n, bases) in windows.items():
                totals = row["counts"][str(w)]
                totals[0] += n
                totals[1] += bases
    if groups:
        raise ValueError(f"Missing window counts for {len(groups)} reference species")
    return out


def store_window_totals(db, project_root):
    """Replace the legacy estimate only after the complete reference aggregate passes."""
    validate_release(db)

    def measured():
        for taxid, result in reference_counts(db, project_root):
            db.execute(
                """UPDATE species SET context=json_set(coalesce(context,'{}'),
                       '$.reference_features',json(?)) WHERE ncbi_taxid=?""",
                (
                    json.dumps(result["reference_features"], separators=(",", ":")),
                    taxid,
                ),
            )
            yield taxid, result

    with _transaction(db):
        counts = summarize_species(db, measured())
        release = json.loads(
            db.execute(
                "SELECT value FROM detail_settings WHERE key='reference_release'"
            ).fetchone()[0]
        )
        envelope = {"referenceRelease": release, "groups": counts}
        db.execute(
            """INSERT INTO detail_settings(key,value) VALUES ('window_counts',?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (json.dumps(envelope, separators=(",", ":")),),
        )
    return counts
