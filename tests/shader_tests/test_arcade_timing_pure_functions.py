"""GPU checks for the pure Arcade General timing functions in arcade-timing.inc.

Each expected value is a hand derivation stated in its test, a row of the board table, or a cell
of the preset boundary table in doc/JAMMA_TIMING.md. None is read back from the shader under test.
Composed tests feed one function's output into the next, so each stage is also exercised.
"""

import math
import os
import struct
import unittest
from fractions import Fraction
from pathlib import Path

from harness import presentation_filter
from harness import reference_math
from harness import vulkan_compute

# Texels in one runner row; record index is row * COLUMNS + column.
COLUMNS = 11
# Words per harness record: the operation code and 15 arguments.
RECORD_WORDS = 16
# Absolute tolerance for values that are exact in binary32, such as lines and clocks.
TOLERANCE = 1e-4
# Relative tolerance for rates and other large values.
RELATIVE = 1e-6
# Absolute tolerance for dots per line in the board table, which rounds its fps inputs.
DOTS_TOLERANCE = 0.1
NAN = float("nan")
INF = float("inf")

# Operation codes, numbered as in the harness.
OP = {
    "content_class": 1,
    "monitor_accepts": 2,
    "scan_interlaced": 3,
    "field_height": 4,
    "field_parity": 5,
    "active_lines": 6,
    "source_accepted": 7,
    "nominal_lines": 8,
    "line_rate": 9,
    "ref_hz": 10,
    "working_rate": 11,
    "output_rate": 12,
    "lines_per_field": 13,
    "pixel_aspect": 14,
    "dot_clock": 15,
    "dots_per_line": 16,
    "clock_factor": 17,
    "working_width": 18,
    "output_width": 19,
    "blanking": 20,
    "horizontal_sync": 21,
    "horizontal_back_porch": 22,
    "vertical_back_porch": 23,
    "field_samples": 24,
    "packed_width": 25,
    "field_fits": 26,
    "snap_lines": 27,
    "refine_timing": 28,
    "ceil_ratio": 29,
    "product_sign": 30,
}

# Reference clock of low content, 135 MHz / 22, in hertz.
REF_LOW = 135000000.0 / 22.0
# Working texture and native texture sizes, in texels, as in arcade-timing.inc.
WORKING = (2048, 1024)
NATIVE = (2048, 2048)

# Preset boundary table: (monitor, interlace allowed) for each arcade preset.
PRESETS = {
    "jamma-19": (0, True),
    "jamma-25": (0, True),
    "jamma-29": (0, True),
    "jamma-med": (1, True),
    "jamma-med-ponly": (1, False),
    "jamma-hi": (2, True),
    "jamma-hi-ponly": (2, False),
}
# Expected verdict per source height and preset, from the boundary table in doc/JAMMA_TIMING.md.
# "diag" is the diagnostic; otherwise the class, then p for progressive or i for interlaced.
BOUNDARY = {
    300: ("low p", "low p", "low p", "low p", "low p", "low p", "low p"),
    301: ("diag", "diag", "diag", "low p", "low p", "low p", "low p"),
    327: ("diag", "diag", "diag", "low p", "low p", "low p", "low p"),
    328: ("low i", "low i", "low i", "medium p", "medium p", "medium p", "medium p"),
    431: ("low i", "low i", "low i", "medium p", "medium p", "medium p", "medium p"),
    432: ("low i", "low i", "low i", "low i", "diag", "high p", "high p"),
    600: ("low i", "low i", "low i", "low i", "diag", "high p", "high p"),
    601: ("diag", "diag", "diag", "low i", "diag", "high p", "high p"),
    655: ("diag", "diag", "diag", "medium i", "diag", "high p", "high p"),
    656: ("diag", "diag", "diag", "medium i", "diag", "high p", "medium i"),
    863: ("diag", "diag", "diag", "diag", "diag", "high i", "high i"),
    864: ("diag", "diag", "diag", "diag", "diag", "high i", "high i"),
    1056: ("diag", "diag", "diag", "diag", "diag", "high i", "high i"),
    1057: ("diag", "diag", "diag", "diag", "diag", "diag", "diag"),
}
# Labels for the content classes, as used in BOUNDARY.
CLASS_NAMES = ("low", "medium", "high")

