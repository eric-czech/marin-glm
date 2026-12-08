"""Adjacent original edit operations can prove coordinate alternatives lost in plain chain files."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_chain import Chain, Interval, ReciprocalChain
from annotations.reference_paf import paf_chains, remap_chains


def reverse_dna(s):
    return s.translate(str.maketrans("ACGT", "TGCA"))[::-1]


class OrderedEditTests(unittest.TestCase):
    # D4 can slide left across the four matching CAAA bases. An I1 lies on its
    # right. A UCSC 1,4 gap does not say which of the two edits was first.
    src = "CAAACAAATGCTTAGCAACCGG"
    target = "CAAACAAACAAAGCTTAGCAACCGG"

    def paths(
        self,
        source,
        target,
        order,
        orientation,
        fmt,
        source_strand="+",
        names=("a", "b"),
    ):
        q, t = names
        src = {q: len(source)}
        dst = {t: len(target)}
        if fmt == "paf":
            ops = order if orientation == "+" else order[::-1]
            cigar = "".join(str(n) + k for n, k in ops)
            raw = f"{q}\t{len(source)}\t0\t{len(source)}\t{orientation}\t{t}\t{len(target)}\t0\t{len(target)}\t0\t0\t60\tcg:Z:{cigar}"
            return list(paf_chains([raw], src, dst))
        raw_ops = order if source_strand == "+" else order[::-1]
        gap = " ".join(k + str(n) for n, k in raw_ops)
        target_strand = "+" if orientation == source_strand else "-"
        line = f"{t}\tncbi\tmatch\t1\t{len(target)}\t.\t{target_strand}\t.\tTarget={q} 1 {len(source)} {source_strand};Gap={gap}"
        return list(remap_chains([line], src, dst))

    def test_real_operation_order_determines_whether_the_anchor_can_move(self):
        original = [(8, "M"), (4, "D"), (1, "I"), (13, "M")]
        switched = [(8, "M"), (1, "I"), (4, "D"), (13, "M")]
        src = {"a": len(self.src)}
        dst = {"b": len(self.target)}
        for orientation in ["+", "-"]:
            physical = self.target if orientation == "+" else reverse_dna(self.target)
            for fmt, ss in [("paf", "+"), ("gff", "+"), ("gff", "-")]:
                plain = None
                for ops, ambiguous in [(original, True), (switched, False)]:
                    lines = self.paths(self.src, physical, ops, orientation, fmt, ss)
                    masked = [l for l in lines if not l.startswith("#")]
                    if plain is None:
                        plain = masked
                    self.assertEqual(plain, masked)
                    c = Chain(lines, src, dst)
                    hit = c._junction_target("a", 5, 15).interval
                    if orientation == "+":
                        self.assertEqual(hit, Interval("b", 5, 18, "+"))
                    else:
                        self.assertEqual(
                            hit,
                            Interval("b", len(physical) - 18, len(physical) - 5, "-"),
                        )
                    sc = lambda n, s, e: self.src[s:e]
                    tc = lambda n, s, e, physical=physical: physical[s:e]
                    self.assertEqual(
                        c._repeat_conflict("a", 5, 15, hit, sc, tc), ambiguous
                    )
                    # Plain chains retain the ordinary coordinates. No edit order is inferred.
                    c0 = Chain(masked, src, dst)
                    self.assertFalse(c0._repeat_conflict("a", 5, 15, hit, sc, tc))
            # Verify the rejection also through the complete normal two-way API.
            rev = [(n, {"I": "D", "D": "I", "M": "M"}[k]) for n, k in original]
            if orientation == "-":
                rev.reverse()
            rr = self.paths(
                physical, self.src, rev, orientation, "paf", names=("b", "a")
            )
            pair = ReciprocalChain(
                Chain(
                    self.paths(self.src, physical, original, orientation, "paf"),
                    src,
                    dst,
                ),
                Chain(rr, dst, src),
            )
            result = pair.place(
                "a",
                5,
                15,
                "unknown",
                feature_id="intron",
                source_bases=sc,
                target_bases=tc,
            )
            self.assertEqual(
                result.reason, "multiple splice junction placements in a repeat"
            )

    def test_terminal_source_gap_can_place_a_previously_unaligned_base(self):
        src = {"a": 24}
        dst = {"b": 24, "c": 24}
        main = ["chain 1 a 24 + 0 24 b 24 + 0 24 1", "24"]
        for start, stop, ts, te, cigar in [
            (4, 12, 0, 5, "1D4I4M"),
            (8, 16, 0, 5, "4M4I1D"),
        ]:
            row = f"a\t24\t{start}\t{stop}\t+\tc\t24\t{ts}\t{te}\t4\t9\t9\tcg:Z:{cigar}"
            secondary = list(paf_chains([row], src, dst, first_id=2))
            chain = Chain(main + secondary, src, dst)
            hit = chain._junction_target("a", 4, 16).interval
            self.assertEqual(hit, Interval("b", 4, 16, "+"))
            read = lambda n, s, e: "A" * (e - s)
            self.assertTrue(chain._repeat_conflict("a", 4, 16, hit, read, read))
            self.assertFalse(
                Chain(
                    main + [l for l in secondary if not l.startswith("#")], src, dst
                )._repeat_conflict("a", 4, 16, hit, read, read)
            )

    def test_malformed_order_does_not_supply_an_alternate(self):
        rows = ["chain 1 a 10 + 0 10 b 11 + 0 11 3", "#gap-after 2D1I", "4 1 2", "5"]
        for change in [
            "#gap-after 1D1I",
            "#gap-after 0D2D1I",
            "#gap-after 2D1Q",
            "#gap-before 1I",
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                Chain([rows[0], change, *rows[2:]], {"a": 10}, {"b": 11})
