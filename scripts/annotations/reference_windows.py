"""Count positive windows in accepted reference annotation batches, one species at a time."""

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
from annotations.data_windows import WIDTHS


def nonprimary_sequences(manifest):
    """Return sequence IDs explicitly identified as ALT, patch or non-nuclear.

    Providers can supply a sequence role, an assembly unit, both or neither.
    Unknown roles carry no implication about eligibility.
    """
    role_names = [
        name
        for name in ("assembly_role", "sequence_role", "assembly_unit")
        if name in manifest.schema_arrow.names
    ]
    excluded = set()
    if role_names:
        for batch in manifest.iter_batches(columns=["sequence", *role_names]):
            disallowed = None
            for name in role_names:
                labels = pc.utf8_lower(pc.cast(batch.column(name), pa.string()))
                matches = pc.is_in(
                    labels,
                    value_set=pa.array(
                        [
                            "alt-scaffold",
                            "fix-patch",
                            "novel-patch",
                            "patches",
                            "non-nuclear",
                        ]
                    ),
                )
                matches = pc.or_(
                    matches,
                    pc.fill_null(pc.starts_with(labels, "alt_ref_loci_"), False),
                )
                disallowed = (
                    matches if disallowed is None else pc.or_(disallowed, matches)
                )
            excluded.update(batch.column("sequence").filter(disallowed).to_pylist())
    return excluded


def _mark(tiles, first, last, tier):
    """Mark inclusive ranges on the smallest grid, merging overlapping long ranges."""
    single = first == last
    indices = first[single]
    tiles[indices] = np.minimum(tiles[indices], tier)
    first, last = first[~single], last[~single]
    if not first.size:
        return
    order = np.argsort(first)
    first = first[order]
    high = np.maximum.accumulate(last[order])
    new = np.flatnonzero(first[1:] > high[:-1] + 1) + 1
    for lo, hi in zip(first[np.r_[0, new]], high[np.r_[new - 1, len(high) - 1]]):
        view = tiles[lo : hi + 1]
        np.minimum(view, np.uint8(tier), out=view)


def _offsets(counts):
    return np.cumsum(counts) - counts


def _volume(tiles, lengths):
    result = {tier: {} for tier in (1, 2, 3)}
    small = (lengths - 1) // WIDTHS[0] + 1
    for width in WIDTHS:
        factor = width // WIDTHS[0]
        per_sequence = (lengths - 1) // width + 1
        offsets = _offsets(per_sequence)
        if factor == 1 or not tiles.size:
            levels = tiles
        else:
            # Restart each wider grid at the beginning of each chromosome or contig.
            starts = np.arange(per_sequence.sum(), dtype=np.int64) * factor
            starts += np.repeat(_offsets(small) - factor * offsets, per_sequence)
            levels = np.minimum.reduceat(tiles, starts)
        tails = levels[offsets + per_sequence - 1]
        missing = (-lengths) % width
        histogram = np.bincount(levels, minlength=5).cumsum()
        for cutoff, counts in result.items():
            examples = int(histogram[cutoff])
            tokens = examples * width - int(missing[tails <= cutoff].sum())
            counts[width] = (examples, tokens)
    return result


def count_species_windows(
    ncbi_taxid, sequence_lengths, feature_ids, batches, *, assembly_id
):
    """Return whole-species and per-feature counts from an iterable of Arrow batches.

    The caller supplies the sequence manifest of the species' pinned reference and
    only the corresponding annotation row groups. Files may overlap and arrive in
    any order. Inputs use zero-based half-open coordinates. Memory scales with
    occupied feature classes and the reference genome's tile count.
    """
    if not isinstance(assembly_id, str) or not assembly_id.strip():
        raise ValueError("A pinned assembly identifier is required")
    if any(not isinstance(name, str) or not name for name in sequence_lengths):
        raise ValueError("Expected named reference sequences")
    names = pa.array(list(sequence_lengths), type=pa.string())
    raw_lengths = list(sequence_lengths.values())
    if any(
        isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 1
        for n in raw_lengths
    ):
        raise ValueError(
            "A pinned reference must have positive integer sequence lengths"
        )
    lengths = np.asarray(raw_lengths, dtype=np.int64)
    per_sequence = (lengths - 1) // WIDTHS[0] + 1
    offsets = _offsets(per_sequence)
    shape = int(per_sequence.sum())
    feature_ids = tuple(feature_ids)
    if len(set(feature_ids)) != len(feature_ids):
        raise ValueError("Duplicate reference feature ids")
    occupied = {}
    for batch in batches:
        if not batch.num_rows:
            continue
        arrays = {}
        for key in (
            "ncbi_taxid",
            "assembly_id",
            "sequence",
            "feature_id",
            "tier_id",
            "start",
            "end",
        ):
            col = batch.column(key)
            if col.null_count:
                raise ValueError(f"Missing {key} in an accepted interval")
            arrays[key] = col
        for key in ("ncbi_taxid", "tier_id", "start", "end"):
            if not pa.types.is_integer(arrays[key].type):
                raise ValueError(f"Expected integer {key} in accepted intervals")
        for key in ("assembly_id", "sequence", "feature_id"):
            typ = arrays[key].type
            if pa.types.is_dictionary(typ):
                typ = typ.value_type
            if not (pa.types.is_string(typ) or pa.types.is_large_string(typ)):
                raise ValueError(f"Expected a string {key} in accepted intervals")
        if not pc.all(pc.equal(arrays["assembly_id"], assembly_id)).as_py():
            raise ValueError("Annotation row belongs to a different assembly")
        if not pc.all(pc.equal(arrays["ncbi_taxid"], ncbi_taxid)).as_py():
            raise ValueError("Annotation row belongs to a different species")
        seq = pc.index_in(pc.cast(arrays["sequence"], pa.string()), value_set=names)
        if seq.null_count:
            raise ValueError("Sequence missing from the pinned reference")
        seq = seq.to_numpy()
        start, end, tier = (
            pc.cast(arrays[k], pa.int64()).to_numpy()
            for k in ("start", "end", "tier_id")
        )
        if np.any((start < 0) | (end <= start) | (end > lengths[seq])):
            raise ValueError("Invalid reference interval")
        if np.any((tier < 1) | (tier > 3)):
            raise ValueError("Unexpected evidence tier in accepted intervals")
        first = offsets[seq] + start // WIDTHS[0]
        last = offsets[seq] + (end - 1) // WIDTHS[0]
        features = pc.dictionary_encode(pc.cast(arrays["feature_id"], pa.string()))
        codes = features.indices.to_numpy()
        for code, key in enumerate(features.dictionary.to_pylist()):
            if key not in feature_ids:
                raise ValueError(f"Unexpected reference feature {key}")
            if key not in occupied:
                occupied[key] = np.full(shape, 4, dtype=np.uint8)
            subset = codes == code
            for t in np.unique(tier[subset]):
                use = subset & (tier == t)
                _mark(occupied[key], first[use], last[use], t)
    all_tiles = np.full(shape, 4, dtype=np.uint8)
    features = {}
    for key in feature_ids:
        if key in occupied:
            features[key] = _volume(occupied[key], lengths)
            np.minimum(all_tiles, occupied.pop(key), out=all_tiles)
        else:
            features[key] = {k: {width: (0, 0) for width in WIDTHS} for k in (1, 2, 3)}
    return {"all": _volume(all_tiles, lengths), "features": features}