# Board table sources at 4:3: (name, width, height, fps, lines, dots, factor, clocks), from the
# table in doc/JAMMA_TIMING.md. The fps values match the visual baseline table where it gives them.
BOARD = (
    ("CPS1 384x224", 384, 224, 59.637405, 262.0, 504.875, 8, 4039),
    ("Neo Geo MVS 320x224", 320, 224, 59.185606, 264.0, 420.778, 9, 3787),
    ("TMNT 320x224", 320, 224, 59.185606, 264.0, 420.778, 9, 3787),
    ("Cave 68000 320x240", 320, 240, 57.551, 271.5, 392.750, 8, 3142),
    ("Irem M72 384x256", 384, 256, 55.018, 284.0, 457.143, 7, 3200),
    ("Toaplan 1 320x240", 320, 240, 55.162, 283.5, 392.400, 10, 3924),
    ("Midway T-unit 400x254", 400, 254, 54.707, 285.5, 476.250, 8, 3810),
    ("Pac-Man 288x224", 288, 224, 60.606, 258.0, 378.429, 7, 2649),
    ("Sega System 24 496x384", 496, 384, 57.524, 407.5, 590.500, 4, 2362),
    ("Atari System 2 512x384", 512, 384, 60.096154, 400.0, 609.500, 4, 2438),
    ("VGA 640x480", 640, 480, 59.940476, 521.5, 785.200, 5, 3926),
    ("SVGA 800x600", 800, 600, 60.316541, 624.0, 952.333, 3, 2857),
)


