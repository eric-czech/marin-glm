"""Stage a reference release in an existing project catalog.

The input counts and physical Parquet row counts both count accepted interval
assertions. Multiple source records may support identical coordinates. Window
counts are computed separately after taking their union on each reference.
"""

import hashlib
import json
import re
from collections import Counter
from contextlib import contextmanager
from datetime import date
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote, urlsplit


class PrimaryAssembly(NamedTuple):
    ncbi_taxid: int
    assembly_id: str
    fasta_url: str
    fasta_sha256: str
    sequence_manifest_path: str
    sequence_manifest_sha256: str


class Placement(NamedTuple):
    """A source-side census of parts for one release, class and evidence tier."""

    evidence_id: int
    accepted: int
    source_parts: int
    source_sha256: str
    dropped: dict[str, int]


def placement_detail(result):
    for count in (result.accepted, result.source_parts):
        if type(count) is not int or count < 0:
            raise ValueError(f"Invalid part count for evidence {result.evidence_id}")
    if not isinstance(result.source_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", result.source_sha256
    ):
        raise ValueError(f"Missing source checksum for evidence {result.evidence_id}")
    if not isinstance(result.dropped, dict) or any(
        not isinstance(reason, str)
        or not reason.strip()
        or type(count) is not int
        or count <= 0
        for reason, count in result.dropped.items()
    ):
        raise ValueError(
            f"Invalid counts of dropped source parts for evidence {result.evidence_id}"
        )
    if result.source_parts == 0 or result.source_parts != result.accepted + sum(
        result.dropped.values()
    ):
        raise ValueError(
            f"Source parts do not reconcile for evidence {result.evidence_id}"
        )
    return {
        "source_sha256": result.source_sha256,
        "source_parts": result.source_parts,
        "dropped": result.dropped,
    }


class AnnotationFile(NamedTuple):
    """One row group of a Parquet file. The SHA-256 covers the whole file."""

    path: str
    row_group: int
    ncbi_taxid: int
    assembly_id: str
    sha256: str
    intervals: int


@contextmanager
def _transaction(db):
    # A savepoint also works inside the caller's catalog-edit transaction.
    if not db.execute("PRAGMA foreign_keys").fetchone()[0]:
        raise ValueError(
            "Enable SQLite foreign keys before staging a reference release"
        )
    db.execute("SAVEPOINT reference_catalog")
    try:
        yield
        db.execute("RELEASE reference_catalog")
    except BaseException:
        db.execute("ROLLBACK TO reference_catalog")
        db.execute("RELEASE reference_catalog")
        raise


