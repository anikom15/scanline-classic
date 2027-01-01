"""Check the FP32X working-to-output sampling for ratios 1, 4/3, 3/2 and 2.

The expected values come from exact rational arithmetic on the binary32 inputs, not from
the shader's own formula. The shader's floor and nearest indices must match exactly. Its
fraction must match within 2^-24, the tolerance the FP32X sampler documents.
"""

from fractions import Fraction
import math
import os
import random
import struct
import unittest

from harness import vulkan_compute

GPU = os.environ.get("SCANLINE_VULKAN_TESTS") == "1"
# Allowed ratios and unsupported ones, as (numerator, denominator).
RATIOS = ((1, 1), (4, 3), (3, 2), (2, 1))
UNSUPPORTED = ((5, 4), (1, 2), (4, 2))
# Output indices, from the start of a line to a long line.
INDICES = (0, 1, 2, 3, 5, 8, 9, 12, 100, 1023)
# Binary32-exact shifts in the supported domain [-1, 0].
SHIFTS = (0.0, -0.25, -0.5, -0.75, -1.0)
# Output field lengths: the minimum, a small field and a boundary-sized field.
LENGTHS = (1.0, 10.0, 1024.0)
# Shifts outside [-1, 0] are rejected, not mapped.
OUT_OF_DOMAIN = (0.25, 0.5, -1.25, -999.75)
WORDS = 11
INDEX_CAP = 2097151
LENGTH_CAP = 2097152


def binary32(value):
    """Round a Python float to binary32 and return it as a float.

    Parameters:
      - `value`: the number to round

    Returns: float holding the nearest binary32 value
    """
    return struct.unpack("<f", struct.pack("<f", value))[0]


def expected(index, shift, length, num, den):
    """Return (in_field, floor, fraction, nearest) computed with exact rationals.

    Parameters:
      - `index`: integer output index, line start plus output x
      - `shift`: binary32 offset in [-1, 0]
      - `length`: output field length
      - `num`, `den`: the ratio

    Returns: tuple (in_field, floor_index, fraction, nearest_index)
    """
    exact_shift = Fraction(shift)
    in_field = exact_shift >= -index and exact_shift < Fraction(length) - index
    if not in_field:
        return (False, None, None, None)
    position = (index + exact_shift) * Fraction(num, den)
    floor_index = math.floor(position)
    fraction = position - floor_index
    nearest = floor_index + (1 if fraction >= Fraction(1, 2) else 0)
    return (True, floor_index, float(fraction), nearest)


