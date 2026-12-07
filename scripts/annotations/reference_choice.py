"""Choose primary references from the existing evidence-volume census and verified identities.

Run with PYTHONPATH=scripts python -m annotations.reference_choice AUDIT_DIR OUTPUT.tsv.gz
in a checkout carrying the catalog snapshot. The TSV is a build input for stage_release.
The choice names a coordinate build. The release separately pins the actual FASTA
bytes and sequence manifest, which can differ between mirrors of the same accession.
"""

from __future__ import annotations

import argparse
import ast
import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import project


def rows(path):
    with gzip.open(path, "rt", newline="") as handle:
        yield from csv.DictReader(handle, delimiter="\t")


@dataclass
class Evidence:
    # Maxima are taken separately within each feature to avoid adding releases
    # that count the same loci. Breadth must be witnessed by one actual row.
    volume: dict = field(default_factory=dict)
    broad: dict = field(default_factory=dict)
    strong: bool = False

    def add(self, feature, tier, regions, windows):
        self.volume[feature] = max(self.volume.get(feature, 0), regions)
        if tier <= 2:
            self.strong = True
            # Count compact RNA loci and fragmented gene sets on the same
            # scale as the existing 100-positive-window coverage threshold.
            if max(regions, windows or 0) >= 100:
                self.broad[feature] = min(self.broad.get(feature, 3), tier)


class Identity:
    """Directed containment of whole source sequence inventories; no alignments."""

    def __init__(self):
        self.edges = defaultdict(set)
        self.shared = defaultdict(set)

    def add(self, src, dst):
        if src and dst and src != dst:
            self.edges[src].add(dst)

    def share(self, a, b):
        self.shared[a].add(b)
        self.shared[b].add(a)

    def destinations(self, src):
        seen = {src}
        stack = [src]
        while stack:
            for dst in self.edges.get(stack.pop(), ()):
                if dst not in seen:
                    seen.add(dst)
                    stack.append(dst)
        return seen


def add_report_pairs(identity, directory):
    # Both sides of each NCBI report carry the versioned molecule IDs. Other
    # primary molecules on either side may be absent from the paired assembly.
    # A single (=) entry proves identity for that molecule only.
    inventories = {}
    pairs = {}
    for path in sorted(directory.glob("*.txt")):
        if not path.name.startswith(("GCA_", "GCF_")):
            continue
        match = re.match(r"(GC[AF]_\d+\.\d+)[_.]", path.name)
        if not match:
            continue
        accession = match[1]
        side = "GenBank" if accession.startswith("GCA_") else "RefSeq"
        other = "RefSeq" if side == "GenBank" else "GenBank"
        sequence_ids = set()
        aliases = set()
        header = None
        with path.open() as h:
            for line in h:
                if line.startswith(f"# {other} assembly accession:"):
                    pairs[accession] = line.split(":", 1)[1].strip()
                elif line.startswith("# Sequence-Name\t"):
                    header = line[2:].rstrip().split("\t")
                elif header and not line.startswith("#"):
                    record = dict(zip(header, line.rstrip().split("\t")))
                    if record["Assembly-Unit"] != "Primary Assembly":
                        continue
                    accession_id = record[f"{side}-Accn"]
                    length = int(record["Sequence-Length"])
                    if accession_id not in ("na", ""):
                        sequence_ids.add((accession_id, length))
                        if record["Relationship"] == "=" and record[
                            f"{other}-Accn"
                        ] not in ("na", ""):
                            aliases.add((accession_id, length, record[f"{other}-Accn"]))
        if sequence_ids:
            inventories[accession] = (sequence_ids, aliases)
    for src, dst in pairs.items():
        if src in inventories and dst in inventories:
            own, aliases = inventories[src]
            other, _ = inventories[dst]
            verified = {(a, n) for a, n, b in aliases if (b, n) in other}
            if own <= verified:
                identity.add(src, dst)