def migrate(db):
    """Prepare a v6 staging catalog. Repeated calls on a v7 catalog are safe."""
    with _transaction(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 7:
            # Fail here if the supplied database has a different v7 schema.
            db.execute("SELECT path, row_group FROM annotation_files LIMIT 0")
            return
        if version != 6:
            raise ValueError(f"Expected catalog schema 6 or 7, found {version}")
        db.execute("ALTER TABLE species ADD COLUMN primary_assembly_id TEXT")
        db.execute("""ALTER TABLE species ADD COLUMN reference_omission_reason TEXT
                   CHECK(reference_omission_reason IS NULL OR
                   (length(trim(reference_omission_reason))>0 AND primary_assembly_id IS NULL))""")
        db.execute("""CREATE UNIQUE INDEX species_reference
                   ON species(ncbi_taxid,primary_assembly_id)""")
        for col in (
            "fasta_url",
            "fasta_sha256",
            "sequence_manifest_path",
            "sequence_manifest_sha256",
        ):
            db.execute(f"ALTER TABLE assemblies ADD COLUMN {col} TEXT")
        db.execute("""ALTER TABLE annotation_evidence ADD COLUMN reference_intervals INTEGER
                   CHECK(reference_intervals IS NULL OR
                         (typeof(reference_intervals)='integer' AND reference_intervals>=0))""")
        db.execute("""CREATE TABLE annotation_files (
                    path TEXT NOT NULL, row_group INTEGER NOT NULL
                      CHECK(typeof(row_group)='integer' AND row_group>=0),
                    ncbi_taxid INTEGER NOT NULL, assembly_id TEXT NOT NULL,
                    sha256 TEXT NOT NULL, intervals INTEGER NOT NULL
                      CHECK(typeof(intervals)='integer' AND intervals>0),
                    PRIMARY KEY (path,row_group),
                    FOREIGN KEY (ncbi_taxid,assembly_id) REFERENCES assemblies(ncbi_taxid,id),
                    FOREIGN KEY (ncbi_taxid,assembly_id) REFERENCES species(ncbi_taxid,primary_assembly_id)
                    )""")
        db.execute(
            "CREATE INDEX annotation_files_by_species ON annotation_files(ncbi_taxid,path,row_group)"
        )
        db.execute("PRAGMA user_version=7")


def _metadata(version, release_date):
    if not isinstance(version, str) or not version or version != version.strip():
        raise ValueError("A nonempty reference release version is required")
    if (
        not isinstance(release_date, str)
        or date.fromisoformat(release_date).isoformat() != release_date
    ):
        raise ValueError(
            "Use an ISO calendar date (YYYY-MM-DD) for the reference release"
        )
    return {"version": version, "date": release_date}


def _location(url, digest):
    loc = urlsplit(url) if isinstance(url, str) else None
    if (
        not loc
        or loc.scheme != "https"
        or not loc.hostname
        or not loc.path.strip("/")
        or loc.username
    ):
        raise ValueError(f"Expected an HTTPS asset location, got {url!r}")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"Missing or invalid SHA-256 for {url}")
    if loc.hostname in {"huggingface.co", "www.huggingface.co", "hf.co"}:
        path = unquote(loc.path)
        if (
            path != loc.path
            or any(part in ("", ".", "..") for part in path[1:].split("/"))
            or not re.fullmatch(
                r"/(?:datasets/|spaces/)?[\w.-]+/[\w.-]+/resolve/[0-9a-f]{40}/.+", path
            )
        ):
            raise ValueError("Hugging Face FASTA URLs must resolve a specific commit")