@unittest.skipUnless(GPU, "GPU test not requested")
class VulkanDisplayRatioPositionTests(unittest.TestCase):
    """Check the FP32X ratio sampler against independent rational arithmetic."""

    @classmethod
    def setUpClass(cls):
        """Compile the sampler wrapper once."""
        cls.shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "display-ratio-position.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])

    def run_cases(self, cases):
        """Dispatch cases and return one decoded tuple per case.

        Parameters:
          - `cases`: list of (line_start, output_x, shift, length, num, den)

        Returns: list of (supported, in_field, floor, fraction, nearest) tuples
        """
        values = []
        for line_start, output_x, shift, length, num, den in cases:
            values.extend(struct.unpack("<I", struct.pack("<f", float(v)))[0]
                          for v in (line_start, output_x, shift, length))
            values.extend((num, den, 0, 0, 0, 0, 0))
        data = struct.pack(f"<{len(values)}I", *values)
        output, _ = vulkan_compute.execute(self.shader, data, len(cases))
        words = struct.unpack(f"<{len(values)}I", output)
        result = []
        for case in range(len(cases)):
            base = case * WORDS
            result.append((
                bool(words[base + 6]), bool(words[base + 7]),
                struct.unpack("<i", struct.pack("<I", words[base + 8]))[0],
                struct.unpack("<f", struct.pack("<I", words[base + 9]))[0],
                struct.unpack("<f", struct.pack("<I", words[base + 10]))[0]))
        return result

    def assert_matches(self, case, want, have):
        """Compare one shader result with the exact expectation.

        Parameters:
          - `case`: the input tuple, for messages
          - `want`: expected (in_field, floor, fraction, nearest)
          - `have`: decoded shader result
        """
        self.assertTrue(have[0], case)
        self.assertEqual(have[1], want[0], case)
        if want[0]:
            self.assertEqual(have[2], want[1], case)
            self.assertAlmostEqual(have[3], want[2], delta=2.0 ** -24, msg=str(case))
            self.assertEqual(have[4], want[3], case)

    def test_every_ratio_matches_exact_rational_mapping(self):
        """Each ratio, index, shift and field length gives the exact mapping, or no field."""
        cases, wants = [], []
        for num, den in RATIOS:
            for index in INDICES:
                for shift in SHIFTS:
                    for length in LENGTHS:
                        cases.append((index, 0, shift, length, num, den))
                        wants.append(expected(index, shift, length, num, den))
        for case, want, have in zip(cases, wants, self.run_cases(cases)):
            with self.subTest(case=case):
                self.assert_matches(case, want, have)

    def test_random_binary32_shifts_match_exact_mapping(self):
        """Seeded random binary32 shifts in [-1, 0] and large indices match exactly."""
        rng = random.Random(20260101)
        cases, wants = [], []
        for _ in range(4000):
            num, den = rng.choice(RATIOS)
            index = rng.randrange(0, INDEX_CAP + 1)
            shift = binary32(-rng.random())
            length = float(rng.randrange(1, LENGTH_CAP + 1))
            cases.append((index, 0, shift, length, num, den))
            wants.append(expected(index, shift, length, num, den))
        for case, want, have in zip(cases, wants, self.run_cases(cases)):
            with self.subTest(case=case):
                self.assert_matches(case, want, have)

    def test_reported_tie_case_is_exact(self):
        """Index 2, ratio 4/3, shift -0.125000015: the exact position is 2.4999999, so nearest is 2."""
        shift = binary32(-0.1250000149011612)
        got = self.run_cases([(2, 0, shift, 10.0, 4, 3)])[0]
        self.assertEqual((got[2], got[4]), (2, 2))

    def test_out_of_domain_shifts_are_rejected(self):
        """Shifts outside [-1, 0] return no position, even when they would be in the field."""
        cases = [(1000, 0, shift, 1024.0, 4, 3) for shift in OUT_OF_DOMAIN]
        for case, got in zip(cases, self.run_cases(cases)):
            with self.subTest(shift=case[2]):
                self.assertFalse(got[0])

    def test_index_and_length_bounds(self):
        """The index is at most 2^21 - 1 and the field length at most 2^21, the working texture size."""
        rejected = self.run_cases([(INDEX_CAP + 1, 0, -1.0, 16777216.0, 1, 1),
                                   (INDEX_CAP, 1, 0.0, 10.0, 1, 1),
                                   (3, 0, 0.0, float(LENGTH_CAP) * 2, 1, 1)])
        self.assertEqual([row[0] for row in rejected], [False, False, False])
        got = self.run_cases([(INDEX_CAP, 0, -1.0, float(LENGTH_CAP), 2, 1)])[0]
        self.assertEqual((got[1], got[2], got[4]),
                         (True, 2 * (INDEX_CAP - 1), 2 * (INDEX_CAP - 1)))

    def test_line_start_and_output_x_are_one_index(self):
        """Splitting the index between line start and output x gives the same position."""
        cases = [(line, x, -0.25, 1024.0, 4, 3) for line, x in ((0, 9), (9, 0), (4, 5), (8, 1))]
        got = self.run_cases(cases)
        self.assertEqual({tuple(row) for row in got}, {got[0]})

    def test_ratio_two_matches_the_fixed_sampler(self):
        """At ratio 2 the new sampler gives the same floor and nearest index as the 2:1 mapping."""
        for index in INDICES:
            for shift in SHIFTS:
                with self.subTest(index=index, shift=shift):
                    want = expected(index, shift, 1024.0, 2, 1)
                    have = self.run_cases([(index, 0, shift, 1024.0, 2, 1)])[0]
                    self.assert_matches((index, shift), want, have)

    def test_unsupported_ratios_are_rejected(self):
        """Ratios outside the allowed set return no position."""
        for num, den in UNSUPPORTED:
            with self.subTest(ratio=(num, den)):
                self.assertFalse(self.run_cases([(3, 0, 0.0, 10.0, num, den)])[0][0])

    def test_field_boundaries(self):
        """A shift at -index is in the field; a field of length index has no samples at shift 0."""
        cases = [(1, 0, -1.0, 10.0, 4, 3), (1, 0, -0.75, 10.0, 4, 3),
                 (0, 0, -0.25, 10.0, 4, 3), (3, 0, 0.0, 3.0, 4, 3), (3, 0, 0.0, 4.0, 4, 3)]
        got = [row[1] for row in self.run_cases(cases)]
        self.assertEqual(got, [True, True, False, False, True])


