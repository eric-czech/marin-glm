"""Count distinct reference loci and complete 2,048 bp Planning windows by class."""

from itertools import groupby

import pyarrow as pa
import pyarrow.compute as pc


def index_regions(cache, batches, names, features):
    """Reduce provider and transcript duplicates to their best eligible tier.

    The per-species index is disk-backed. A coordinate may have a known or
    unknown strand. The strand is part of the locus identity, but two strands
    in one window still contribute a single window.
    """
    cache.execute("""CREATE TABLE regions(
        feature INTEGER, seq INTEGER, start INTEGER, end INTEGER, strand INTEGER, tier INTEGER,
        PRIMARY KEY(feature,seq,start,end,strand)) WITHOUT ROWID""")
    keys = (pa.array(features), pa.array(names), pa.array(["+", "-", "unknown"]))
    for batch in batches:
        codes = []
        for key, values in zip(("feature_id", "sequence", "strand"), keys):
            col = pc.index_in(pc.cast(batch.column(key), pa.string()), value_set=values)
            if col.null_count:
                raise ValueError(f"Unknown {key} in accepted reference regions")
            codes.append(col)
        rows = zip(
            codes[0].to_pylist(),
            codes[1].to_pylist(),
            batch.column("start").to_pylist(),
            batch.column("end").to_pylist(),
            codes[2].to_pylist(),
            batch.column("tier_id").to_pylist(),
        )
        cache.executemany(
            """INSERT INTO regions VALUES(?,?,?,?,?,?)
            ON CONFLICT(feature,seq,start,end,strand) DO UPDATE SET tier=excluded.tier
            WHERE excluded.tier<regions.tier""",
            rows,
        )
        yield batch


def planning_counts(cache, features, lengths):
    """Each cumulative tier gets a locus count and a union of complete windows."""
    result = {}
    ordered = cache.execute("""SELECT feature,seq,start,end,tier FROM regions
                                ORDER BY feature,seq,start,end,strand""")
    for (feature, seq), rows in groupby(ordered, key=lambda row: (row[0], row[1])):
        counts = result.setdefault(features[feature], [[0, 0] for _ in range(3)])
        last_window = [-1, -1, -1]
        limit = lengths[seq] // 2048 * 2048
        for _, _, start, end, tier in rows:
            first = start // 2048
            last = (min(end, limit) - 1) // 2048
            for cutoff in range(tier - 1, 3):
                counts[cutoff][0] += 1
                counts[cutoff][1] += max(
                    0, last - max(first, last_window[cutoff] + 1) + 1
                )
                last_window[cutoff] = max(last, last_window[cutoff])
    return result