def _binary32(value):
    """Round a value to binary32, as the shader receives it.

    Parameters:
      - `value`: a Python float

    Returns: the nearest binary32 value, as a Python float
    """
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _exact_sign(value):
    """Return the sign of an exact rational number.

    Parameters:
      - `value`: a `fractions.Fraction`

    Returns: 1, -1 or 0
    """
    return (value > 0) - (value < 0)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanArcadeTimingPureFunctionTests(unittest.TestCase):
    """Check each Arcade General timing function against derived values."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, producer and pure timing harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = presentation_filter.compile_arcade_timing_pure_functions()

    def _evaluate(self, records):
        """Evaluate records through the harness and return one vec4 per record.

        Parameters:
          - `records`: sequences of (operation, argument, ...) floats, at most 15 arguments

        Returns: list of (x, y, z, w) tuples, one for each input record
        """
        rows = -(-len(records) // COLUMNS)
        padded = list(records) + [(0.0,)] * (rows * COLUMNS - len(records))
        words = []
        for record in padded:
            if len(record) > RECORD_WORDS:
                raise ValueError("record exceeds the harness word count")
            values = list(record) + [0.0] * (RECORD_WORDS - len(record))
            words.extend(reference_math.float_word(value) for value in values)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        return list(struct.iter_unpack("<4f", output))[:len(records)]

    def _assert_close(self, got, want, label):
        """Compare a value with an absolute tolerance.

        Parameters:
          - `got`: value from the shader
          - `want`: expected value
          - `label`: description included in failure messages

        Returns: none; fails the test on mismatch
        """
        self.assertTrue(math.isclose(got, want, rel_tol=0.0, abs_tol=TOLERANCE),
                        (label, got, want))

    def _assert_rel(self, got, want, label):
        """Compare a large value with a relative tolerance.

        Parameters:
          - `got`: value from the shader
          - `want`: expected value
          - `label`: description included in failure messages

        Returns: none; fails the test on mismatch
        """
        self.assertTrue(math.isclose(got, want, rel_tol=RELATIVE, abs_tol=RELATIVE),
                        (label, got, want))

    def test_content_class_detects_each_band(self):
        """Detected class is low below 328, medium to 431, high to 1056; out of range is -1."""
        heights = (240, 327, 328, 431, 432, 1056, 1057, 0)
        want = (0, 0, 1, 1, 2, 2, -1, -1)
        out = self._evaluate([(OP["content_class"], h, 0) for h in heights])
        for h, expected, texel in zip(heights, want, out):
            self.assertEqual(int(texel[0]), expected, ("class", h))

    def test_content_class_forced_modes(self):
        """TIMING_MODE 1 to 3 force low, medium and high; modes above 3 are rejected."""
        records = [(OP["content_class"], 600, 1), (OP["content_class"], 100, 2),
                   (OP["content_class"], 100, 3), (OP["content_class"], 100, 4),
                   (OP["content_class"], 100, -1)]
        want = (0, 1, 2, -1, -1)
        out = self._evaluate(records)
        for expected, texel in zip(want, out):
            self.assertEqual(int(texel[0]), expected)

    def test_monitor_accepts_class_and_sd_height(self):
        """A monitor shows its class and lower; the SD monitor also rejects fields above 300 lines."""
        cases = (
            # class, field height, monitor -> accepted
            ((0, 240, 0), True),
            ((0, 300, 0), True),
            ((0, 301, 0), False),
            ((1, 400, 0), False),
            ((1, 400, 1), True),
            ((2, 432, 1), False),
            ((2, 1056, 2), True),
            ((0, 240, 3), False),
            ((-1, 240, 2), False),
        )
        out = self._evaluate([(OP["monitor_accepts"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self.assertEqual(bool(texel[0]), want, args)

    def test_source_height_limits(self):
        """Source heights from above 0 to 1056 are accepted; NaN and infinity are rejected."""
        cases = ((1056, True), (1057, False), (0, False), (INF, False), (NAN, False), (1, True))
        out = self._evaluate([(OP["source_accepted"], h) for h, _ in cases])
        for (h, want), texel in zip(cases, out):
            self.assertEqual(bool(texel[0]), want, h)

    def test_scan_switches_at_each_monitor_point(self):
        """Interlacing starts at 328, 432 and 656 lines, only when allowed, only for monitors 0 to 2."""
        cases = (
            ((327, 0, True), False),
            ((328, 0, True), True),
            ((328, 0, False), False),
            ((431, 1, True), False),
            ((432, 1, True), True),
            ((655, 2, True), False),
            ((656, 2, True), True),
            ((600, 0, True), True),
            ((432, 3, True), False),
        )
        out = self._evaluate([(OP["scan_interlaced"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self.assertEqual(bool(texel[0]), want, args)

    def test_field_height_rounds_up_only_when_interlaced(self):
        """A field is ceil(H / 2) lines when interlaced and H lines when progressive."""
        cases = (((5, 1), 3.0), ((5, 0), 5.0), ((480, 1), 240.0), ((1056, 1), 528.0),
                 ((1057, 1), 529.0))
        out = self._evaluate([(OP["field_height"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want, args)

    def test_field_parity_alternates_with_frame_and_field_odd(self):
        """Parity is (frame + FIELD_ODD) mod 2 when interlaced and 0 when progressive."""
        cases = (
            # frame, FIELD_ODD, interlaced -> parity
            ((0, 0, 1), 0),
            ((1, 0, 1), 1),
            ((0, 1, 1), 1),
            ((1, 1, 1), 0),
            ((1, 0, 0), 0),
        )
        out = self._evaluate([(OP["field_parity"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self.assertEqual(int(texel[0]), want, args)

    def test_active_lines_for_odd_and_even_heights(self):
        """Odd height 5 gives 3 even-field lines and 2 odd-field lines; height 6 gives 3 and 3."""
        cases = (
            # source height, parity, interlaced -> active lines
            ((5, 0, 1), 3.0),
            ((5, 1, 1), 2.0),
            ((6, 0, 1), 3.0),
            ((6, 1, 1), 3.0),
            ((5, 0, 0), 5.0),
        )
        out = self._evaluate([(OP["active_lines"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want, args)

    def test_class_lookup_tables(self):
        """Nominal lines, line rate, reference clock and working rate by class; output rate by monitor."""
        records = []
        for content_class in range(3):
            records.append((OP["nominal_lines"], content_class))
            records.append((OP["line_rate"], content_class))
            records.append((OP["ref_hz"], content_class))
            records.append((OP["working_rate"], content_class))
        for monitor in range(3):
            records.append((OP["output_rate"], monitor))
        records.append((OP["nominal_lines"], 3))
        out = self._evaluate(records)
        lines = (262.0, 393.0, 524.0)
        rates = (15625.0, 23437.5, 31250.0)
        refs = (REF_LOW, REF_LOW * 2.25, REF_LOW * 4.0)
        working = (32e6, 48e6, 64e6)
        output = (16e6, 24e6, 32e6)
        for index in range(3):
            base = index * 4
            self._assert_close(out[base][0], lines[index], ("lines", index))
            self._assert_rel(out[base + 1][0], rates[index], ("rate", index))
            self._assert_rel(out[base + 2][0], refs[index], ("ref", index))
            self._assert_rel(out[base + 3][0], working[index], ("working", index))
        for monitor in range(3):
            self._assert_rel(out[12 + monitor][0], output[monitor], ("output", monitor))
        self.assertEqual(out[15][0], 0.0)

    def test_lines_per_field_minimum_and_half_lines(self):
        """Progressive counts are whole or half lines; the minimum 1.04 lines per active line applies."""
        cases = (
            # fps, class, field height, interlaced -> lines
            # 15625 / 59.637405 = 262.0 nominal lines.
            ((59.637405, 0, 224, 0), 262.0),
            # 15625 / 70 = 223.2 nominal; the minimum is ceil(1.04 * 240) = 250.
            ((70.0, 0, 240, 0), 250.0),
            # Interlaced minimum: ceil(1.04 * 240 - 0.5) + 0.5 = 250.5.
            ((70.0, 0, 240, 1), 250.5),
            # Interlaced nominal: floor(15625 / 60) + 0.5 = 260.5, above the minimum 250.5.
            ((60.0, 0, 240, 1), 260.5),
            # Toaplan: 15625 / 55.162 = 283.26; 2n rounds to 567, so 283.5 lines.
            ((55.162, 0, 240, 0), 283.5),
        )
        out = self._evaluate([(OP["lines_per_field"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want, args)

    def test_pixel_aspect_and_dot_clock_limit(self):
        """Dot clock is the larger of ref / pixel aspect and the 0.84 blanking limit."""
        out = self._evaluate([
            (OP["pixel_aspect"], 4.0 / 3.0, 384.0, 224.0),
            # Square pixels: ref is below the limit 384 * 15625 / 0.84 = 7142857.14 Hz.
            (OP["dot_clock"], 1.0, REF_LOW, 384.0, 15625.0),
            # Pixel aspect 0.5 doubles ref to 12272727.27 Hz, above the limit.
            (OP["dot_clock"], 0.5, REF_LOW, 384.0, 15625.0),
        ])
        self._assert_rel(out[0][0], 4.0 / 3.0 * 224.0 / 384.0, "pixel aspect")
        self._assert_rel(out[1][0], 384.0 * 15625.0 / 0.84, "limit branch")
        self._assert_rel(out[2][0], REF_LOW / 0.5, "reference branch")

    def test_dots_per_line(self):
        """Dots per line are the dot clock divided by the horizontal frequency, not rounded."""
        out = self._evaluate([(OP["dots_per_line"], 7142857.142857, 15625.0)])
        self._assert_close(out[0][0], 457.142857, "dots")

    def test_clock_factor_ties_and_bounds(self):
        """Exact candidates tie at zero error, so the smallest factor in range wins."""
        # Dot 8 MHz: factors 4 to 8 keep 32 to 64 MHz. Every 4 * 100 to 8 * 100 is exact.
        out = self._evaluate([(OP["clock_factor"], 32e6, 8e6, 100.0, 0)])
        self.assertEqual(int(out[0][0]), 4)
        self._assert_close(out[0][1], 400.0, "clocks")

    def test_clock_factor_half_line_even_count(self):
        """On half-line fields the clock count is even, and the nearest even count wins."""
        # Dot 8 MHz, dots 100.26, half lines. Candidate errors after the parity rule:
        # factor 4 -> 402 (0.0024), 5 -> 502 (0.0014), 6 -> 602 (0.00073), 7 -> 702 (0.00026),
        # 8 -> 802 (0.00010). Factor 8 wins with 802, even because the line count is a half.
        out = self._evaluate([(OP["clock_factor"], 32e6, 8e6, 100.26, 1)])
        self.assertEqual(int(out[0][0]), 8)
        self._assert_close(out[0][1], 802.0, "clocks")
        self.assertEqual(int(out[0][1]) % 2, 0)
        # Dot 30 MHz admits only factor 2 (60 MHz; factor 1 is below 32 MHz and factor 3 above 64 MHz).
        # Exact 400.5: the nearest whole count is 401, which is odd, so the even count 400 is used.
        # Exact 401.5: the nearest whole count is 402, already even.
        out = self._evaluate([(OP["clock_factor"], 32e6, 30e6, 200.25, 1),
                              (OP["clock_factor"], 32e6, 30e6, 200.75, 1)])
        self.assertEqual((int(out[0][0]), out[0][1]), (2, 400.0))
        self.assertEqual((int(out[1][0]), out[1][1]), (2, 402.0))

    def test_clock_factor_rejects_unreachable_rate(self):
        """A dot clock above twice the working rate has no factor; the result is 0 and 0 clocks."""
        out = self._evaluate([(OP["clock_factor"], 32e6, 100e6, 1000.0, 0)])
        self.assertEqual(int(out[0][0]), 0)
        self.assertEqual(out[0][1], 0.0)

    def test_snap_lines_rounding_and_minimum(self):
        """Half-line and whole-line grids round an estimate; the minimum is 250 progressive, 250.5 interlaced."""
        cases = (
            # estimate, field height, interlaced, whole lines -> lines
            # Progressive half grid: 2 * 333.2 + 0.5 = 666.9 floors to 666, so 333.0.
            ((333.2, 240.0, 0, 0), 333.0),
            # Progressive half grid: 2 * 333.4 + 0.5 = 667.3 floors to 667, so 333.5.
            ((333.4, 240.0, 0, 0), 333.5),
            # Minimum 1.04 * 240 = 249.6, rounded up to 250 for progressive fields.
            ((200.0, 240.0, 0, 0), 250.0),
            # Whole grid: 400.45 + 0.5 = 400.95 floors to 400; the half grid would give 400.5.
            ((400.45, 240.0, 0, 1), 400.0),
            # Whole grid: 400.55 + 0.5 = 401.05 floors to 401.
            ((400.55, 240.0, 0, 1), 401.0),
            # Whole grid minimum: 250.
            ((200.0, 240.0, 0, 1), 250.0),
            # Interlaced: floor(260.3) + 0.5 = 260.5, above the minimum ceil(249.1) + 0.5 = 250.5.
            ((260.3, 240.0, 1, 0), 260.5),
            # Interlaced ignores the whole-line flag.
            ((260.3, 240.0, 1, 1), 260.5),
            # Interlaced minimum: floor(200) + 0.5 = 200.5, raised to 250.5.
            ((200.0, 240.0, 1, 0), 250.5),
        )
        out = self._evaluate([(OP["snap_lines"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want, args)

    def test_refine_timing_even_clocks_half_and_whole(self):
        """Even clocks give half-line counts when the estimate needs one, and whole lines otherwise."""
        cases = (
            # dot, factor, clocks, fps, field height, interlaced; lines, pixel clock, h frequency.
            # Pixel 8 MHz, h = 8e6 / 400 = 20000 Hz, estimate 20000 / 60 = 333.33; the
            # half grid gives 333.5, above the minimum 250.
            ((8e6, 1, 400.0, 60.0, 240.0, 0), (333.5, 8e6, 20000.0)),
            # Factor 4 on dot 2 MHz gives the same pixel clock; estimate 400 is a whole line.
            ((2e6, 4, 400.0, 50.0, 240.0, 0), (400.0, 8e6, 20000.0)),
        )
        out = self._evaluate([(OP["refine_timing"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want[0], ("lines", args))
            self._assert_rel(texel[1], want[1], ("pixel", args))
            self._assert_rel(texel[2], want[2], ("h", args))
            self._assert_whole_clocks(texel[0], args[2], args)

    def test_refine_timing_odd_clocks_whole_line(self):
        """Odd clocks snap a progressive estimate to a whole line, on either side of a half line."""
        cases = (
            # Pixel 8029022.5 Hz / 401 = 20022.5 Hz; estimate 20022.5 / 50 = 400.45 is below the half
            # line, so 400. The half grid would give 400.5.
            ((8029022.5, 1, 401.0, 50.0, 240.0, 0), (400.0, 8029022.5, 20022.5)),
            # Pixel 8031027.5 Hz / 401 = 20027.5 Hz; estimate 400.55 is above the half line, so 401.
            ((8031027.5, 1, 401.0, 50.0, 240.0, 0), (401.0, 8031027.5, 20027.5)),
        )
        out = self._evaluate([(OP["refine_timing"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want[0], ("lines", args))
            self._assert_rel(texel[1], want[1], ("pixel", args))
            self._assert_rel(texel[2], want[2], ("h", args))
            self._assert_whole_clocks(texel[0], args[2], args)

    def test_refine_timing_minimum_binds_in_both_scans(self):
        """The minimum height limit sets the count when the estimate is below it, in each scan."""
        cases = (
            # Progressive, odd clocks: 5614000 / 401 = 14000 Hz; estimate 14000 / 70 = 200, below 250.
            ((5614000.0, 1, 401.0, 70.0, 240.0, 0), (250.0, 5614000.0, 14000.0)),
            # Interlaced, even clocks: 5600000 / 400 = 14000 Hz; estimate 200, below 250.5.
            ((5600000.0, 1, 400.0, 70.0, 240.0, 1), (250.5, 5600000.0, 14000.0)),
            # Interlaced, above the minimum: 6247200 / 400 = 15618 Hz; estimate 260.3, so 260.5.
            ((6247200.0, 1, 400.0, 60.0, 240.0, 1), (260.5, 6247200.0, 15618.0)),
        )
        out = self._evaluate([(OP["refine_timing"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[0], want[0], ("lines", args))
            self._assert_rel(texel[1], want[1], ("pixel", args))
            self._assert_rel(texel[2], want[2], ("h", args))
            self._assert_whole_clocks(texel[0], args[2], args)

    def test_refine_timing_rejects_zero_clocks_or_fps(self):
        """Clocks or fps not above 0 give zero lines, pixel clock and horizontal frequency."""
        out = self._evaluate([
            (OP["refine_timing"], 8e6, 1, 0.0, 60.0, 240.0, 0),
            (OP["refine_timing"], 8e6, 1, 400.0, 0.0, 240.0, 0),
        ])
        for texel in out:
            self.assertEqual((texel[0], texel[1], texel[2]), (0.0, 0.0, 0.0))

    def _assert_whole_clocks(self, lines, clocks, label):
        """Check that a field holds a whole number of clocks: lines times clocks is an integer.

        Parameters:
          - `lines`: lines per field from the shader
          - `clocks`: master clocks per line
          - `label`: description included in failure messages

        Returns: none; fails the test when the product is not a whole number
        """
        product = lines * clocks
        self.assertTrue(math.isclose(product, round(product), rel_tol=0.0, abs_tol=TOLERANCE),
                        (label, product))

    def test_product_sign_is_exact(self):
        """The sign of a * b - c * n is exact, including products that round to the same float."""
        cases = (
            (2.0, 3.0, 6.0, 1.0),
            (2.0, 3.0, 6.0, 0.99999994),
            (1.0000001, 3.0, 3.0, 1.0),
            (1.0000001, 3.0, 3.0000001, 1.0),
            (32e6, 960.5, 1e6, 30736.0),
            (32e6, 960.5, 1e6 + 0.0625, 30736.0),
            (32e6, 960.5, 1e6 - 0.0625, 30736.0),
        )
        out = self._evaluate([(OP["product_sign"], *case) for case in cases])
        for case, texel in zip(cases, out):
            a, b, c, n = (_binary32(v) for v in case)
            want = _exact_sign(Fraction(a) * Fraction(b) - Fraction(c) * Fraction(n))
            self.assertEqual(int(texel[0]), want, case)

    def test_ceil_ratio_is_exact_at_whole_and_near_whole_quotients(self):
        """ceil(a * b / c) matches exact rational arithmetic, including quotients on a whole number."""
        cases = (
            # Exact quotient 2097152: no extra sample.
            (64e6, 1024.0, 31250.0),
            # Quotient just above 2097152: one more sample.
            (64e6, 1024.0, 31249.99),
            # Exact quotient 30736, then just above and just below it.
            (32e6, 960.5, 1e6),
            (32e6, 960.5, 1e6 - 0.0625),
            (32e6, 960.5, 1e6 + 0.0625),
            (48e6, 224.5, 9.0e6 / 7.0),
            (48e6, 960.5, 1.0e4 / 3.0),
            (1.0, 1.0, 1.0),
        )
        out = self._evaluate([(OP["ceil_ratio"], *case) for case in cases])
        for case, texel in zip(cases, out):
            a, b, c = (_binary32(v) for v in case)
            want = math.ceil(Fraction(a) * Fraction(b) / Fraction(c))
            self.assertEqual(int(texel[0]), 1, case)
            self.assertEqual(int(texel[1]), want, case)

    def test_ceil_ratio_rejects_outside_its_domain(self):
        """A zero or fractional a, or a zero denominator, gives false and a result of 0."""
        out = self._evaluate([
            (OP["ceil_ratio"], 0.0, 1.0, 1.0),
            (OP["ceil_ratio"], 1.0, 1.0, 0.0),
            (OP["ceil_ratio"], 1.5, 1.0, 1.0),
        ])
        for texel in out:
            self.assertEqual((texel[0], texel[1]), (0.0, 0.0))

    def test_sample_widths(self):
        """Working width is the working rate per line; output width is the output rate per line."""
        out = self._evaluate([
            (OP["working_width"], 32e6, 15625.0),
            (OP["output_width"], 16e6, 15625.0),
            (OP["working_width"], 48e6, 23437.5),
            (OP["output_width"], 24e6, 23437.5),
        ])
        self._assert_close(out[0][0], 2048.0, "working low")
        self._assert_close(out[1][0], 1024.0, "output low")
        self._assert_close(out[2][0], 2048.0, "working medium")
        self._assert_close(out[3][0], 1024.0, "output medium")

    def test_blanking_sync_and_porches(self):
        """Sync and porches are rounded down; the sync takes the smaller of its two limits."""
        out = self._evaluate([
            # CPS1: 4039 - 384 * 8 = 967 blanking clocks.
            (OP["blanking"], 4039.0, 384.0, 8.0),
            # min(0.45 * 967 = 435.15, 0.0735 * 4039 = 296.87) -> 296.
            (OP["horizontal_sync"], 967.0, 4039.0),
            # floor(0.40 * 967 = 386.8) -> 386.
            (OP["horizontal_back_porch"], 967.0),
            # min(15, 0.6 * (262 - 224 - 3) = 21) -> 15.
            (OP["vertical_back_porch"], 262.0, 224.0),
            # min(0.45 * 100 = 45, 0.0735 * 2000 = 147) -> 45.
            (OP["horizontal_sync"], 100.0, 2000.0),
            # floor(0.40 * 100) = 40.
            (OP["horizontal_back_porch"], 100.0),
            # floor(0.6 * (262 - 240 - 3)) = floor(11.4) = 11.
            (OP["vertical_back_porch"], 262.0, 240.0),
        ])
        self._assert_close(out[0][0], 967.0, "blanking")
        self._assert_close(out[1][0], 296.0, "horizontal sync, line limit")
        self._assert_close(out[2][0], 386.0, "horizontal back porch")
        self._assert_close(out[3][0], 15.0, "vertical back porch, cap")
        self._assert_close(out[4][0], 45.0, "horizontal sync, blanking limit")
        self._assert_close(out[5][0], 40.0, "horizontal back porch, small")
        self._assert_close(out[6][0], 11.0, "vertical back porch, fraction")

    def test_field_samples_rounds_up(self):
        """A field holds ceil(width * lines) samples."""
        out = self._evaluate([
            # 2048 * 262 = 536576, exact.
            (OP["field_samples"], 2048.0, 262.0),
            # ceil(2.5 * 3) = ceil(7.5) = 8.
            (OP["field_samples"], 2.5, 3.0),
        ])
        self._assert_close(out[0][0], 536576.0, "whole")
        self._assert_close(out[1][0], 8.0, "rounded up")

    def test_packed_width_square_boundaries(self):
        """Packed width is the smallest power of two whose square holds the samples."""
        cases = (
            # samples -> packed width
            (1, 1), (2, 2), (16384, 128), (16385, 256),
            (2 ** 20, 1024), (2 ** 20 + 1, 2048),
            (2 ** 21, 2048), (2 ** 22, 2048), (2 ** 22 + 1, 4096),
            # 2^30 + 1 is not a binary32 value; 2^30 + 128 is the next one above 2^30 and needs no width.
            (2 ** 30, 32768), (2 ** 30 + 128, 0),
        )
        out = self._evaluate([(OP["packed_width"], samples) for samples, _ in cases])
        for (samples, want), texel in zip(cases, out):
            self.assertEqual(int(texel[0]), want, samples)

    def test_field_fits_texture_boundaries(self):
        """Working counts 2^20 to 2^21 fit 2048 x 1024; 2^21 + 1 does not. Native 2^22 fits 2048 x 2048."""
        cases = (
            # samples, texture width, texture height -> (fits, packed width, rows)
            ((2 ** 20, *WORKING), (1, 1024, 1024)),
            ((2 ** 20 + 1, *WORKING), (1, 2048, 513)),
            ((2 ** 21, *WORKING), (1, 2048, 1024)),
            ((2 ** 21 + 1, *WORKING), (0, 2048, 1025)),
            ((2 ** 22, *NATIVE), (1, 2048, 2048)),
            ((2 ** 22 + 1, *NATIVE), (0, 4096, 1025)),
            # 2^20 samples need a 1024 packed width, which a 512-wide texture cannot hold.
            ((2 ** 20, 512, 1024), (0, 1024, 1024)),
        )
        out = self._evaluate([(OP["field_fits"], *args) for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self.assertEqual(int(texel[0]), want[0], args)
            self.assertEqual(int(texel[1]), want[1], args)
            self.assertEqual(int(texel[2]), want[2], args)

    def test_row_boundary_in_field_fit(self):
        """With packed width 128, 80 rows hold 10240 samples and one more sample needs 81 rows."""
        out = self._evaluate([
            (OP["field_fits"], 10240, *WORKING),
            (OP["field_fits"], 10241, *WORKING),
        ])
        self.assertEqual(tuple(int(v) for v in out[0][:3]), (1, 128, 80))
        self.assertEqual(tuple(int(v) for v in out[1][:3]), (1, 128, 81))

    def test_boundary_table_cells(self):
        """Every cell of the preset boundary table gives its listed class, scan or rejection."""
        heights = sorted(BOUNDARY)
        cells = [(h, name) for h in heights for name in PRESETS]
        # Stage 1: source acceptance and scan for each cell.
        stage1 = []
        for h, name in cells:
            monitor, allowed = PRESETS[name]
            stage1.append((OP["source_accepted"], h))
            stage1.append((OP["scan_interlaced"], h, monitor, 1.0 if allowed else 0.0))
        out1 = self._evaluate(stage1)
        accepted = [bool(out1[2 * i][0]) for i in range(len(cells))]
        interlaced = [bool(out1[2 * i + 1][0]) for i in range(len(cells))]
        # Stage 2: field height for each cell.
        out2 = self._evaluate([(OP["field_height"], h, 1.0 if i else 0.0)
                               for (h, _), i in zip(cells, interlaced)])
        field = [texel[0] for texel in out2]
        # Stage 3: class and monitor acceptance of the field.
        out3 = self._evaluate([(OP["content_class"], f, 0) for f in field])
        classes = [int(texel[0]) for texel in out3]
        out4 = self._evaluate([
            (OP["monitor_accepts"], c, f, PRESETS[name][0])
            for (h, name), c, f in zip(cells, classes, field)])
        for index, ((h, name), texel) in enumerate(zip(cells, out4)):
            if not accepted[index] or not bool(texel[0]):
                got = "diag"
            else:
                scan = "i" if interlaced[index] else "p"
                got = f"{CLASS_NAMES[classes[index]]} {scan}"
            want = BOUNDARY[h][list(PRESETS).index(name)]
            self.assertEqual(got, want, (h, name))

    def test_board_table_sources(self):
        """The twelve board sources give the table's lines, clock factor and clocks per line."""
        count = len(BOARD)
        # Stage 1: class of each source, from its height at 4:3 (progressive).
        classes = [int(v[0]) for v in self._evaluate(
            [(OP["content_class"], row[2], 0) for row in BOARD])]
        # Stage 2: lines, reference clock, working rate and pixel aspect.
        stage2 = []
        for row, c in zip(BOARD, classes):
            _, width, height, fps = row[:4]
            stage2.append((OP["lines_per_field"], fps, c, height, 0))
            stage2.append((OP["ref_hz"], c))
            stage2.append((OP["working_rate"], c))
            stage2.append((OP["pixel_aspect"], 4.0 / 3.0, width, height))
        out2 = [texel[0] for texel in self._evaluate(stage2)]
        lines = [out2[4 * i] for i in range(count)]
        refs = [out2[4 * i + 1] for i in range(count)]
        working = [out2[4 * i + 2] for i in range(count)]
        pixel_aspect = [out2[4 * i + 3] for i in range(count)]
        # Stage 3: dot clock from the horizontal frequency lines * fps.
        hfreq = [lines[i] * BOARD[i][3] for i in range(count)]
        dot = [texel[0] for texel in self._evaluate([
            (OP["dot_clock"], pixel_aspect[i], refs[i], BOARD[i][1], hfreq[i])
            for i in range(count)])]
        # Stage 4: dots per line.
        dots = [texel[0] for texel in self._evaluate([
            (OP["dots_per_line"], dot[i], hfreq[i]) for i in range(count)])]
        # Stage 5: clock factor, with the half-line parity of the derived line count.
        factors = self._evaluate([
            (OP["clock_factor"], working[i], dot[i], dots[i],
             1.0 if (2.0 * lines[i]) % 2.0 == 1.0 else 0.0)
            for i in range(count)])
        for i, row in enumerate(BOARD):
            name, _, _, _, want_lines, want_dots, want_factor, want_clocks = row
            with self.subTest(source=name):
                self._assert_close(lines[i], want_lines, "lines")
                self.assertTrue(math.isclose(dots[i], want_dots, rel_tol=0.0,
                                             abs_tol=DOTS_TOLERANCE), (dots[i], want_dots))
                self.assertEqual(int(factors[i][0]), want_factor, "clock factor")
                self.assertEqual(factors[i][1], float(want_clocks), "clocks per line")
                # A half-line field holds a whole number of clocks: clocks * lines is whole.
                self.assertTrue(float(factors[i][1] * lines[i]).is_integer(), "clocks per field")


if __name__ == "__main__":
    unittest.main()
