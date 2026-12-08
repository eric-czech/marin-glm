"""Read the alignment independently in forward target order, including reverse query windows."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_chain import Chain, Interval
from annotations.reference_paf import paf_chains


def row(strand="+"):
    return f"window\t12\t1\t10\t{strand}\tto\t40\t10\t20\t6\t12\t0\ttp:A:S\tcg:Z:1I3=1X2D1=1I2M1D"


class PafTests(unittest.TestCase):
    def test_base_coordinates_including_terminal_gaps(self):
        src, dst = {"from": 80}, {"to": 40}
        forward = {24: 10, 25: 11, 26: 12, 27: 13, 28: 16, 30: 17, 31: 18}
        for strand in ("+", "-"):
            lines = paf_chains([row(strand)], src, dst, {"window": ("from", 22, 34)})
            chain = Chain(lines, src, dst)
            bases = (
                forward if strand == "+" else {54 - q: t for q, t in forward.items()}
            )
            for q in range(22, 34):
                t = bases.get(q)
                expected = Interval("to", t, t + 1, strand) if t is not None else None
                self.assertEqual(chain._whole("from", q, q + 1).interval, expected)

    def test_bad_lengths_and_missing_geometry(self):
        s, t = {"window": 12}, {"to": 40}
        valid = row()
        for line in (
            valid.replace("cg:Z:", "cs:Z:"),
            valid + "\tcg:Z:3M",
            valid.replace("2D", "1D"),
            valid.replace("1I3=", "1S3="),
            valid.replace("12\t1", "13\t1", 1),
            valid.replace("40\t10", "41\t10", 1),
        ):
            with self.subTest(line=line), self.assertRaises(ValueError):
                list(paf_chains([line], s, t))
        with self.assertRaises(ValueError):
            list(paf_chains([valid], {"window": 30}, t, {"window": ("window", 20, 32)}))
