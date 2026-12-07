import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_chain import Chain, Interval, ReciprocalChain, atomic_output


class ReferenceChainTests(unittest.TestCase):
    def setUp(self):
        self.a = {"a": 20, "unaligned": 10}
        self.b = {"b": 30, "c": 30}

    def forward(self, *rows):
        return Chain(rows, self.a, self.b)

    def reverse(self, *rows):
        return Chain(rows, self.b, self.a)

    def test_reverse_boundaries_and_unknown_strand(self):
        # Input [1,5) maps to b[24,28), input [7,12) to b[17,22).
        f = self.forward("chain 10 a 20 + 1 12 b 30 - 2 13 1", "4 2 2", "5")
        r = self.reverse("chain 10 b 30 + 17 28 a 20 - 8 19 2", "5 2 2", "4")
        pair = ReciprocalChain(f, r)
        for x, y in ((1, 28), (4, 25), (7, 22), (11, 18)):
            for have, want in (("+", "-"), ("-", "+"), ("unknown", "unknown")):
                self.assertEqual(
                    pair.place("a", x, x + 1, have).interval,
                    Interval("b", y - 1, y, want),
                )
        self.assertEqual(pair.place("a", 4, 8, "+").reason, "partial source interval")
        self.assertEqual(pair.place("a", 5, 7, "+").reason, "no aligned bases")
        self.assertEqual(pair.place("unaligned", 0, 1, "+").reason, "no aligned bases")

    def test_whole_interval_competitors_and_roundtrip(self):
        r = self.reverse("chain 1 b 30 + 0 10 a 20 + 0 10 1", "10")
        base = ["chain 1 a 20 + 0 10 b 30 + 0 10 1", "10"]
        alternate = ["chain 1 a 20 + 0 10 c 30 + 0 10 2", "10"]
        self.assertEqual(
            ReciprocalChain(self.forward(*base, *alternate), r)
            .place("a", 0, 10, "+")
            .reason,
            "multiple whole placements",
        )
        identical = ["chain 1 a 20 + 0 10 b 30 + 0 10 2", "10"]
        self.assertEqual(
            ReciprocalChain(self.forward(*base, *identical), r)
            .place("a", 0, 10, "+")
            .interval,
            Interval("b", 0, 10, "+"),
        )
        insertion = self.forward("chain 1 a 20 + 0 10 b 30 + 0 12 1", "5 0 2", "5")
        self.assertEqual(
            ReciprocalChain(insertion, r).place("a", 2, 9, "+").reason,
            "insertion on destination",
        )
        competing_reverse = self.reverse(
            "chain 1 b 30 + 0 10 a 20 + 0 10 1",
            "10",
            "chain 1 b 30 + 0 10 a 20 + 10 20 2",
            "10",
        )
        self.assertEqual(
            ReciprocalChain(self.forward(*base), competing_reverse)
            .place("a", 9, 10, "+")
            .reason,
            "reverse: multiple whole placements",
        )
        wrong_strand = self.reverse("chain 1 b 30 + 0 10 a 20 - 10 20 1", "10")
        self.assertEqual(
            ReciprocalChain(self.forward(*base), wrong_strand)
            .place("a", 0, 10, "+")
            .reason,
            "reciprocal coordinates or orientation differ",
        )

    def test_coordinate_and_parser_failures(self):
        h = "chain 50 a 20 + 0 10 b 30 + 0 10 1"
        bad = [
            [],
            ["5"],
            [h],
            [h, "10 0 0"],
            [h, "10", "10"],
            [h, "5"],
            [h, "0"],
            [h, "5 2"],
            [h, "5 -1 0", "5"],
            [h, "2 0 0", "", "8"],
            [h, "5 0 0", h, "10"],
            [h, "10", h, "10"],
            [h.replace("a 20", "a 21"), "10"],
            [h.replace("b 30", "b 31"), "10"],
            [h.replace("a 20 +", "a 20 -"), "10"],
            [h.replace("b 30 +", "b 30 ?"), "10"],
            [h.replace("0 10 b", "-1 9 b"), "10"],
        ]
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.forward(*rows)
        f = self.forward(h, "10")
        r = self.reverse("chain 1 b 30 + 0 10 a 20 + 0 10 7", "10")
        pair = ReciprocalChain(f, r)
        for name, a, b, s in [
            ("a", 0, 0, "+"),
            ("a", 20, 21, "+"),
            ("a", -1, 0, "-"),
            ("wrong", 0, 1, "unknown"),
            ("a", 0, 1, "."),
            ("a", True, 2, "+"),
        ]:
            with self.subTest(row=(name, a, b, s)), self.assertRaises(ValueError):
                pair.place(name, a, b, s)
        other = Chain(["chain 1 b 30 + 0 10 a 21 + 0 10 7", "10"], self.b, {"a": 21})
        with self.assertRaises(ValueError):
            ReciprocalChain(f, other)

    def test_failure_preserves_previous_output(self):
        with TemporaryDirectory() as d:
            output = Path(d) / "release"
            output.write_bytes(b"complete")
            with self.assertRaises(ValueError), atomic_output(output) as work:
                work.write_bytes(b"incomplete")
                self.forward("chain 1 a 20 + 0 10 b 30 + 0 10 7", "5")
            self.assertEqual(output.read_bytes(), b"complete")
            self.assertEqual(list(Path(d).iterdir()), [output])
            with atomic_output(output) as work:
                work.write_bytes(b"new complete")
            self.assertEqual(output.read_bytes(), b"new complete")


if __name__ == "__main__":
    unittest.main()
