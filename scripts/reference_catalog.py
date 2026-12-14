"""Stage a reference release in an existing project catalog.

The input counts and physical Parquet row counts both count accepted interval
assertions. Multiple source records may support identical coordinates. Window
counts are computed separately after taking their union on each reference.
"""

import hashlib
import json
import re
import sqlite3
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
    loss_file: str | None = None
    loss_assembly_proof: str | None = None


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
    if bool(result.dropped) != bool(result.loss_file):
        raise ValueError(
            f"Measured losses need a source-part detail file for evidence {result.evidence_id}"
        )
    if result.loss_assembly_proof is not None and (
        not result.loss_file
        or not isinstance(result.loss_assembly_proof, str)
        or not re.fullmatch(r"reconciliation/[0-9a-f]{64}\.json(?:\.gz)?", result.loss_assembly_proof)
    ):
        raise ValueError(f"Invalid loss assembly proof for evidence {result.evidence_id}")
    return {
        **({"loss_file": result.loss_file} if result.loss_file else {}),
        **({"loss_assembly_proof": result.loss_assembly_proof} if result.loss_assembly_proof else {}),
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
    """Prepare a v8 staging catalog. Repeated calls on a v9 catalog are safe."""
    with _transaction(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 9:
            # Fail here if the supplied database has a different v9 schema.
            db.execute("SELECT path, row_group FROM annotation_files LIMIT 0")
            return
        if version != 8:
            raise ValueError(f"Expected catalog schema 8 or 9, found {version}")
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
        db.execute("PRAGMA user_version=9")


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


# Only the input catalog can authorize a species omission. A processing batch
# must never supply an explanation for a species it has yet to process.
OMISSION_REASONS = {"No verified reference", "Catalog only by project scope"}


def _registered_detail(db, path, directory, suffix):
    if not isinstance(path, str) or not re.fullmatch(
        rf"data/support/local/references/{directory}/[0-9a-f]{{64}}\.{suffix}", path
    ):
        raise ValueError(f"Invalid {directory} evidence path: {path!r}")
    from hub_store import unpack

    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    row = cursor.execute("SELECT * FROM detail_assets WHERE path=?", (path,)).fetchone()
    if (
        row is None
        or row["sha256"] != Path(path).stem
        or row["bytes"] < 0
        or row["access"] not in ("hf-public", "hf-private", "local")
        or (row["access"] == "local" and row["hub_url"] is not None)
    ):
        raise ValueError(f"Unregistered {directory} evidence file: {path}")
    if row["access"] != "local":
        unpack(row)
    return row["sha256"]


@contextmanager
def _detail_file(db, root, path, directory, suffix):
    from hub_store import staged_file

    checksum = _registered_detail(db, path, directory, suffix)
    with staged_file(db, root, path) as local, local.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
            raise ValueError(f"SHA-256 mismatch for {path}")
        stream.seek(0)
        yield stream


def _omission_paths(db):
    row = db.execute(
        "SELECT value FROM detail_settings WHERE key='reference_omissions'"
    ).fetchone()
    paths = json.loads(row[0]) if row else []
    if (
        not isinstance(paths, list)
        or any(not isinstance(p, str) for p in paths)
        or len(paths) != len(set(paths))
    ):
        raise ValueError("Expected distinct, registered reference omission receipts")
    for path in paths:
        _registered_detail(db, path, "reconciliation", "json")
    return paths


def _apply_omissions(db, root):
    """A cited finding must identify every affected positive source release."""
    for path in _omission_paths(db):
        with _detail_file(db, root, path, "reconciliation", "json") as stream:
            entries = json.load(stream)
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Empty or invalid reference omission receipt: {path}")
        for entry in entries:
            taxid, reason, findings = (
                entry["ncbi_taxid"],
                entry["reason"],
                entry["findings"],
            )
            if (
                type(taxid) is not int
                or reason not in OMISSION_REASONS
                or not isinstance(findings, list)
                or not findings
            ):
                raise ValueError(f"Invalid terminal reference finding in {path}")
            releases = {}
            for f in findings:
                url = urlsplit(f["source"])
                candidates, detail = f["releases"], f["finding"]
                if (
                    url.scheme != "https"
                    or not url.hostname
                    or not url.path.strip("/")
                    or not isinstance(detail, str)
                    or not detail.strip()
                    or not isinstance(candidates, dict)
                    or not candidates
                    or any(
                        not rid or not isinstance(assembly, str) or not assembly
                        for rid, assembly in candidates.items()
                    )
                ):
                    raise ValueError(
                        f"Missing source, candidates or finding for species {taxid}"
                    )
                if any(
                    rid in releases and assembly != releases[rid]
                    for rid, assembly in candidates.items()
                ):
                    raise ValueError(
                        f"Inconsistent assembly in omission receipt for species {taxid}"
                    )
                releases.update(candidates)
            packed = json.dumps(
                {"path": path, "releases": releases}, separators=(",", ":")
            )
            cur = db.execute(
                """UPDATE species SET reference_omission_reason=?,
                   context=json_set(coalesce(context,'{}'),'$.reference_omission',json(?))
                   WHERE ncbi_taxid=? AND primary_assembly_id IS NULL AND reference_omission_reason IS NULL""",
                (reason, packed, taxid),
            )
            if cur.rowcount != 1:
                raise ValueError(f"Unknown species or conflicting omission for {taxid}")


def _validate_omissions(db):
    paths = set(_omission_paths(db))
    checked = {}
    for taxid, reason, path, releases in db.execute(
        """SELECT ncbi_taxid,reference_omission_reason,
           json_extract(context,'$.reference_omission.path'),
           json_extract(context,'$.reference_omission.releases')
           FROM species WHERE reference_omission_reason IS NOT NULL
           OR json_type(context,'$.reference_omission') IS NOT NULL"""
    ):
        if reason not in OMISSION_REASONS or path not in paths or not releases:
            raise ValueError(f"Missing vetted omission for species {taxid}")
        checked[taxid] = json.loads(releases)
        if not isinstance(checked[taxid], dict) or not checked[taxid]:
            raise ValueError(f"Missing source assemblies for species {taxid}")
    for t, rid, assembly in db.execute(
        """SELECT DISTINCT e.ncbi_taxid,e.release_id,r.assembly_id FROM annotation_evidence e
           JOIN releases r ON r.id=e.release_id JOIN species s ON s.ncbi_taxid=e.ncbi_taxid
           WHERE s.reference_omission_reason IS NOT NULL AND e.tier_id BETWEEN 1 AND 3
           AND e.regions>0 AND r.assembly_id IS NOT NULL"""
    ):
        if checked[t].pop(rid, None) != assembly:
            raise ValueError(
                f"Reference omission does not cover source {rid} for species {t}"
            )
    if any(checked.values()):
        raise ValueError(
            "Reference omission includes a release outside its species' eligible sources"
        )


def _source_fingerprints(db):
    """Use only original releases or retained source ledgers as the input identity."""
    known = {}
    for rid, digest in db.execute("""
        SELECT id,sha256 FROM releases WHERE sha256 IS NOT NULL
        UNION ALL SELECT release_id,sha256 FROM detail_assets WHERE release_id IS NOT NULL
          AND (path LIKE 'data/support/local/evidence/%' OR path LIKE 'data/support/local/annotations/%'
               OR (path='data/support/local/references/source/' || sha256 || '.parquet'
                   AND hub_url IS NOT NULL))
    """):
        known.setdefault(rid, set()).add(digest)
    return known


def _verify_loss_files(db, root):
    """Require per-source-part evidence for measured losses, including measured zeros."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    from annotations.reference_batch import (
        _read_manifest,
        rfam_coordinate_source,
        source_assembly_names,
    )

    @lru_cache(maxsize=None)
    def source_names(proof_name, rid, taxid, catalog_name, url, source_sha):
        summary = _read_manifest(db, root, proof_name)
        matches = [r for r in summary["releases"] if r["release_id"] == rid]
        if len(matches) != 1:
            raise ValueError(f"Loss assembly proof does not uniquely identify release {rid}")
        r = matches[0]
        label, accession = source_assembly_names(r)
        if (label, r["ncbi_taxid"], r["source_url"], r["source_sha256"] or r.get("ledger_sha256")) != (
            catalog_name, taxid, url, source_sha
        ):
            raise ValueError(f"Loss assembly proof differs from catalog source {rid}")
        paired = (
            r.get("source_metadata", {}).get("ncbi_paired_coordinate_source")
            or rfam_coordinate_source(r)
        )
        if paired is None:
            return accession, None
        from hub_store import catalog_path

        path = catalog_path(paired["source_dictionary"])
        digest = paired["source_dictionary_sha256"]
        if _registered_detail(db, path, "sequences", "parquet") != digest:
            raise ValueError(f"Paired source dictionary differs from the original release {rid}")
        with _verified_artifact(db, root, path, digest, "sequences") as stream:
            rows = pq.read_table(stream, columns=["sequence", "length"]).to_pylist()
        lengths = {row["sequence"]: row["length"] for row in rows}
        if not lengths or len(lengths) != len(rows) or any(
            not isinstance(name, str) or not name or type(length) is not int or length <= 0
            for name, length in lengths.items()
        ):
            raise ValueError(f"Invalid paired source dictionary for {rid}")
        return accession, lengths

    source_keys = ["ncbi_taxid", "assembly_id", "release_id", "feature_id", "tier_id"]
    for path, rows in groupby(
        db.execute("""
        SELECT json_extract(e.context,'$.reference_placement.loss_file') AS file,
               e.ncbi_taxid,r.assembly_id,e.release_id,e.feature_id,e.tier_id,
               json_extract(e.context,'$.reference_placement.dropped'),
               json_extract(e.context,'$.reference_placement.loss_assembly_proof'),
               r.url, json_extract(e.context,'$.reference_placement.source_sha256')
        FROM annotation_evidence e JOIN releases r ON r.id=e.release_id
        WHERE json_type(e.context,'$.reference_placement.loss_file')='text'
        ORDER BY file
    """),
        key=lambda row: row[0],
    ):
        aliases = {}
        expected = Counter()
        paired_sources = {}
        for row in rows:
            taxid, assembly, rid, feature, tier = key = tuple(row[1:6])
            if row[7] is not None:
                accession, lengths = source_names(row[7], rid, taxid, assembly, row[8], row[9])
                aliases[taxid, accession, rid, feature, tier] = key
                if lengths is not None:
                    paired_sources[taxid, rid] = accession, lengths
            for reason, count in json.loads(row[6]).items():
                expected[(*key, reason)] += count
        physical = Counter()
        with _detail_file(db, root, path, "placement-detail", "parquet") as stream:
            columns = [
                *source_keys,
                "reason",
                "sequence",
                "start",
                "end",
                "strand",
                "record_id",
            ]
            parquet = pq.ParquetFile(stream)
            if set(columns) - set(parquet.schema_arrow.names):
                raise ValueError(
                    f"Loss detail lacks original coordinates, identity or reason: {path}"
                )
            for batch in parquet.iter_batches(columns=columns, batch_size=65536):
                if any(col.null_count for col in batch.columns):
                    raise ValueError(f"Incomplete original part in loss detail: {path}")
                start, end, strand = (
                    batch.column(key) for key in ("start", "end", "strand")
                )
                if (
                    not pa.types.is_integer(start.type)
                    or not pa.types.is_integer(end.type)
                    or pc.any(pc.less(start, 0)).as_py()
                    or pc.any(pc.less_equal(end, start)).as_py()
                    or not pc.all(
                        pc.is_in(
                            pc.cast(strand, pa.string()),
                            value_set=pa.array(["+", "-", "unknown"]),
                        )
                    ).as_py()
                ):
                    raise ValueError(
                        f"Invalid original coordinates or strand in loss detail: {path}"
                    )
                if paired_sources:
                    # A paired source may contain molecules absent from the
                    # published assembly. Verify against its own dictionary.
                    geometry = pa.Table.from_batches([batch]).select(
                        ["ncbi_taxid", "assembly_id", "release_id", "sequence", "end"]
                    )
                    for row in geometry.group_by(
                        ["ncbi_taxid", "assembly_id", "release_id", "sequence"], use_threads=False
                    ).aggregate([("end", "max")]).to_pylist():
                        source = paired_sources.get((row["ncbi_taxid"], row["release_id"]))
                        if source is None:
                            continue
                        accession, lengths = source
                        if row["assembly_id"] != accession:
                            raise ValueError(f"Loss assembly differs from paired source: {path}")
                        if row["end_max"] > lengths.get(row["sequence"], 0):
                            raise ValueError(f"Loss interval outside paired source sequence: {path}")
                keys = [*source_keys, "reason"]
                counts = (
                    pa.Table.from_batches([batch])
                    .group_by(keys, use_threads=False)
                    .aggregate([("record_id", "count")])
                )
                for row in counts.to_pylist():
                    key = tuple(row[k] for k in source_keys)
                    physical[(*aliases.get(key, key), row["reason"])] += row["record_id_count"]
        if physical != expected:
            raise ValueError(
                f"Physical placement losses disagree with source reconciliation: {path}"
            )


def verify_release_files(db, project_root):
    """Read the bytes only when staging. A public catalog build requires no shards."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    from annotations.reference_windows import nonprimary_sequences

    root = Path(project_root).resolve(strict=True)
    dictionaries = {
        (t, a): (path, digest)
        for t, a, path, digest in db.execute(
            """SELECT ncbi_taxid,id,sequence_manifest_path,sequence_manifest_sha256 FROM assemblies
           WHERE sequence_manifest_path IS NOT NULL"""
        )
    }
    verified = set()

    @lru_cache(maxsize=1)
    def sequence_dictionary(path, digest):
        with _verified_artifact(db, root, path, digest, "sequences") as stream:
            file = pq.ParquetFile(stream)
            table = file.read(columns=["sequence", "length"])
            names, sizes = table["sequence"].to_pylist(), table["length"].to_pylist()
            lengths = dict(zip(names, sizes))
            if (
                len(lengths) != len(names)
                or not lengths
                or any(
                    not isinstance(k, str) or not k or type(n) is not int or n <= 0
                    for k, n in lengths.items()
                )
            ):
                raise ValueError(
                    f"Invalid or duplicate sequence in the verified reference dictionary {path}"
                )
            excluded = nonprimary_sequences(file)
        verified.add((path, digest))
        return lengths, excluded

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
                            FROM annotation_files ORDER BY MIN(ncbi_taxid) OVER(PARTITION BY path),path,row_group""")
    for (path, digest), rows in groupby(manifests, key=lambda row: (row[0], row[1])):
        groups = list(rows)
        # Restore dictionaries before opening the annotation shard. Only the
        # species represented in this one shard need to be held in memory.
        checks = {
            (t, a): sequence_dictionary(*dictionaries[t, a])
            for t, a in {(r[3], r[4]) for r in groups}
        }
        with _verified_artifact(db, root, path, digest, "annotations") as stream:
            parquet = pq.ParquetFile(stream)
            if parquet.num_row_groups != len(groups):
                raise ValueError(
                    f"Physical row-group count disagrees with manifest for {path}"
                )
            columns = [*keys, "sequence", "start", "end", "strand", "record_id"]
            # Standalone loci from providers such as Rfam have no transcript parent.
            has_parent_field = "parent_id" in parquet.schema_arrow.names
            has_cds_phase = "cds_phase" in parquet.schema_arrow.names
            required_columns = columns[:]
            if has_cds_phase:
                columns.append("cds_phase")
            schema_columns = [*columns, "parent_id"] if has_parent_field else columns
            for key in schema_columns:
                index = parquet.schema_arrow.get_field_index(key)
                if index == -1:
                    raise ValueError(f"Missing or duplicate column {key} in {path}")
                typ = parquet.schema_arrow.field(index).type
                if pa.types.is_dictionary(typ):
                    typ = typ.value_type
                expected_type = (
                    pa.types.is_integer(typ)
                    if key in {"ncbi_taxid", "tier_id", "start", "end", "cds_phase"}
                    else pa.types.is_string(typ) or pa.types.is_large_string(typ)
                )
                if not expected_type:
                    raise ValueError(f"Invalid type for {key} in {path}")
            for _, _, group, taxid, assembly, intervals in groups:
                if parquet.metadata.row_group(group).num_rows != intervals:
                    raise ValueError(
                        f"Physical row count disagrees with {path} group {group}"
                    )
                lengths, forbidden = checks[taxid, assembly]
                for batch in parquet.iter_batches(
                    row_groups=[group],
                    columns=columns,
                    batch_size=65536,
                ):
                    if any(batch.column(name).null_count for name in required_columns):
                        raise ValueError(
                            f"Missing provenance or assembly key in {path} group {group}"
                        )
                    if has_cds_phase:
                        phase = batch.column("cds_phase")
                        valid_phase = pc.is_in(phase, value_set=pa.array([0, 1, 2], type=phase.type))
                        invalid = pc.and_(
                            pc.is_valid(phase),
                            pc.or_(
                                pc.not_equal(batch.column("feature_id"), "cds"),
                                pc.invert(valid_phase),
                            ),
                        )
                        if pc.any(invalid).as_py():
                            raise ValueError(
                                f"Invalid CDS phase in {path} group {group}"
                            )
                    strands = pc.cast(batch.column("strand"), pa.string())
                    if not pc.all(
                        pc.is_in(strands, value_set=pa.array(["+", "-", "unknown"]))
                    ).as_py():
                        raise ValueError(
                            f"Invalid feature strand in {path} group {group}"
                        )
                    record_ids = pc.cast(batch.column("record_id"), pa.large_string())
                    if pc.any(
                        pc.equal(pc.utf8_trim_whitespace(record_ids), "")
                    ).as_py():
                        raise ValueError(
                            f"Empty source record identifier in {path} group {group}"
                        )
                    table = pa.Table.from_batches([batch])
                    start, end = batch.column("start"), batch.column("end")
                    if pc.any(
                        pc.or_(pc.less(start, 0), pc.greater_equal(start, end))
                    ).as_py():
                        raise ValueError(
                            f"Invalid half-open interval in {path} group {group}"
                        )
                    for row in (
                        table.select(["sequence", "end"])
                        .group_by("sequence", use_threads=False)
                        .aggregate([("end", "max")])
                        .to_pylist()
                    ):
                        sequence = row["sequence"]
                        if sequence in forbidden:
                            raise ValueError(
                                f"Accepted interval on nonprimary sequence {sequence} of {assembly}"
                            )
                        if (
                            sequence not in lengths
                            or row["end_max"] > lengths[sequence]
                        ):
                            raise ValueError(
                                f"Accepted interval outside the verified molecule dictionary of {assembly}: {sequence}"
                            )
                    counts = table.group_by(keys, use_threads=False).aggregate(
                        [("release_id", "count")]
                    )
                    for r in counts.to_pylist():
                        if r["ncbi_taxid"] != taxid or r["assembly_id"] != assembly:
                            raise ValueError(
                                f"Wrong species or assembly in {path} group {group}"
                            )
                        if not has_parent_field and r["feature_id"] in {
                            "cds", "intron", "5utr", "3utr", "lncrna"
                        }:
                            raise ValueError(
                                f"Missing parent_id for transcript features in {path}"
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

    for reference in set(dictionaries.values()) - verified:
        sequence_dictionary(*reference)
    _verify_loss_files(db, root)


def _check_primary_distributions(db):
    """Two providers may ship different sequence inventories under one assembly accession."""
    from project import RESEARCH

    # Each comparison cites the physical product chosen for that species.
    # Only investigated distribution differences need a supplemental receipt.
    species = set()
    for filename in ("svevo-assembly-sequences.json",):
        # A missing versioned receipt must stop staging and publication.
        receipt = json.loads((RESEARCH / "catalog" / filename).read_text())
        t = receipt["ncbi_taxid"]
        if t in species:
            raise ValueError(f"Multiple primary-distribution receipts for species {t}")
        species.add(t)
        a = db.execute(
            """SELECT a.id,a.fasta_url,a.fasta_sha256,a.sequence_manifest_sha256
            FROM species s JOIN assemblies a ON a.ncbi_taxid=s.ncbi_taxid AND a.id=s.primary_assembly_id
            WHERE s.ncbi_taxid=?""",
            (t,),
        ).fetchone()
        if a is None:
            continue
        product = receipt["assembly_products"][receipt["primary_product"]]
        assembly, url, sha, dictionary = a
        if (assembly, sha, dictionary) != (
            receipt["assembly_accession"],
            product["compressed_file_sha256"],
            product["sequence_manifest_sha256"],
        ):
            raise ValueError(
                f"Reference distribution disagrees with the verified FASTA or molecule dictionary for species {t}"
            )
        for alternative in receipt["assembly_products"].values():
            if url == alternative["url"] and any(
                alternative[k] != product[k]
                for k in ("compressed_file_sha256", "molecules", "total_bases")
                if k in alternative and k in product
            ):
                raise ValueError(f"Known different FASTA distribution for species {t}")
        if (
            url != product["url"]
            and not db.execute(
                "SELECT 1 FROM detail_assets WHERE hub_url=? AND sha256=? AND bytes=?",
                (url, sha, product["bytes"]),
            ).fetchone()
        ):
            raise ValueError(
                f"Unverified mirror for the chosen FASTA distribution of species {t}"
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
    _validate_omissions(db)
    source_digests = _source_fingerprints(db)
    for evidence_id, release, count, regions, raw in db.execute("""
        SELECT id,release_id,reference_intervals,regions,json_extract(context,'$.reference_placement')
        FROM annotation_evidence WHERE reference_intervals IS NOT NULL"""):
        if raw is None:
            raise ValueError(
                f"Missing source reconciliation for evidence {evidence_id}"
            )
        detail = json.loads(raw)
        if not isinstance(detail, dict):
            raise TypeError(f"Invalid source reconciliation for evidence {evidence_id}")
        if detail.get("source_sha256") not in source_digests.get(release, ()):
            raise ValueError(
                f"Source fingerprint differs from the catalog for evidence {evidence_id}"
            )
        original_parts = detail.get("source_parts")
        if type(original_parts) is not int or original_parts < regions:
            raise ValueError(
                f"Source census is smaller than the catalog's distinct regions for evidence {evidence_id}"
            )
        if detail.get("loss_file") is not None:
            _registered_detail(db, detail["loss_file"], "placement-detail", "parquet")
        placement_detail(
            Placement(
                evidence_id,
                count,
                detail.get("source_parts"),
                detail.get("source_sha256"),
                detail.get("dropped"),
                detail.get("loss_file"),
                detail.get("loss_assembly_proof"),
            )
        )
    for row in db.execute("""SELECT a.fasta_url,a.fasta_sha256,a.sequence_manifest_path,
                           a.sequence_manifest_sha256 FROM species s JOIN assemblies a
                           ON a.ncbi_taxid=s.ncbi_taxid AND a.id=s.primary_assembly_id"""):
        _location(row[0], row[1])
        _check_path(row[2], row[3], "sequences")
    _check_primary_distributions(db)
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
    assembly_choices,
    files,
    placements,
):
    """Atomically replace the reference release on a staging catalog.

    references and files contain PrimaryAssembly and AnnotationFile tuples.
    assembly_choices is the generated reference_choice TSV path or its species-to-assembly map.
    Every pinned FASTA must match that selection, including when staging a new release.
    Approved omissions come from the input catalog (see _apply_omissions).
    Each Placement reconciles all eligible
    source parts to accepted assertions and reason-specific losses. A measured
    zero requires a positive source census and a reason for every missing part.
    Catalog-only evidence is absent from that iterable. Existing source evidence is never replaced.
    Register any new validated build in assemblies before staging.
    """
    if isinstance(assembly_choices, (str, Path)):
        from annotations.reference_choice import read_choices

        assembly_choices = read_choices(Path(assembly_choices))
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
                """UPDATE species SET primary_assembly_id=NULL,reference_omission_reason=NULL,
                   context=json_remove(context,'$.reference_omission')
                   WHERE primary_assembly_id IS NOT NULL OR reference_omission_reason IS NOT NULL"""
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
        annotated = {
            row[0]
            for row in db.execute(
                "SELECT DISTINCT ncbi_taxid FROM annotation_evidence WHERE tier_id<=3 AND regions>0"
            )
        }
        if set(assembly_choices) != annotated:
            raise ValueError(
                "Assembly choices do not cover exactly the annotated species"
            )
        for t, assembly, url, sha, seq, seq_sha in references:
            if assembly_choices.get(t) != assembly:
                raise ValueError(
                    f"Pinned assembly disagrees with primary choice for species {t}"
                )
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
        _apply_omissions(db, Path(project_root).resolve(strict=True))
        for (t,) in db.execute(
            "SELECT ncbi_taxid FROM species WHERE reference_omission_reason='No verified reference'"
        ):
            if assembly_choices.get(t) is not None:
                raise ValueError(
                    f"Species {t} has an available assembly choice despite the no-reference finding"
                )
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