def identity_inputs(audit):
    archive = {r["accession"]: r for r in rows(audit / "ncbi-assemblies.tsv.gz")}
    identity = Identity()
    for a, r in archive.items():
        if r["comparison"] == "identical" and r["paired_accession"] not in ("na", ""):
            b = r["paired_accession"]
            identity.add(a, b)
            identity.add(b, a)
    # A versioned molecule ID may name one source rather than an assembly.
    # Its coordinates travel to the verified assembly in one direction only.
    for r in rows(audit / "sequence-labels.tsv.gz"):
        if r["result"] in (
            "exact accession on target",
            "identical paired sequence on target",
        ):
            identity.add(r["source"], r["target"])
    for r in rows(audit / "nonpaired-sequence-all.tsv.gz"):
        if int(r["shared_a"] or 0) and int(r["shared_b"] or 0):
            identity.share(r["assembly_a"], r["assembly_b"])
        if not all(r["seq_count_and_bp_match_catalog_" + i] == "1" for i in "ab"):
            continue
        for i, j in (("a", "b"), ("b", "a")):
            if (
                int(r["ncbi_seq_" + i] or 0) > 0
                and r["shared_" + i] == r["ncbi_seq_" + i]
            ):
                identity.add(r["assembly_" + i], r["assembly_" + j])
    for r in rows(audit / "nonpaired-identical-length-fasta.tsv.gz"):
        if int(r["forward_matches"] or 0) + int(r["reverse_only_matches"] or 0):
            identity.share(r["assembly_a"], r["assembly_b"])
        if r["duplicated_identical_molecule"] != "False":
            continue
        n = int(r["forward_matches"] or 0) + int(r["reverse_only_matches"] or 0)
        for i, j in (("a", "b"), ("b", "a")):
            if n > 0 and n == int(r["num_" + i] or 0):
                identity.add(r["assembly_" + i], r["assembly_" + j])
    # The SHA tables count identical sequences with multiplicity. Identical
    # copies at several addresses cannot prove a single target placement.
    checksums = defaultdict(dict)
    for path in sorted((audit / "sequence-ids").glob("genome-digests-*.tsv.gz")):
        with gzip.open(path, "rt") as h:
            for a, seq, length, digest in csv.reader(h, delimiter="\t"):
                checksums[a][seq] = (int(length), digest)
    for r in rows(audit / "nonpaired-fasta-checksums.tsv.gz"):
        if int(r["identical_pairs"]):
            identity.share(r["assembly_a"], r["assembly_b"])
        for i, j in (("a", "b"), ("b", "a")):
            src, dst = r["assembly_" + i], r["assembly_" + j]
            n = int(r["identical_pairs"])
            if not n or n != int(r["num_seqs_" + i]):
                continue
            own, other = (
                Counter(checksums[src].values()),
                Counter(checksums[dst].values()),
            )
            complete = sum(own.values()) == n and sum(other.values()) == int(
                r["num_seqs_" + j]
            )
            if complete and all(k == 1 and other[key] == 1 for key, k in own.items()):
                identity.add(src, dst)
    fragments = audit.parent / "annotation-availability/fragmented/pair-results.jsonl"
    with fragments.open() as h:
        for line in h:
            r = json.loads(line)
            a, b = r["pair"]
            n = r["same_native_id_length"]
            if n:
                identity.share(a, b)
            if n and n == r["source_ids"]:
                identity.add(a, b)
            if n and n == r["target_ids"]:
                identity.add(b, a)
    for r in json.loads((audit / "ncbi-sequence-examples.json").read_text()):
        for side, other in (("GCA", "GCF"), ("GCF", "GCA")):
            units = {ast.literal_eval(k): v for k, v in r[side]["units"].items()}
            primary = [
                reason
                for (unit, reason), count in units.items()
                if unit == "Primary Assembly" and count
            ]
            if "same" in primary and r[other]["accession"]:
                identity.share(r[side]["accession"], r[other]["accession"])
            if primary == ["same"] and r[other]["accession"]:
                identity.add(r[side]["accession"], r[other]["accession"])
    add_report_pairs(identity, audit.parent / "reference-release")
    return archive, identity


