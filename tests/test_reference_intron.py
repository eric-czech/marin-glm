"""Adversarial fixtures for splice-junction placement across an internal indel."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from annotations.reference_chain import (
    Chain,
    Interval,
    ReciprocalChain,
    _repeat_allows_shift,
)

SOURCE = "TCCGATGACGAATCCTGATTTGACCTTGGACCGCTACTCAGGTTACGGGCTAACGA"
assert len(SOURCE) == 56
SOURCE_SIZES = {"a": 56}
TARGET_SIZES = {"b": 80, "c": 80}


def revcomp(seq):
    return seq.translate(str.maketrans("ACGT", "TGCA"))[::-1]


def mutate(seq, pos, base=None):
    return seq[:pos] + (base or ("A" if seq[pos] != "A" else "C")) + seq[pos + 1 :]


def reader(sequences, as_bytes=False):
    def read(name, start, end):
        seq = sequences[name]
        if not 0 <= start < end <= len(seq):
            raise AssertionError(f"out-of-bounds FASTA read {name}[{start}:{end}]")
        value = seq[start:end].lower()
        return value.encode("ascii") if as_bytes else value

    return read


class IntronFixture:
    """One substitution-free synthetic genome alignment with an internal gap."""

    def __init__(self, source_gap=3, target_gap=5, reverse=False):
        self.reverse = reverse
        self.source = SOURCE
        first, last = 17, 39 - source_gap
        # Both genomes have unrelated flanks and distinct sequence identifiers.
        aligned = SOURCE[:first] + "G" * target_gap + SOURCE[first + source_gap :]
        end = 9 + len(aligned)
        target_forward = "T" * 9 + aligned + "C" * (80 - end)
        self.target = revcomp(target_forward) if reverse else target_forward
        side = "-" if reverse else "+"
        self.forward_rows = [
            f"chain 10 a 56 + 0 56 b 80 {side} 9 {end} 1",
            f"{first} {source_gap} {target_gap}",
            str(last),
        ]
        if reverse:
            self.reverse_rows = [
                f"chain 10 b 80 + {80 - end} 71 a 56 - 0 56 1",
                f"{last} {target_gap} {source_gap}",
                str(first),
            ]
        else:
            self.reverse_rows = [
                f"chain 10 b 80 + 9 {end} a 56 + 0 56 1",
                f"{first} {target_gap} {source_gap}",
                str(last),
            ]

    def pair(self):
        return ReciprocalChain(
            Chain(self.forward_rows, SOURCE_SIZES, TARGET_SIZES),
            Chain(self.reverse_rows, TARGET_SIZES, SOURCE_SIZES),
        )

    def place(self, start=8, end=31, strand="+", feature="intron"):
        return self.pair().place(
            "a",
            start,
            end,
            strand,
            feature_id=feature,
            source_bases=reader({"a": self.source}),
            target_bases=reader({"b": self.target, "c": "A" * 80}, as_bytes=True),
        )


class ReferenceIntronTests(unittest.TestCase):
    def test_indels_in_both_orientations_and_feature_strands(self):
        # Coordinates are 0-based and half-open on both forward reference strings.
        for sg, tg, rhs in [(3, 0, 37), (0, 5, 45), (3, 5, 42), (4, 4, 40)]:
            for reverse in (False, True):
                case = IntronFixture(sg, tg, reverse)
                for strand in ("+", "-", "unknown"):
                    with self.subTest(
                        source_gap=sg, target_gap=tg, reverse=reverse, strand=strand
                    ):
                        start, end = (80 - rhs, 63) if reverse else (17, rhs)
                        mapped_strand = (
                            {"+": "-", "-": "+", "unknown": "unknown"}[strand]
                            if reverse
                            else strand
                        )
                        self.assertEqual(
                            case.place(strand=strand).interval,
                            Interval("b", start, end, mapped_strand),
                        )
        # These are not canonical GT–AG motifs.
        self.assertNotEqual((SOURCE[8:10], SOURCE[29:31]), ("GT", "AG"))

    def test_only_introns_gain_a_gapped_placement(self):
        case = IntronFixture()
        for feature in (
            None,
            "cds",
            "5utr",
            "3utr",
            "trna",
            "lncrna",
            "enhancer",
            "promoter",
        ):
            with self.subTest(feature=feature):
                self.assertIsNone(case.place(feature=feature).interval)
        self.assertEqual(case.place().interval, Interval("b", 17, 42, "+"))

    def test_existing_exact_placement_needs_no_fasta(self):
        def unexpected(*args):
            self.fail(f"strict, gap-free placement requested DNA: {args}")

        case = IntronFixture()
        self.assertEqual(
            case.pair()
            .place(
                "a",
                0,
                9,
                "+",
                feature_id="intron",
                source_bases=unexpected,
                target_bases=unexpected,
            )
            .interval,
            Interval("b", 9, 18, "+"),
        )

    def test_all_eight_exon_and_intron_bases_are_checked_on_both_strands(self):
        # The positive alignment maps [8,31) to [17,42). Each junction
        # spans two exon bases and two intron bases. Reverse b[i] is b'[79-i].
        for reverse in (False, True):
            for i in [15, 16, 17, 18, 40, 41, 42, 43]:
                case = IntronFixture(reverse=reverse)
                pos = 79 - i if reverse else i
                case.target = mutate(case.target, pos)
                with self.subTest(target_position=pos, reverse=reverse):
                    self.assertIsNone(case.place().interval)
            # The next flanking exon base and an interior substitution are irrelevant.
            case = IntronFixture(reverse=reverse)
            for i in [14, 19, 39, 44]:
                case.target = mutate(case.target, 79 - i if reverse else i)
            self.assertEqual(
                case.place().interval,
                Interval("b", 38, 63, "-") if reverse else Interval("b", 17, 42, "+"),
            )

    def test_ambiguity_anywhere_in_either_intron_disqualifies_rescue(self):
        # The first two positions sit inside unaligned source and target gaps.
        for which, pos in [
            ("source", 18),
            ("target", 28),
            ("source", 27),
            ("target", 36),
        ]:
            for unknown in ("N", "R"):
                case = IntronFixture()
                setattr(case, which, mutate(getattr(case, which), pos, unknown))
                with self.subTest(genome=which, pos=pos, base=unknown):
                    self.assertIsNone(case.place().interval)
        for src, tgt in [(6, 15), (8, 17), (29, 40), (32, 43)]:
            case = IntronFixture()
            case.source = mutate(case.source, src, "N")
            case.target = mutate(case.target, tgt, "N")
            with self.subTest(identical_unknown=(src, tgt)):
                self.assertIsNone(case.place().interval)

    def test_contig_ends_and_minimum_junction_spacing(self):
        for start, end in [(0, 31), (1, 31), (8, 55), (8, 56)]:
            with self.subTest(start=start, end=end):
                self.assertIsNone(IntronFixture().place(start, end).interval)
        # A destination insertion exactly between the two splice dinucleotides.
        case = IntronFixture(0, 5)
        # Both ends of the insertion differ from the adjacent source base.
        case.target = case.target[:26] + "CCCCC" + case.target[31:]
        self.assertEqual(case.place(15, 19).interval, Interval("b", 24, 33, "+"))
        # Here the added bases interrupt the left splice junction itself.
        case = IntronFixture(0, 5)
        case.source = "A" * 56
        case.target = "A" * 80
        self.assertIsNone(case.place(16, 19).interval)

    def test_each_endpoint_must_be_unique_even_if_the_full_alternative_is_absent(self):
        for rows in [
            ["chain 1 a 56 + 6 7 c 80 + 12 13 7", "1"],  # different chromosome
            ["chain 1 a 56 + 6 7 b 80 + 16 17 7", "1"],  # adjacent locus
            [
                "chain 1 a 56 + 6 7 b 80 - 64 65 7",
                "1",
            ],  # same locus, opposite orientation
        ]:
            with self.subTest(alternative=rows):
                case = IntronFixture()
                case.forward_rows += rows
                self.assertIsNone(case.place().interval)
        case = IntronFixture()
        case.reverse_rows += ["chain 1 b 80 + 43 44 a 56 + 41 42 7", "1"]
        self.assertIsNone(case.place().interval)

    def test_repeated_chains_for_the_same_placement_are_harmless(self):
        case = IntronFixture()
        case.forward_rows += [case.forward_rows[0][:-1] + "5", *case.forward_rows[1:]]
        case.reverse_rows += [case.reverse_rows[0][:-1] + "6", *case.reverse_rows[1:]]
        # This duplicate covers a single boundary base, so finding a common
        # chain cannot depend on whichever identical hit is seen last.
        case.forward_rows += ["chain 1 a 56 + 6 7 b 80 + 15 16 7", "1"]
        self.assertEqual(case.place().interval, Interval("b", 17, 42, "+"))

    def test_matching_junctions_on_different_chains_do_not_form_an_intron(self):
        # Every endpoint is unique, and every physical sequence agrees. The
        # two individual chain records give no path through the full intron.
        for direction in ("forward_rows", "reverse_rows"):
            case = IntronFixture()
            if direction == "forward_rows":
                case.forward_rows = [
                    "chain 9 a 56 + 0 17 b 80 + 9 26 2",
                    "17",
                    "chain 8 a 56 + 20 56 b 80 + 31 67 3",
                    "36",
                ]
            else:
                case.reverse_rows = [
                    "chain 9 b 80 + 9 26 a 56 + 0 17 2",
                    "17",
                    "chain 8 b 80 + 31 67 a 56 + 20 56 3",
                    "36",
                ]
            with self.subTest(direction=direction):
                self.assertIsNone(case.place().interval)

    def test_unique_reverse_path_must_return_the_exact_source_bases(self):
        case = IntronFixture()
        # Every reverse anchor lands one source base to the right. All anchors
        # still lie on one chain with the expected relative spacing.
        case.reverse_rows = ["chain 9 b 80 + 15 44 a 56 + 7 34 2", "11 5 3", "13"]
        case.source = "A" * 56
        case.target = "A" * 80
        self.assertIsNone(case.place().interval)

    def test_no_rescue_after_multiple_whole_placements(self):
        case = IntronFixture(0, 5)
        case.forward_rows += ["chain 9 a 56 + 8 31 c 80 + 0 23 8", "23"]
        self.assertIsNone(case.place().interval)

    def test_readers_must_return_dna_not_truncated_or_corrupt_binary_text(self):
        case = IntronFixture()
        for char in (b"!", b"\x00", b"\n"):
            clean = reader({"b": case.target}, as_bytes=True)

            def corrupted(name, start, end, clean=clean, char=char):
                bases = clean(name, start, end)
                return (
                    bases[: 28 - start] + char + bases[29 - start :]
                    if start <= 28 < end
                    else bases
                )

            with self.subTest(non_dna=char), self.assertRaises(ValueError):
                case.pair().place(
                    "a",
                    8,
                    31,
                    "+",
                    feature_id="intron",
                    source_bases=reader({"a": case.source}),
                    target_bases=corrupted,
                )

    def test_identical_repeat_allows_two_complete_intron_coordinates(self):
        source = "CCAAAAAAGCTTACGTAACCGGTA"
        target = "CCAAAAAAAGCTTACGTAACCGGTA"
        n, m = len(source), len(target)
        for reverse in (False, True):
            ss, tt = {"a": n}, {"b": m}
            strand = "-" if reverse else "+"
            # The stated gap at position 7 is internal to the intron. An
            # equally scoring trace puts it at 2, changing the intron start.
            fw = Chain(
                [f"chain 1 a {n} + 0 {n} b {m} {strand} 0 {m} 1", "7 0 1", str(n - 7)],
                ss,
                tt,
            )
            left = n - 7 if reverse else 7
            rv = Chain(
                [
                    f"chain 1 b {m} + 0 {m} a {n} {strand} 0 {n} 1",
                    f"{left} 1 0",
                    str(n - left),
                ],
                tt,
                ss,
            )
            for inserted, ambiguous in (("A", True), ("C", False)):
                dest = target[:7] + inserted + target[8:]
                got = ReciprocalChain(fw, rv).place(
                    "a",
                    4,
                    15,
                    "+",
                    feature_id="intron",
                    source_bases=reader({"a": source}),
                    target_bases=reader({"b": revcomp(dest) if reverse else dest}),
                )
                with self.subTest(reverse=reverse, inserted=inserted):
                    if ambiguous:
                        self.assertIn(
                            "multiple splice junction placements in a repeat",
                            got.reason,
                        )
                        self.assertIsNone(got.interval)
                    else:
                        self.assertEqual(
                            got.interval,
                            Interval("b", m - 16, m - 4, "-")
                            if reverse
                            else Interval("b", 4, 16, "+"),
                        )

    def test_sliding_a_gap_preserves_an_existing_substitution(self):
        # Query TTA aligns equally to both ATA copies. The third base still
        # has two exact-matching target coordinates, even with the T/A mismatch.
        query, target = b"GGTTAC", b"GGATAGGATAC"

        def get(seq):
            return lambda a, b: seq[a:b]

        self.assertTrue(_repeat_allows_shift(get(query), get(target), 2, 2, 0, 5, 3))
        self.assertFalse(
            _repeat_allows_shift(get(query), get(b"GGATAGGAAAC"), 2, 2, 0, 5, 3)
        )

    def test_equivalent_unaligned_base_alone_is_not_a_second_coordinate(self):
        # An extra source A can be placed on either of two adjacent As.
        # Neither alternative maps either A to two different target positions.
        chain = Chain(
            ["chain 1 a 16 + 0 16 b 15 + 0 15 1", "6 1 0", "9"], {"a": 16}, {"b": 15}
        )
        source = "CGTACAACAGTTGCTC"
        target = source[:6] + source[7:]
        self.assertEqual(target, source[:5] + source[6:])
        hit = Interval("b", 4, 12, "+")
        self.assertFalse(
            chain._repeat_conflict(
                "a", 4, 13, hit, reader({"a": source}), reader({"b": target})
            )
        )

    def test_internal_reads_cover_every_base_across_chunk_boundaries(self):
        f = Chain(
            ["chain 1 a 66000 + 0 66000 b 66001 + 0 66001 1", "12 0 1", "65988"],
            {"a": 66000},
            {"b": 66001},
        )
        r = Chain(
            ["chain 1 b 66001 + 0 66001 a 66000 + 0 66000 2", "12 1 0", "65988"],
            {"b": 66001},
            {"a": 66000},
        )
        pair = ReciprocalChain(f, r)
        src = reader({"a": "A" * 66000})
        target = "A" * 12 + "C" + "A" * (66000 - 12)
        for n in (None, 65541, 65542, 65543, 65994):
            with self.subTest(unknown_position=n):
                hit = pair.place(
                    "a",
                    4,
                    65996,
                    "-",
                    feature_id="intron",
                    source_bases=src,
                    target_bases=reader(
                        {"b": target if n is None else mutate(target, n, "N")}
                    ),
                )
                self.assertEqual(
                    hit.interval, Interval("b", 4, 65997, "-") if n is None else None
                )

    def test_short_fasta_read_cannot_count_as_a_satisfied_junction(self):
        case = IntronFixture()
        for side in ("source", "target"):
            src = reader({"a": case.source})
            dst = reader({"b": case.target})
            if side == "source":
                src = lambda name, start, end: "A" * (end - start - 1)
            else:
                dst = lambda name, start, end: b"A" * (end - start - 1)
            with self.subTest(side=side), self.assertRaises((ValueError, TypeError)):
                case.pair().place(
                    "a",
                    8,
                    31,
                    "+",
                    feature_id="intron",
                    source_bases=src,
                    target_bases=dst,
                )


if __name__ == "__main__":
    unittest.main()