def artifact_path(kind, digest):
    """Canonical project-relative path of one internal, content-addressed Parquet."""
    if (
        kind not in ("annotations", "sequences")
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        raise ValueError("Invalid reference artifact type or SHA-256")
    return f"data/support/local/references/{kind}/{digest}.parquet"


def _check_path(relative, digest, kind):
    if relative != artifact_path(kind, digest):
        raise ValueError(f"Invalid internal {kind} path: {relative!r}")


@contextmanager
def _verified_artifact(db, root, relative, digest, kind):
    from hub_store import staged_file

    _check_path(relative, digest, kind)
    with staged_file(db, root, relative) as staged:
        path = Path(staged).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError(f"Internal {kind} file is outside the project: {relative}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {relative}")
            # The reader uses these same verified bytes before the store evicts its copy.
            stream.seek(0)
            yield stream


def verify_release_files(db, project_root):
    """Read the bytes only when staging. A public catalog build requires no shards."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    root = Path(project_root).resolve(strict=True)
    for (
        path,
        digest,
    ) in db.execute("""SELECT DISTINCT sequence_manifest_path,sequence_manifest_sha256
                                   FROM assemblies WHERE sequence_manifest_path IS NOT NULL"""):
        with _verified_artifact(db, root, path, digest, "sequences"):
            pass
    decisions = dict(db.execute("SELECT id,tier_id FROM annotation_decisions"))

    @lru_cache(maxsize=8192)
    def evidence(taxid, release, feature, tier):
        row = db.execute(
            """SELECT id, decision_id,json_extract(context,'$.why')
                          FROM annotation_evidence WHERE release_id=? AND feature_id=?
                          AND tier_id=? AND ncbi_taxid=? AND reference_intervals>0""",
            (release, feature, tier, taxid),
        ).fetchone()
        if row is None:
            raise ValueError(
                f"No accepted catalog evidence for {(taxid, release, feature, tier)}"
            )
        return row[0], {row[1], *json.loads(row[2] or "{}")}

    keys = [
        "ncbi_taxid",
        "assembly_id",
        "release_id",
        "feature_id",
        "tier_id",
        "decision_id",
    ]
    observed = Counter()
    manifests = db.execute("""SELECT path,sha256,row_group,ncbi_taxid,assembly_id,intervals
                            FROM annotation_files ORDER BY path,row_group""")
    for (path, digest), rows in groupby(manifests, key=lambda row: (row[0], row[1])):
        groups = list(rows)
        with _verified_artifact(db, root, path, digest, "annotations") as stream:
            parquet = pq.ParquetFile(stream)
            if parquet.num_row_groups != len(groups):
                raise ValueError(
                    f"Physical row-group count disagrees with manifest for {path}"
                )
            for key in keys + [
                "sequence",
                "start",
                "end",
                "strand",
                "record_id",
                "parent_id",
            ]:
                index = parquet.schema_arrow.get_field_index(key)
                if index == -1:
                    raise ValueError(f"Missing or duplicate column {key} in {path}")
                typ = parquet.schema_arrow.field(index).type
                if pa.types.is_dictionary(typ):
                    typ = typ.value_type
                expected_type = (
                    pa.types.is_integer(typ)
                    if key in {"ncbi_taxid", "tier_id", "start", "end"}
                    else pa.types.is_string(typ) or pa.types.is_large_string(typ)
                )
                if not expected_type:
                    raise ValueError(f"Invalid type for {key} in {path}")
            for _, _, group, taxid, assembly, intervals in groups:
                if parquet.metadata.row_group(group).num_rows != intervals:
                    raise ValueError(
                        f"Physical row count disagrees with {path} group {group}"
                    )
                for batch in parquet.iter_batches(
                    row_groups=[group], columns=keys, batch_size=65536
                ):
                    if any(column.null_count for column in batch.columns):
                        raise ValueError(
                            f"Missing provenance or assembly key in {path} group {group}"
                        )
                    counts = (
                        pa.Table.from_batches([batch])
                        .group_by(keys, use_threads=False)
                        .aggregate([("release_id", "count")])
                    )
                    for r in counts.to_pylist():
                        if r["ncbi_taxid"] != taxid or r["assembly_id"] != assembly:
                            raise ValueError(
                                f"Wrong species or assembly in {path} group {group}"
                            )
                        tier = r["tier_id"]
                        ev, rules = evidence(
                            taxid, r["release_id"], r["feature_id"], tier
                        )
                        rule = r["decision_id"]
                        if rule not in rules or decisions.get(rule) != tier:
                            raise ValueError(
                                f"Invalid original evidence decision {rule} for evidence {ev}"
                            )
                        observed[ev] += r["release_id_count"]

    for ev, count in db.execute(
        "SELECT id,reference_intervals FROM annotation_evidence WHERE reference_intervals>0"
    ):
        got = observed.pop(ev, 0)
        if got != count:
            raise ValueError(
                f"Physical assertion count for evidence {ev} is {got}, catalog expects {count}"
            )
    if observed:
        raise ValueError(
            "The files contain evidence outside the accepted catalog evidence"
        )


def validate_release(db):
    """Check the staged catalog against the release contract without using ID/OD roles."""
    result = db.execute(
        "SELECT value FROM detail_settings WHERE key='reference_release'"
    ).fetchone()
    if result is None:
        raise ValueError("The catalog has no reference release")
    meta = json.loads(result[0])
    _metadata(meta["version"], meta["date"])
    checks = {
        "species reference or omission outside the primary species": """
            SELECT s.ncbi_taxid FROM species s LEFT JOIN primary_species p USING(ncbi_taxid)
            WHERE p.ncbi_taxid IS NULL AND
              (s.primary_assembly_id IS NOT NULL OR s.reference_omission_reason IS NOT NULL)""",
        "missing reference decision for annotated species": """
            SELECT s.ncbi_taxid FROM species s JOIN primary_species p USING(ncbi_taxid)
            WHERE p.has_annotations AND s.primary_assembly_id IS NULL AND s.reference_omission_reason IS NULL""",
        "reference not registered to species": """
            SELECT s.ncbi_taxid FROM species s LEFT JOIN assemblies a
              ON a.ncbi_taxid=s.ncbi_taxid AND a.id=s.primary_assembly_id
            WHERE s.primary_assembly_id IS NOT NULL AND a.id IS NULL""",
        "unselected assembly has reference files": """
            SELECT a.ncbi_taxid FROM assemblies a JOIN species s USING(ncbi_taxid)
            WHERE a.id IS NOT s.primary_assembly_id AND
              (a.fasta_url IS NOT NULL OR a.fasta_sha256 IS NOT NULL OR
               a.sequence_manifest_path IS NOT NULL OR a.sequence_manifest_sha256 IS NOT NULL)""",
        "invalid evidence disposition": """
            SELECT e.id FROM annotation_evidence e JOIN species s USING(ncbi_taxid)
            JOIN releases r ON r.id=e.release_id
            WHERE (e.reference_intervals IS NOT NULL) IS NOT
                CASE WHEN e.tier_id IN (1,2,3) AND e.regions>0 AND r.assembly_id IS NOT NULL
                 AND s.primary_assembly_id IS NOT NULL THEN 1 ELSE 0 END
               OR e.ncbi_taxid<>r.ncbi_taxid""",
        "invalid Parquet checksum or row-group sequence": """
            SELECT path FROM annotation_files GROUP BY path
            HAVING min(sha256)<>max(sha256) OR min(row_group)<>0 OR max(row_group)+1<>count(*)""",
        "per-species accepted assertion counts disagree with manifest": """
            WITH e AS (SELECT ncbi_taxid,sum(reference_intervals) n FROM annotation_evidence
                       WHERE reference_intervals IS NOT NULL GROUP BY ncbi_taxid),
                 f AS (SELECT ncbi_taxid,sum(intervals) n FROM annotation_files GROUP BY ncbi_taxid)
            SELECT s.ncbi_taxid FROM species s LEFT JOIN e USING(ncbi_taxid) LEFT JOIN f USING(ncbi_taxid)
            WHERE coalesce(e.n,0)<>coalesce(f.n,0)""",
    }
    for reason, query in checks.items():
        row = db.execute(query + " LIMIT 1").fetchone()
        if row is not None:
            raise ValueError(f"{reason}: {row[0]}")
    for evidence_id, count, raw in db.execute("""
        SELECT id,reference_intervals,json_extract(context,'$.reference_placement')
        FROM annotation_evidence WHERE reference_intervals IS NOT NULL"""):
        if raw is None:
            raise ValueError(
                f"Missing source reconciliation for evidence {evidence_id}"
            )
        detail = json.loads(raw)
        if not isinstance(detail, dict):
            raise TypeError(f"Invalid source reconciliation for evidence {evidence_id}")
        placement_detail(
            Placement(
                evidence_id,
                count,
                detail.get("source_parts"),
                detail.get("source_sha256"),
                detail.get("dropped"),
            )
        )
    for row in db.execute("""SELECT a.fasta_url,a.fasta_sha256,a.sequence_manifest_path,
                           a.sequence_manifest_sha256 FROM species s JOIN assemblies a
                           ON a.ncbi_taxid=s.ncbi_taxid AND a.id=s.primary_assembly_id"""):
        _location(row[0], row[1])
        _check_path(row[2], row[3], "sequences")
    for path, digest in db.execute("SELECT DISTINCT path,sha256 FROM annotation_files"):
        _check_path(path, digest, "annotations")
    for table in ("assemblies", "annotation_files", "annotation_evidence", "species"):
        invalid = db.execute(f"PRAGMA foreign_key_check({table})").fetchone()
        if invalid:
            raise ValueError(f"Invalid catalog foreign key in {invalid[0]}")


def stage_release(
    db,
    *,
    project_root,
    version,
    release_date,
    references,
    omissions,
    files,
    placements,
):
    """Atomically replace the reference release on a staging catalog.

    references and files contain PrimaryAssembly and AnnotationFile tuples.
    omissions contains (taxid, reason). Each Placement reconciles all eligible
    source parts to accepted assertions and reason-specific losses. A measured
    zero requires a positive source census and a reason for every missing part.
    Catalog-only evidence is absent from that iterable. Existing source evidence is never replaced.
    Register any new validated build in assemblies before staging.
    """
    meta = _metadata(version, release_date)
    with _transaction(db):
        migrate(db)
        old = db.execute(
            "SELECT value FROM detail_settings WHERE key='reference_release'"
        ).fetchone()
        if old:
            if json.loads(old[0])["version"] == version:
                raise ValueError(f"Reference release {version} has already been staged")
            db.execute("DELETE FROM annotation_files")
            db.execute(
                "UPDATE species SET primary_assembly_id=NULL,reference_omission_reason=NULL"
            )
            db.execute("""UPDATE assemblies SET fasta_url=NULL,fasta_sha256=NULL,
                       sequence_manifest_path=NULL,sequence_manifest_sha256=NULL WHERE fasta_url IS NOT NULL""")
            db.execute(
                """UPDATE annotation_evidence SET reference_intervals=NULL,
                   context=json_remove(context,'$.reference_placement') WHERE reference_intervals IS NOT NULL"""
            )
        db.execute("DELETE FROM detail_settings WHERE key='window_counts'")
        db.execute("""UPDATE species SET context=json_remove(context,'$.reference_features')
                   WHERE json_type(context,'$.reference_features') IS NOT NULL""")
        for t, assembly, url, sha, seq, seq_sha in references:
            if not isinstance(assembly, str) or not assembly.strip():
                raise ValueError(f"Missing primary assembly for {t}")
            cursor = db.execute(
                """UPDATE species SET primary_assembly_id=?
                                WHERE ncbi_taxid=? AND primary_assembly_id IS NULL""",
                (assembly, t),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Unknown or duplicate reference species {t}")
            cursor = db.execute(
                """UPDATE assemblies SET fasta_url=?,fasta_sha256=?,
                                sequence_manifest_path=?,sequence_manifest_sha256=?
                                WHERE ncbi_taxid=? AND id=?""",
                (url, sha, seq, seq_sha, t, assembly),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    f"Reference {assembly} is not registered to species {t}"
                )
        for t, reason in omissions:
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"Missing reference omission reason for {t}")
            cursor = db.execute(
                """UPDATE species SET reference_omission_reason=?
                                WHERE ncbi_taxid=? AND reference_omission_reason IS NULL
                                AND primary_assembly_id IS NULL""",
                (reason, t),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Unknown species or conflicting omission for {t}")
        db.executemany("INSERT INTO annotation_files VALUES (?,?,?,?,?,?)", files)
        for result in placements:
            detail = placement_detail(result)
            cursor = db.execute(
                """UPDATE annotation_evidence SET reference_intervals=?,
                        context=json_set(context,'$.reference_placement',json(?))
                   WHERE id=? AND reference_intervals IS NULL""",
                (
                    result.accepted,
                    json.dumps(detail, separators=(",", ":"), sort_keys=True),
                    result.evidence_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    f"Unknown or duplicate evidence ID {result.evidence_id}"
                )
        db.execute(
            "INSERT INTO detail_settings(key,value) VALUES ('reference_release',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (json.dumps(meta, sort_keys=True),),
        )
        validate_release(db)
        verify_release_files(db, project_root)