def choose(
    baseline, builds, eligible, identity, prefer=lambda a: (a,), measured_direct=None
):
    """Compare first by native volume; change orientation of the same comparison for substantial T1/T2."""
    if baseline not in builds:
        raise ValueError(f"Baseline assembly {baseline} has no source evidence")
    if not eligible:
        return None, "no available reference"
    if set(builds) == {baseline} and baseline in eligible:
        return baseline, "one source build"
    destinations = {s: identity.destinations(s) for s in builds}
    direct = {
        target: [s for s in builds if target in destinations[s]] for target in eligible
    }
    if baseline not in eligible:
        # Count each feature at most once per build, even if multiple providers
        # or equivalent archives annotate it. No FASTA at the original target
        # means it cannot be pinned even when its annotation volume is large.
        def native_rank(target):
            volume = {}
            for src in direct[target]:
                for feature, n in builds[src].volume.items():
                    volume[feature] = max(n, volume.get(feature, 0))
            return sum(volume.values()), len(volume), prefer(target)

        baseline = max(eligible, key=native_rank)
        default = "best available reference by native volume"
    else:
        default = "substantial evidence already direct"
    broad = {}
    for target, sources in direct.items():
        levels = {}
        for src in sources:
            for feature, tier in builds[src].broad.items():
                levels[feature] = min(levels.get(feature, 3), tier)
        broad[target] = levels
    if broad[baseline] or (measured_direct or {}).get(baseline) is True:
        return baseline, default
    candidates = [s for s in eligible if broad[s]]
    if not candidates:
        reason = (
            "no eligible substantial alternative"
            if any(b.strong for b in builds.values())
            else "no T1/T2"
        )
        return baseline, reason
    equivalent_work = [
        s
        for s in candidates
        if all(baseline in dests or s in dests for dests in destinations.values())
    ]
    if not equivalent_work:
        return baseline, "additional genome comparisons"
    # Shared molecule identity alone cannot establish which features it carries.
    # A source-file measurement can show that no substantial set is already direct.
    if (measured_direct or {}).get(baseline) is not False and any(
        identity.shared.get(a, set()).intersection(direct[baseline] + [baseline])
        for a in builds
        if builds[a].broad
    ):
        return baseline, "shared molecules; strong annotation addresses undetermined"

    def preference(s):
        own = builds.get(s, Evidence())
        return (
            sum(tier == 1 for tier in broad[s].values()),
            len(broad[s]),
            sum(tier == 1 for tier in own.broad.values()),
            len(own.broad),
            sum(own.volume.values()),
            prefer(s),
        )

    return max(equivalent_work, key=preference), "protect native T1/T2"


def census(db):
    result = defaultdict(lambda: defaultdict(Evidence))
    for (
        t,
        a,
        f,
        k,
        n,
        w,
    ) in db.execute("""SELECT e.ncbi_taxid,r.assembly_id,e.feature_id,
            e.tier_id,e.through_regions,e.through_windows
            FROM annotation_evidence e JOIN releases r ON r.id=e.release_id
            WHERE e.tier_id<=3 AND e.regions>0"""):
        if not a:
            raise ValueError(f"Evidence for species {t} has no source assembly label")
        result[t][a].add(f, k, n, w)
    return result


def write_choices(path, choices):
    # Stable content and gzip header independent of file name or build date.
    content = "ncbi_taxid\tassembly_id\n" + "".join(
        f"{t}\t{a or ''}\n" for t, a in sorted(choices.items())
    )
    path.write_bytes(gzip.compress(content.encode(), mtime=0))


def read_choices(path):
    values = {}
    for row in rows(path):
        t, assembly = int(row["ncbi_taxid"]), row["assembly_id"]
        if t in values or assembly.strip() != assembly:
            raise ValueError(f"Invalid primary choice for species {t}")
        values[t] = assembly or None
    return values


