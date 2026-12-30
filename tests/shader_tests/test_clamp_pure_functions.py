"""GPU checks for the pure clamp window, limiter and amplifier helpers.

Each expected value is derived by hand in a comment or evaluated by an independent
Python implementation of the documented formula. None is read back from the shader.
"""

import math
import os
import struct
import unittest
from pathlib import Path

from harness import presentation_filter
from harness import vulkan_compute

# Texels in one runner row; record index is row * COLUMNS + column.
COLUMNS = 11
# Words per harness record: the operation code and 15 arguments.
RECORD_WORDS = 16
# Absolute tolerance for comparing shader output with expected values.
TOLERANCE = 1e-5
# Mask that gives 32-bit unsigned wraparound in the reference hash.
MASK = 0xFFFFFFFF
# Expected value for an unmappable window; compared with isnan.
NAN = float("nan")

# Operation code: clamp_walk.
WALK = 1
# Operation code: clamp_active_left.
ACTIVE_LEFT = 2
# Operation code: clamp_in_vertical_sync.
VERTICAL_SYNC = 3
# Operation code: clamp_horizontal_window.
HORIZONTAL_WINDOW = 4
# Operation code: clamp_sample_window.
SAMPLE_WINDOW = 5
# Operation code: clamp_choose_sample.
CHOOSE_SAMPLE = 6
# Operation code: clamp_sample_taps.
SAMPLE_TAPS = 7
# Operation code: limit_yc from limiter-yc.slang.
LIMIT_YC = 8
# Operation code: apply_display_yc_amp from display-yc-sharpen-amp.slang.
AMPLIFY = 9


def _float_word(value):
    """Return the binary32 bit pattern of a value.

    Parameters:
      - `value`: number to encode

    Returns: unsigned 32-bit integer with the binary32 encoding of `value`
    """
    return struct.unpack("<I", struct.pack("<f", value))[0]


def _hash_u32(x):
    """Reference integer hash from shaders/include/random.inc.

    Parameters:
      - `x`: unsigned 32-bit input

    Returns: unsigned 32-bit hash
    """
    x ^= x >> 17
    x = (x * 0xED5AD4BB) & MASK
    x ^= x >> 11
    x = (x * 0xAC4C1B51) & MASK
    x ^= x >> 15
    x = (x * 0x31848BAB) & MASK
    x ^= x >> 14
    return x


def _hash_float(x, y):
    """Reference hash_float(uvec2(x, y)) from shaders/include/random.inc.

    Parameters:
      - `x`, `y`: unsigned 32-bit coordinates

    Returns: value in [0, 1]
    """
    return _hash_u32(((x * 0x9E3779B9) & MASK) ^ y) * (1.0 / 4294967295.0)


