import sys
import unittest
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.data_windows import WIDTHS, count_windows


class WindowTests(unittest.TestCase):
    def test_tails_and_intersections(self):
        # Straddling the first boundary counts two windows. Duplicating
        # the same call cannot add a third. A separate short contig can.
        counts = count_windows([9000, 5], [0, 0, 1, 1], [8191, 8191, 4, 0], [8193, 8193, 5, 1], [1, 2, 2, 4])
        self.assertEqual(counts[1][8192], (2, 9000))
        self.assertEqual(counts[2][8192], (3, 9005))
        self.assertEqual(counts[3][131072], (2, 9005))

    def test_against_explicit_sets(self):
        r = Random(981)
        sizes = [1, 1713, *[k + d for k in WIDTHS for d in (-1, 0, 1)], 7162001]
        records = []
        for _ in range(160):
            s = r.randrange(len(sizes))
            a = r.randrange(sizes[s])
            records.append((s, a, r.randint(a + 1, sizes[s]), r.randint(1, 4)))
        got = count_windows(sizes, *zip(*records))
        for cutoff, values in got.items():
            for w, result in values.items():
                tiles = {
                    (s, k)
                    for s, a, b, tier in records
                    if tier <= cutoff
                    for k in range(a // w, (b - 1) // w + 1)
                }
                tokens = sum(min(w, sizes[s] - k * w) for s, k in tiles)
                self.assertEqual(result, (len(tiles), tokens))

    def test_empty(self):
        self.assertEqual(count_windows([], [], [], [], [])[1][8192], (0, 0))
        self.assertEqual(count_windows([25], [0], [0], [25], [3])[1][8192], (0, 0))

    def test_unmapped(self):
        with self.assertRaises(ValueError):
            count_windows([25], [-1], [0], [1], [1])
        with self.assertRaises(ValueError):
            count_windows([25], [0], [0], [26], [2])


class SnapshotTests(unittest.TestCase):
    def test_data_uses_taxonomy_partitions(self):
        from collections import Counter

        from site_payload import payload

        atlas = payload("annotation-evidence")
        taxonomy = atlas["taxonomy"]
        branches = taxonomy["branches"]
        groups = {
            branch for branch, spec in branches.items()
            if spec["parent_id"] == "eukaryotes" or (spec["parent_id"] is None and branch != "eukaryotes")
        }
        expected, population = Counter(), Counter()
        for s in atlas["species"].values():
            p = s.get("role") or ("outside" if s["placed"] else "unmapped")
            branch = taxonomy["clades"][s["clade_id"]]["branch"]
            lineage = [*branches[branch]["ancestors"], branch]
            group = lineage[1] if lineage[0] == "eukaryotes" else lineage[0]
            population[p, group] += 1
            best = min(
                (int(atlas["symbols"][i]["cat"][1:]) for items in s["features"].values() for i in items),
                default=4,
            )
            for k in range(best, 4):
                expected[p, k, group] += 1
        for part, cutoffs in atlas["volumes"].items():
            self.assertEqual(set(cutoffs), {"1", "2"} if part in ("ID", "OD") else {"2", "3"})
            for k, summary in cutoffs.items():
                by_group = summary["by_group"]
                self.assertEqual(set(by_group), groups)
                self.assertEqual(summary["species"], sum(expected[part, int(k), group] for group in groups))
                self.assertEqual(summary["total_species"], sum(population[part, group] for group in groups))
                for group, counts in by_group.items():
                    self.assertEqual(counts["species"], expected[part, int(k), group])
                    self.assertEqual(counts["total_species"], population[part, group])
                self.assertLessEqual(summary["measured_species"], summary["species"])
                for w in WIDTHS:
                    n, b = summary["counts"][str(w)]
                    self.assertEqual((n, b), tuple(map(sum, zip(*(g["counts"][str(w)] for g in by_group.values())))))
                    for g in by_group.values():
                        gn, gb = g["counts"][str(w)]
                        self.assertTrue(0 <= gn <= gb <= w * gn)
                    self.assertTrue(summary["species"] <= n <= b <= w * n)
                    self.assertTrue(all(x > 0 for x in summary["baseline"][str(w)]))
                    direct_n, direct_b = summary["measured"][str(w)]
                    self.assertTrue(summary["measured_species"] <= direct_n <= direct_b <= w * direct_n)
                    for i, y in enumerate((n, b)):
                        self.assertLessEqual(summary["measured"][str(w)][i], y)
                        self.assertLessEqual(y, cutoffs[max(cutoffs)]["counts"][str(w)][i])
