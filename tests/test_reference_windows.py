import random
import sys
import unittest
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.data_windows import WIDTHS, count_windows
from annotations.reference_windows import count_species_windows


def batch(rows, assembly_id="v1"):
    schema = pa.schema(
        [
            ("ncbi_taxid", pa.int64()),
            ("sequence", pa.string()),
            ("feature_id", pa.string()),
            ("start", pa.int64()),
            ("end", pa.int64()),
            ("tier_id", pa.int8()),
        ]
    )
    return pa.RecordBatch.from_arrays(
        [
            pa.array([row[i] for row in rows], type=field.type)
            for i, field in enumerate(schema)
        ],
        schema=schema,
    ).append_column(
        "assembly_id", pa.array([assembly_id] * len(rows), type=pa.string())
    )


class ReferenceWindows(unittest.TestCase):
    def test_exact_union_across_unordered_sources(self):
        size = WIDTHS[0]
        lengths = {"a": size * 129 + 3, "b": size - 1, "c": 1, "d": size * 16}
        features = ("cds", "promoter", "trna", "rrna")
        rows = [
            (42, "a", "cds", size - 1, size + 1, 3),
            (42, "a", "cds", size, size + 1, 1),
            (42, "a", "promoter", size, size + 1, 2),
            (42, "c", "trna", 0, 1, 1),
            (42, "a", "cds", size * 129 + 2, size * 129 + 3, 3),
            (42, "d", "cds", 0, size * 16, 2),
        ]
        rng = random.Random(4518)
        for _ in range(420):
            name = rng.choice(list(lengths))
            first = rng.randrange(lengths[name])
            rows.append(
                (
                    42,
                    name,
                    rng.choice(features[:3]),
                    first,
                    rng.randrange(first + 1, lengths[name] + 1),
                    rng.randrange(1, 4),
                )
            )
        rows += rows[::7]
        rng.shuffle(rows)
        chunks = [batch(rows[i : i + 13]) for i in range(0, len(rows), 13)]
        result = count_species_windows(
            42, lengths, features, reversed(chunks), assembly_id="v1"
        )
        for key in (*features, None):
            subset = [row for row in rows if key is None or row[2] == key]
            expected = count_windows(
                list(lengths.values()),
                [list(lengths).index(r[1]) for r in subset],
                [r[3] for r in subset],
                [r[4] for r in subset],
                [r[5] for r in subset],
            )
            self.assertEqual(
                result["all"] if key is None else result["features"][key], expected
            )

    def test_planning_loci_and_complete_windows(self):
        import sqlite3
        from annotations.reference_regions import index_regions, planning_counts

        rows = [
            (42, "a", "cds", 0, 2048, 1),
            (42, "a", "cds", 0, 2048, 3),
            (42, "a", "cds", 0, 2048, 2),
            (42, "a", "cds", 2047, 2049, 2),
            (42, "a", "cds", 4096, 4100, 2),
            (42, "b", "intron", 0, 4, 3),
        ]
        b = batch(rows).append_column(
            "strand", pa.array(["+", "+", "-", "unknown", "+", "+"])
        )
        with sqlite3.connect(":memory:") as cache:
            list(index_regions(cache, [b, b], ["a", "b"], ["cds", "intron"]))
            result = planning_counts(cache, ["cds", "intron"], [4100, 14])
        self.assertEqual(result["cds"], [[1, 1], [4, 2], [4, 2]])
        self.assertEqual(result["intron"], [[0, 0], [0, 0], [1, 0]])

    def test_blank_and_singleton_contigs(self):
        for lengths in ({}, {"a": 1}):
            empty = count_species_windows(
                42, lengths, ["cds"], [batch([])], assembly_id="v1"
            )
            self.assertEqual(empty["all"], empty["features"]["cds"])
            self.assertEqual(empty["all"][1][WIDTHS[0]], (0, 0))
        b = batch([(42, k, "cds", 0, 1, 1) for k in ("a", "b")])
        full = count_species_windows(
            42, {"a": 1, "b": 1}, ["cds"], [b], assembly_id="v1"
        )
        self.assertTrue(all(v == (2, 2) for v in full["all"][1].values()))

    def test_identity_and_class_validation(self):
        row = (42, "1", "cds", 0, 1, 2)
        valid = batch([row])
        with self.assertRaisesRegex(ValueError, "Duplicate reference feature"):
            count_species_windows(
                42, {"1": 1}, ["cds", "cds"], [valid], assembly_id="v1"
            )
        with self.assertRaisesRegex(ValueError, "different assembly"):
            count_species_windows(
                42,
                {"1": 1},
                ["cds"],
                [batch([row], assembly_id="v2")],
                assembly_id="v1",
            )
        numeric_seq = valid.set_column(
            valid.schema.get_field_index("sequence"), "sequence", pa.array([1])
        )
        with self.assertRaisesRegex(ValueError, "Expected a string sequence"):
            count_species_windows(
                42, {"1": 1}, ["cds"], [numeric_seq], assembly_id="v1"
            )

    def test_invalid_inputs_are_reported(self):
        row = (42, "a", "cds", 0, 1, 2)
        for i, val in [
            (0, 43),
            (1, "b"),
            (2, "neutral"),
            (3, -1),
            (4, 0),
            (4, 2),
            (5, 4),
            (5, None),
        ]:
            modified = list(row)
            modified[i] = val
            with self.subTest(i=i, val=val), self.assertRaises(ValueError):
                count_species_windows(
                    42, {"a": 1}, ["cds"], [batch([modified])], assembly_id="v1"
                )


if __name__ == "__main__":
    unittest.main()