def measured_direct_coverage(db, path):
    """Bound native T1/T2 CDSs without guessing which records have a given tier.

    From the original checked GFF, subtract every CDS outside a verified shared
    primary molecule, including uncertain source names, from the catalog's total
    T1/T2 CDS intervals. Even if *all* those outside records qualified, the
    remainder must already have coordinates on the volume-first assembly.
    """
    result = defaultdict(dict)
    for row in json.loads(path.read_text()):
        t, target, rid = row["ncbi_taxid"], row["target"], row["release"]
        evidence = db.execute(
            """SELECT r.assembly_id, r.url, r.sha256, MAX(e.through_regions)
            FROM releases r JOIN annotation_evidence e ON e.release_id=r.id
            WHERE r.id=? AND e.ncbi_taxid=? AND e.feature_id='cds' AND e.tier_id<=2 AND e.regions>0
            GROUP BY r.id""",
            (rid, t),
        ).fetchone()
        if not evidence or tuple(evidence) != (
            row["source"],
            row["url"],
            row["source_sha256"],
            row["cds_through_t2"],
        ):
            raise ValueError(
                f"Source release changed since the direct-coverage measurement for {t}"
            )
        outside = row["raw_cds_not_verified_on_target"]
        total = row["raw_cds"]
        if not (0 <= outside <= total and total >= row["cds_through_t2"]):
            raise ValueError(
                f"Inconsistent CDS census in direct-coverage measurement for {t}"
            )
        if row["cds_through_t2"] - outside < 100:
            raise ValueError(
                f"Insufficient direct CDS support in the measurement for {t}"
            )
        result[t][target] = True
    return result


def run(db, audit):
    archive, identity = identity_inputs(audit)
    baseline = {
        int(r["taxid"]): r["target"]
        for r in rows(audit / "targets-final/assembly-target-census.tsv.gz")
    }
    specialist = defaultdict(set)
    for r in rows(audit / "specialist-fasta-final.tsv.gz"):
        if r["result"] == "matched genome":
            specialist[int(r["taxid"])].add(r["assembly"])
    with gzip.open(
        project.RESEARCH / "catalog/reference-availability.json.gz", "rt"
    ) as h:
        availability = {int(t): r for t, r in json.load(h).items()}
    measured = measured_direct_coverage(
        db, project.RESEARCH / "catalog/reference-cds-overlap.json"
    )
    by_species = census(db)
    if by_species.keys() != baseline.keys():
        raise ValueError(
            "Volume census and current catalog cover different annotated species"
        )

    def prefer(a):
        r = archive.get(a, {})
        return (
            r.get("status") == "latest",
            r.get("refseq_category") in ("reference genome", "representative genome"),
            {"Complete Genome": 4, "Chromosome": 3, "Scaffold": 2, "Contig": 1}.get(
                r.get("level"), 0
            ),
            r.get("date", ""),
            a.startswith("GCF_"),
            a,
        )

    choices, counts = {}, Counter()
    for taxid, builds in by_species.items():
        eligible = {
            a
            for a in builds
            if archive.get(a, {}).get("ftp", "").startswith("https://")
        } | specialist[taxid]
        r = availability.get(taxid)
        if r:
            if r["assembly_id"] != baseline[taxid]:
                raise ValueError(
                    f"Archive review does not match the volume-first baseline for {taxid}"
                )
            if r["eligible"]:
                eligible.add(baseline[taxid])
            else:
                eligible.discard(baseline[taxid])
            alternatives = r["available_alternatives"]
            eligible.update(
                a["assembly_id"] for a in alternatives if a["as_annotation_source"]
            )
            if not eligible:
                eligible.update(a["assembly_id"] for a in alternatives)
        elif baseline[taxid] not in eligible:
            raise ValueError(
                f"Missing source-availability evidence for baseline {baseline[taxid]}"
            )
        chosen, reason = choose(
            baseline[taxid], builds, eligible, identity, prefer, measured[taxid]
        )
        choices[taxid] = chosen
        counts[reason] += 1
    return choices, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    choices, counts = run(project.connect(), args.audit_dir)
    write_choices(args.output, choices)
    print(json.dumps(dict(sorted(counts.items())), indent=2))


if __name__ == "__main__":
    main()