@unittest.skipUnless(GPU, "GPU test not requested")
class VulkanDisplayRatioFromRatesTests(unittest.TestCase):
    """Check the rate-to-ratio reduction against hand-computed ratios."""

    @classmethod
    def setUpClass(cls):
        """Compile the rate wrapper once."""
        cls.shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "display-ratio-from-rates.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])

    def run_rates(self, pairs):
        """Dispatch (working_hz, output_hz) pairs and return (supported, num, den) per pair.

        Parameters:
          - `pairs`: list of (working_hz, output_hz) floats, rounded to binary32 first

        Returns: list of (supported, numerator, denominator) tuples
        """
        values = []
        for working, output in pairs:
            values.extend(struct.unpack("<I", struct.pack("<f", v))[0] for v in (working, output))
            values.extend((0, 0, 0))
        data = struct.pack(f"<{len(values)}I", *values)
        output, _ = vulkan_compute.execute(self.shader, data, len(pairs))
        words = struct.unpack(f"<{len(values)}I", output)
        return [(bool(words[i * 5 + 2]), words[i * 5 + 3], words[i * 5 + 4])
                for i in range(len(pairs))]

    def test_nominal_rates_give_the_board_ratios(self):
        """The nominal SD, medium and high rates give 2, 4/3, 3/2 and 1 in lowest terms."""
        cases = [((32e6, 16e6), (True, 2, 1)),
                 ((32e6, 24e6), (True, 4, 3)),
                 ((48e6, 24e6), (True, 2, 1)),
                 ((32e6, 32e6), (True, 1, 1)),
                 ((48e6, 32e6), (True, 3, 2)),
                 ((64e6, 32e6), (True, 2, 1))]
        got = self.run_rates([pair for pair, _ in cases])
        for (pair, want), have in zip(cases, got):
            with self.subTest(pair=pair):
                self.assertEqual(have, want)

    def test_effective_rate_within_tolerance_snaps_to_the_ratio(self):
        """An effective output rate 5e-6 high still gives 2, as catalog SD rates do."""
        got = self.run_rates([(32e6, 16e6 * (1.0 + 5e-6)), (32e6, 24e6 * (1.0 + 1e-6))])
        self.assertEqual(got, [(True, 2, 1), (True, 4, 3)])

    def test_rate_outside_tolerance_is_rejected(self):
        """A rate 2e-5 high is rejected, and so are ratios that match no allowed value."""
        pairs = [(32e6, 16e6 * (1.0 + 2e-5)),
                 (32e6, 13.5e6), (48e6, 16e6), (32e6, 12e6), (32e6, 20e6),
                 (16e6, 32e6), (32e6, 0.0), (0.0, 16e6),
                 (float("inf"), 16e6), (32e6, float("inf"))]
        for pair, have in zip(pairs, self.run_rates(pairs)):
            with self.subTest(pair=pair):
                self.assertEqual(have, (False, 0, 0))


if __name__ == "__main__":
    unittest.main()