def _reference_walk(frame, stream):
    """Independent evaluation of clamp_walk from its documented weighting.

    Parameters:
      - `frame`: frame counter
      - `stream`: stream salt

    Returns: weighted average of the last eight hashes, capped at 0.999999
    """
    total = 0.0
    weighted = 0.0
    weight = 1.0
    for i in range(8):
        tick = frame - i if frame >= i else 0
        weighted += weight * _hash_float(tick, stream)
        total += weight
        weight *= 0.75
    return min(weighted / total, 0.999999)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampPureFunctionTests(unittest.TestCase):
    """Check each pure clamp, limiter and amplifier helper against derived values."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, producer and pure-function harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = presentation_filter.compile_clamp_pure_functions()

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
            words.extend(_float_word(value) for value in values)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        return list(struct.iter_unpack("<4f", output))[:len(records)]

    def _assert_close(self, got, want, label):
        """Compare each listed channel with the absolute tolerance, treating NaN as equal.

        Parameters:
          - `got`: output channels from the shader
          - `want`: expected channels; NaN means the output must also be NaN
          - `label`: description included in failure messages

        Returns: none; fails the test on the first mismatching channel
        """
        for index, (actual, expected) in enumerate(zip(got, want)):
            if math.isnan(expected):
                self.assertTrue(math.isnan(actual), (label, index, got, want))
            else:
                self.assertTrue(math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE),
                                (label, index, got, want))

    def test_walk_with_frame_zero_equals_the_stream_hash(self):
        """At frame zero every tap reads tick zero, so the walk equals that hash."""
        streams = (0, 1, 7, 12345)
        out = self._evaluate([(WALK, 0.0, float(s)) for s in streams])
        for stream, texel in zip(streams, out):
            self._assert_close((texel[0],), (_hash_float(0, stream),), ("frame zero", stream))

    def test_walk_matches_the_weighted_history(self):
        """Frames 1 and 100 match the independent eight-frame weighted average."""
        cases = ((1, 3), (100, 9), (5, 0))
        out = self._evaluate([(WALK, float(f), float(s)) for f, s in cases])
        for (frame, stream), texel in zip(cases, out):
            self._assert_close((texel[0],), (_reference_walk(frame, stream),),
                               ("history", frame, stream))
            self.assertTrue(0.0 <= texel[0] <= 0.999999, ("range", frame, stream))

    def test_active_left_adds_phase_and_line_width_offsets(self):
        """Mode 0 adds (line * multiplier) mod divisor; tracking adds the line width minus base.

        Line widths with exception span (0, 0) and pattern odd 2, even 1: line 0 is
        2 clocks wide and line 1 is 1 clock wide, so with base width 1 the offsets
        are +1 and +0.
        """
        # Fields after the operation: active_left, tracks, base, line, mode,
        # phase.x, phase.y, pattern (4 values), exception x, exception y.
        records = [
            (ACTIVE_LEFT, 10.0, 0.0, 1.0, 4.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, 0.0),
            (ACTIVE_LEFT, 10.0, 0.0, 1.0, 5.0, 0.0, 4.0, 3.0, 0.0, 0.0, 0.0, 0.0, -1.0, 0.0),
            (ACTIVE_LEFT, 10.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 2.0, 1.0, 1.0, 0.0, 0.0, 0.0),
            (ACTIVE_LEFT, 10.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 2.0, 1.0, 1.0, 0.0, 0.0, 0.0),
            (ACTIVE_LEFT, 10.0, 1.0, 1.0, 7.0, 1.0, 0.0, 0.0, 4.0, 4.0, 4.0, 4.0, -1.0, 0.0),
        ]
        expected = (10.0, 13.0, 11.0, 10.0, 10.0)
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close((out[index][0],), (want,), ("active left", index))

    def test_vertical_sync_membership(self):
        """Mode 0 counts only lines outside the active picture; other modes use the sync count."""
        # (vertical_sync, active_top, active_height, line, mode) -> expected flag
        cases = (
            ((2.0, 5.0, 10.0, 1.0, 1.0), 1.0),
            ((2.0, 5.0, 10.0, 2.0, 1.0), 0.0),
            ((8.0, 5.0, 10.0, 3.0, 0.0), 1.0),
            ((8.0, 5.0, 10.0, 7.0, 0.0), 0.0),
            ((8.0, 5.0, 10.0, 7.0, 1.0), 1.0),
            ((8.0, 5.0, 10.0, 9.0, 0.0), 0.0),
        )
        out = self._evaluate([(VERTICAL_SYNC,) + args for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close((texel[0],), (want,), ("vertical sync", args))

    def test_horizontal_window_branches(self):
        """Each branch of clamp_horizontal_window gives the window derived by hand."""
        # (sync, active_left, maximum_porch, guard, vertical, unprofiled, measurement) -> window
        cases = (
            # Vertical equals measurement: start sync+guard, end min(active-guard, sync+porch).
            ((10.0, 30.0, 4.0, 1.0, 0.0, 0.0, 0.0), (11.0, 14.0)),
            ((10.0, 12.0, 4.0, 1.0, 1.0, 0.0, 1.0), (11.0, 11.0)),
            # Vertical differs from measurement, profiled: end is sync.
            ((10.0, 30.0, 4.0, 1.0, 1.0, 0.0, 0.0), (7.0, 9.0)),
            ((10.0, 30.0, 4.0, 1.0, 0.0, 0.0, 1.0), (7.0, 9.0)),
            # Unprofiled: end is min(sync, max(active_left, 0)).
            ((10.0, 6.0, 4.0, 1.0, 1.0, 1.0, 0.0), (3.0, 5.0)),
            ((10.0, -3.0, 4.0, 1.0, 1.0, 1.0, 0.0), (1.0, -1.0)),
        )
        out = self._evaluate([(HORIZONTAL_WINDOW,) + args for args, _ in cases])
        for (args, want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("horizontal window", args))

    def test_sample_window_pixel_domain(self):
        """Pixel-domain windows: line 3 starts at clock 12 with 4 clocks per line.

        With width scalar 4 and nominal 4 the scale is 1, so the sample starts are
        ceil(12 + first) and ceil(12 + end), clipped to the line range [12, 16).
        """
        pattern = (4.0, 4.0, 4.0, 4.0)
        exceptions = (-1.0, 0.0)
        records = [
            # width_scalar, base, first, end, pixel_domain, line, pattern(4), exceptions(2)
            (SAMPLE_WINDOW, 4.0, 4.0, 2.5, 9.25, 1.0, 3.0) + pattern + exceptions,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 16.0, 1.0, 3.0) + pattern + exceptions,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 0.0, 1.0, 3.0) + pattern + exceptions,
            (SAMPLE_WINDOW, 4.0, 4.0, -1.0, 9.25, 1.0, 3.0) + pattern + exceptions,
        ]
        expected = ((15.0, 16.0), (12.0, 16.0), (12.0, 12.0), (NAN, NAN))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index][:2], want, ("pixel window", index))

    def test_sample_window_working_domain(self):
        """Working-domain windows: width scalar 2 halves the 4-clock line to 2 samples.

        Line 3 spans samples [6, 8). Start offset 0 maps to 6 and end offset 4 to 8;
        offset 2 maps the start to 7. A zero width scalar is outside the domain.
        """
        pattern = (4.0, 4.0, 4.0, 4.0)
        exceptions = (-1.0, 0.0)
        records = [
            (SAMPLE_WINDOW, 2.0, 4.0, 0.0, 4.0, 0.0, 3.0) + pattern + exceptions,
            (SAMPLE_WINDOW, 2.0, 4.0, 2.0, 4.0, 0.0, 3.0) + pattern + exceptions,
            (SAMPLE_WINDOW, 0.0, 4.0, 0.0, 4.0, 0.0, 3.0) + pattern + exceptions,
        ]
        expected = ((6.0, 8.0), (7.0, 8.0), (NAN, NAN))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index][:2], want, ("working window", index))

    def test_choose_sample_picks_within_the_window(self):
        """The chosen sample is first + floor(random * width)."""
        records = [
            (CHOOSE_SAMPLE, 10.0, 20.0, 0.0),
            (CHOOSE_SAMPLE, 10.0, 20.0, 0.999),
            (CHOOSE_SAMPLE, 10.0, 20.0, 0.5),
            (CHOOSE_SAMPLE, 3.0, 3.0, 0.7),
            (CHOOSE_SAMPLE, 2.0, 7.0, 0.3),
        ]
        expected = (10.0, 19.0, 15.0, 3.0, 3.0)
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close((out[index][0],), (want,), ("choose", index))

    def test_sample_taps_are_centred_and_clamped(self):
        """Taps are centred on the index and kept inside the window."""
        cases = (
            ((10.0, 20.0), 15.0, 4.0, (14.0, 4.0)),
            ((10.0, 20.0), 10.0, 4.0, (10.0, 4.0)),
            ((10.0, 20.0), 19.0, 4.0, (16.0, 4.0)),
            ((10.0, 12.0), 11.0, 16.0, (10.0, 2.0)),
            ((10.0, 20.0), 15.0, 1.0, (15.0, 1.0)),
        )
        out = self._evaluate([(SAMPLE_TAPS,) + window + (index, count)
                              for window, index, count, _ in cases])
        for (window, index, count, want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("taps", window, index, count))

    def test_limit_yc_hard_knee(self):
        """Hard knee: negative luma clips at half the compression point; chroma is symmetric."""
        # yc, compression (1.0, 0.33), peak (1.1, 0.40), hard -> expected yc
        cases = (
            ((-0.80, 0.50), (-0.50, 0.33)),
            ((-0.80, -0.20), (-0.50, -0.20)),
            ((0.0, -0.50), (0.0, -0.33)),
            ((0.60, 0.50), (0.60, 0.33)),
            ((1.30, -0.50), (1.0, -0.33)),
        )
        out = self._evaluate([(LIMIT_YC, y, c, 1.0, 0.33, 1.1, 0.40, 1.0)
                              for (y, c), _ in cases])
        for ((y, c), want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("hard", y, c))

    def test_limit_yc_soft_knee(self):
        """Soft knee: values past the compression point approach the half-range asymptote."""
        # yc, compression (1.0, 0.33), peak (1.1, 0.40), soft -> expected yc
        cases = (
            ((0.90, 0.47), (0.90, 0.3974819)),
            ((-0.60, 0.20), (-0.5482014, 0.20)),
            ((1.20, -0.47), (1.0964028, -0.3974819)),
            ((-0.50, -0.20), (-0.50, -0.20)),
        )
        out = self._evaluate([(LIMIT_YC, y, c, 1.0, 0.33, 1.1, 0.40, 0.0)
                              for (y, c), _ in cases])
        for ((y, c), want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("soft", y, c))

    def test_amplifier_applies_drive_and_bias_per_component(self):
        """Output is gain * (input + bias * 0.01) per component; alpha is unchanged."""
        records = [
            # ybr (Y, B-Y, R-Y, A), gain (Y, B-Y, R-Y), bias (Y, B-Y, R-Y)
            (AMPLIFY, 0.5, 0.2, -0.3, 0.75, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0),
            (AMPLIFY, 0.5, 0.2, -0.3, 0.75, 2.0, 0.5, 3.0, 10.0, -20.0, 5.0),
        ]
        # Y: 2 * (0.5 + 0.1) = 1.2; B-Y: 0.5 * (0.2 - 0.2) = 0; R-Y: 3 * (-0.3 + 0.05) = -0.75
        expected = ((0.5, 0.2, -0.3, 0.75), (1.2, 0.0, -0.75, 0.75))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index], want, ("amplifier", index))


if __name__ == "__main__":
    unittest.main()
