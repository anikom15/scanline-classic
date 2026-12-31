"""GPU checks for the pure clamp window, tap and state helpers.

Each expected value is derived by hand in a comment or evaluated by the independent Python
formulas in `harness.reference_math`. None is read back from the shader under test. The
limiter and amplifier helpers are tested in `test_limiter_amp_pure_functions.py`.
"""

import math
import os
import struct
import unittest
from pathlib import Path

from harness import presentation_filter
from harness import reference_math
from harness import vulkan_compute

# Texels in one runner row; record index is row * COLUMNS + column.
COLUMNS = 11
# Words per harness record: the operation code and 15 arguments.
RECORD_WORDS = 16
# Words per state-harness record: the operation code and 31 arguments.
STATE_RECORD_WORDS = 32
# Absolute tolerance for comparing shader output with expected values.
TOLERANCE = 1e-5
# Expected value for an unmappable window; compared with isnan.
NAN = float("nan")
# Infinite value for the boundary rejection cases.
INF = float("inf")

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
# State-harness operation code: clamp_pixel_line_range.
PIXEL_LINE_RANGE = 10
# State-harness operation code: clamp_line_taps.
LINE_TAPS = 11
# State-harness operation code: clamp_output_index.
OUTPUT_INDEX = 12
# State-harness operation code: clamp_horizontal_count.
HORIZONTAL_COUNT = 13
# State-harness operation code: clamp_state_from_records.
STATE_RECORDS = 14
# State-harness operation code: clamp_storage.
STORAGE = 15
# State-harness operation code: clamp_working_line_range.
WORKING_LINE_RANGE = 16
# State-harness operation code: clamp_state_from_timing.
STATE_TIMING = 17
# State-harness operation code: display_clamp_setup_record after clamp_state_from_records.
SETUP_ROUND_TRIP = 18
# Line-taps output for a rejected line: the shader writes -1 to every channel.
LINE_REJECTED = (-1.0, -1.0, -1.0, -1.0)
# Output-index output for a rejected pixel: index -1 and flag 0.
INDEX_REJECTED = (-1.0, 0.0)
# Storage output for a layout that does not fit: all channels zero.
ZERO = (0.0, 0.0, 0.0, 0.0)
# Arguments of a clamp state in harness order (state arguments 1 to 22).
STATE_KEYS = ("width", "base", "data", "packed", "hsync", "max_porch", "guard", "porch_end",
              "active_left", "tracks", "active_top", "active_height", "vsync", "mode",
              "phase", "pattern", "exception")
# A clamp state with uniform 4-clock lines, one 4-clock porch and no sync, as the
# harness arguments in STATE_KEYS order. Line 1 spans clocks [4, 8) and samples [4, 8).
BASE_STATE = {
    "width": 4.0, "base": 4.0, "data": 100.0, "packed": 8.0, "hsync": 0.0,
    "max_porch": 4.0, "guard": 0.0, "porch_end": 4.0, "active_left": 4.0, "tracks": 0.0,
    "active_top": 0.0, "active_height": 2.0, "vsync": 0.0, "mode": 1.0,
    "phase": (1.0, 0.0), "pattern": (4.0, 4.0, 4.0, 4.0), "exception": (-1.0, 0.0),
}
# Arguments of a Timing-derived clamp state in harness order (state-harness arguments 1 to 23).
TIMING_KEYS = ("mode", "width", "data", "packed", "clock", "sync", "porch_end", "pixel_rate",
               "guard", "base", "height", "factor", "placement", "pattern", "exception")
# A Timing-derived clamp state for a 1364-clock line in the working domain. Mode 0 derives
# the sync dimensions from the Timing height; other modes take them from the sync pair.
BASE_TIMING = {
    "mode": 0.0, "width": 1364.0, "data": 357368.0, "packed": 1024.0, "clock": 4.0,
    "sync": (5.0, 3.0), "porch_end": 1364.0, "pixel_rate": 1.0e7, "guard": 8.0,
    "base": 1364.0, "height": 262.0, "factor": 4.0, "placement": (100.0, 18.0, 240.0, 1.0),
    "pattern": (4.0, 4.0, 4.0, 2.0), "exception": (-1.0, 0.0),
}


def _state_arguments(**changes):
    """Return the 22 state arguments of BASE_STATE with the given changes.

    Parameters:
      - `changes`: keyword overrides of BASE_STATE keys

    Returns: tuple of 22 floats in harness order
    """
    values = dict(BASE_STATE)
    values.update(changes)
    out = []
    for key in STATE_KEYS:
        value = values[key]
        out.extend(value if isinstance(value, tuple) else (value,))
    return tuple(out)


def _timing_arguments(**changes):
    """Return the 23 arguments of a Timing-derived clamp state with the given changes.

    Parameters:
      - `changes`: keyword overrides of BASE_TIMING keys

    Returns: tuple of 23 floats in state-harness order
    """
    values = dict(BASE_TIMING)
    values.update(changes)
    out = []
    for key in TIMING_KEYS:
        value = values[key]
        out.extend(value if isinstance(value, tuple) else (value,))
    return tuple(out)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampPureFunctionTests(unittest.TestCase):
    """Check each pure clamp window and tap helper against derived values."""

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
            words.extend(reference_math.float_word(value) for value in values)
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
            self._assert_close((texel[0],), (reference_math.hash_float(0, stream),),
                               ("frame zero", stream))

    def test_walk_matches_the_weighted_history(self):
        """Frames 1 and 100 match the independent eight-frame weighted average."""
        cases = ((1, 3), (100, 9), (5, 0))
        out = self._evaluate([(WALK, float(f), float(s)) for f, s in cases])
        for (frame, stream), texel in zip(cases, out):
            self._assert_close((texel[0],), (reference_math.reference_walk(frame, stream),),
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
        # (sync, active_left, maximum_porch, guard, vertical, unprofiled) -> window
        cases = (
            # Porch line: start sync+guard, end min(active-guard, sync+porch).
            ((10.0, 30.0, 4.0, 1.0, 0.0, 0.0), (11.0, 14.0)),
            # Vertical sync, profiled: end is sync; start is sync less the porch, plus guard.
            ((10.0, 30.0, 4.0, 1.0, 1.0, 0.0), (7.0, 9.0)),
            # Vertical sync, unprofiled: end is min(sync, max(active_left, 0)).
            ((10.0, 6.0, 4.0, 1.0, 1.0, 1.0), (3.0, 5.0)),
            ((10.0, -3.0, 4.0, 1.0, 1.0, 1.0), (1.0, -1.0)),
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
        # Line 3 in the pixel domain: sample range (12, 4). The data length is far
        # above the line, so the stored-data cut does not apply.
        line_range = (12.0, 4.0)
        records = [
            # width_scalar, base, first, end, data_length, line, pattern(4), exceptions(2), range(2)
            (SAMPLE_WINDOW, 4.0, 4.0, 2.5, 9.25, 1e9, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 16.0, 1e9, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 0.0, 1e9, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 4.0, 4.0, -1.0, 9.25, 1e9, 3.0) + pattern + exceptions + line_range,
        ]
        expected = ((15.0, 16.0), (12.0, 16.0), (12.0, 12.0), (NAN, NAN))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index][:2], want, ("pixel window", index))

    def test_sample_window_stored_data_cut(self):
        """The window never extends past the stored data, and is empty when the cut leaves none.

        Line 3 of the pixel domain spans samples [12, 16) with the same clocks as above. Data
        length 13 cuts the window to [12, 13), which is not empty. Data length 12 leaves the
        window empty. The ok flag is the third channel: 1 for a non-empty window, else 0.
        """
        pattern = (4.0, 4.0, 4.0, 4.0)
        exceptions = (-1.0, 0.0)
        line_range = (12.0, 4.0)
        records = [
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 16.0, 13.0, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 16.0, 12.0, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 4.0, 4.0, 0.0, 16.0, 11.0, 3.0) + pattern + exceptions + line_range,
        ]
        expected = ((12.0, 13.0, 1.0), (12.0, 12.0, 0.0), (12.0, 11.0, 0.0))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index][:3], want, ("data cut", index))

    def test_sample_window_working_domain(self):
        """Working-domain windows: width scalar 2 halves the 4-clock line to 2 samples.

        Line 3 spans samples [6, 8), supplied as the sample range. Start offset 0 maps
        to 6 and end offset 4 to 8; offset 2 maps the start to 7. Rejecting a range
        that cannot be computed is the caller's check, so it is not tested here.
        """
        pattern = (4.0, 4.0, 4.0, 4.0)
        exceptions = (-1.0, 0.0)
        line_range = (6.0, 2.0)
        records = [
            (SAMPLE_WINDOW, 2.0, 4.0, 0.0, 4.0, 1e9, 3.0) + pattern + exceptions + line_range,
            (SAMPLE_WINDOW, 2.0, 4.0, 2.0, 4.0, 1e9, 3.0) + pattern + exceptions + line_range,
        ]
        expected = ((6.0, 8.0), (7.0, 8.0))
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


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampStateFunctionTests(unittest.TestCase):
    """Direct operation coverage for the helpers that need a full clamp state.

    The expected values come from the cases' stated geometry, with the walk
    and tap formulas evaluated in Python.
    """

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, producer and state-function harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = vulkan_compute.compile_shader(
            Path("integration") / "clamp-state-functions.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def _evaluate(self, records):
        """Evaluate state-harness records and return one vec4 per record.

        Parameters:
          - `records`: sequences of (operation, argument, ...) floats, at most 31 arguments

        Returns: list of (x, y, z, w) tuples, one for each input record
        """
        rows = -(-len(records) // COLUMNS)
        padded = list(records) + [(0.0,)] * (rows * COLUMNS - len(records))
        words = []
        for record in padded:
            if len(record) > STATE_RECORD_WORDS:
                raise ValueError("record exceeds the state harness word count")
            values = list(record) + [0.0] * (STATE_RECORD_WORDS - len(record))
            words.extend(reference_math.float_word(value) for value in values)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        return list(struct.iter_unpack("<4f", output))[:len(records)]

    def _check(self, got, want, label):
        """Compare channels with the absolute tolerance; flags and integers are exact.

        Parameters:
          - `got`: channels from the shader
          - `want`: expected channels
          - `label`: description included in failure messages

        Returns: none; fails on the first mismatching channel
        """
        for index, (actual, expected) in enumerate(zip(got, want)):
            self.assertTrue(math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE),
                            (label, index, got, want))

    def test_line_range_pixel_and_working_domains(self):
        """Pixel line 1 spans [4, 8); working line 3 with width 2 spans [6, 8).

        A zero working width has no mapping, so the working flag is zero.
        """
        out = self._evaluate([
            (PIXEL_LINE_RANGE,) + _state_arguments() + (1.0,),
            (WORKING_LINE_RANGE,) + _state_arguments(width=2.0) + (3.0,),
            (WORKING_LINE_RANGE,) + _state_arguments(width=0.0) + (3.0,),
        ])
        self._check(out[0], (4.0, 4.0, 1.0, 0.0), "pixel line 1")
        self._check(out[1], (6.0, 2.0, 1.0, 0.0), "working line 3")
        self.assertEqual(out[2][2], 0.0, "zero working width")

    def test_line_taps_accept_and_reject_each_rule(self):
        """Each case states the expected window, taps or rejection in its comment.

        Line 1 with frame 5 and stream 1 xor 0xbb67 uses the walk from Python.
        A porch line has window [4, 8). Mode 1 rejects a line inside vertical sync
        with an empty sync window, or with a sync window longer than the line. Mode 0
        treats lines inside the active picture as not in vertical sync. A stored-data
        cut to 4 leaves no samples, so the line is rejected.
        """
        stream = 1 ^ 0xBB67
        taps = reference_math.expected_taps((4.0, 8.0), 5, stream, 2.0)
        wide = reference_math.expected_taps((4.0, 8.0), 5, stream, 10.0)
        # (label, state arguments, tap count, expected output or None for a rejection)
        cases = [
            ("porch line", _state_arguments(), 2.0, (4.0, 8.0) + taps),
            ("empty sync window", _state_arguments(vsync=2.0), 2.0, None),
            ("sync window longer than the line", _state_arguments(vsync=2.0, hsync=6.0), 2.0, None),
            ("mode 0 active line", _state_arguments(mode=0.0, vsync=2.0), 2.0, (4.0, 8.0) + taps),
            ("data cut to nothing", _state_arguments(data=4.0), 2.0, None),
            ("count above the window", _state_arguments(), 10.0, (4.0, 8.0) + wide),
        ]
        records = [(LINE_TAPS,) + state + (1.0, 4.0, 4.0, 5.0, count)
                   for _, state, count, _ in cases]
        out = self._evaluate(records)
        for index, (label, _, _, want) in enumerate(cases):
            self._check(out[index], LINE_REJECTED if want is None else want, label)

    def test_output_index_bounds(self):
        """Packed width 8 and data length 20: index 19 is the last sample; 20 and past-width are out."""
        pixels = ((0.0, 0.0), (7.0, 1.0), (3.0, 2.0), (4.0, 2.0), (8.0, 0.0),
                  (-1.0, 0.0), (0.9, 0.9))
        expected = ((0.0, 1.0), (15.0, 1.0), (19.0, 1.0), INDEX_REJECTED,
                    INDEX_REJECTED, INDEX_REJECTED, (0.0, 1.0))
        out = self._evaluate([(OUTPUT_INDEX,) + _state_arguments(data=20.0) + pixel
                              for pixel in pixels])
        for index, want in enumerate(expected):
            self._check(out[index][:2], want, ("index", pixels[index]))

    def test_horizontal_count_rounds_and_bounds(self):
        """Half rounds up before bounding to [1, 32]."""
        raw = ((-3.0, 1.0), (0.4, 1.0), (0.5, 1.0), (15.5, 16.0), (16.49, 16.0),
               (32.4, 32.0), (32.5, 32.0), (100.0, 32.0))
        # The raw count is argument 23, after the 22 state arguments.
        out = self._evaluate([(HORIZONTAL_COUNT,) + (0.0,) * 22 + (value,)
                              for value, _ in raw])
        for index, (_, want) in enumerate(raw):
            self._check(out[index][:1], (want,), ("count", raw[index][0]))

    def test_state_from_records_accepts_valid_and_rejects_each_invalid_value(self):
        """Each rejection changes one value of the valid payload from the timing tests.

        The payload is the one in test_timing_texture_setup: mode 1, base width 1364,
        data length 357368, packed width 1024, clock factor 4, phase (4, 0).
        """
        valid = [
            (2.0, 1.0, 1364.0, 1364.0), (357368.0, 1024.0, 4.0, 0.0),
            (0.0, 18.0, 240.0, 100.0), (3.0, 1364.0, 128.86362, 8.0),
            (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (4.0, 0.0, 0.0, 0.0),
        ]

        def changed(record, index, value):
            """Return the payload with one value replaced.

            Parameters:
              - `record`: record index 0 to 6
              - `index`: channel 0 to 3
              - `value`: replacement value

            Returns: the seven records as a list of tuples
            """
            out = [list(entry) for entry in valid]
            out[record][index] = value
            return [tuple(entry) for entry in out]

        nan = float("nan")
        accepted = {
            "valid": valid,
            "exception (2, 5)": [(2.0, 5.0, 0.0, 0.0) if index == 5 else entry
                                 for index, entry in enumerate(valid)],
        }
        rejected = {
            "mode 1.5": changed(0, 1, 1.5),
            "mode -1": changed(0, 1, -1.0),
            "width 0": changed(0, 2, 0.0),
            "base width 1364.5": changed(0, 3, 1364.5),
            "data length 357368.5": changed(1, 0, 357368.5),
            "packed width 1024.5": changed(1, 1, 1024.5),
            "clock factor 4.5": changed(1, 2, 4.5),
            "clock factor 0": changed(1, 2, 0.0),
            "phase.x 0": changed(6, 0, 0.0),
            "phase.x 4.5": changed(6, 0, 4.5),
            "phase.y equal to phase.x": changed(6, 1, 4.0),
            "phase.y 0.5": changed(6, 1, 0.5),
            "exception x -2": changed(5, 0, -2.0),
            "exception (0, 3)": changed(5, 1, 3.0),
            "exception x 1.5": changed(5, 0, 1.5),
            "exception y 0.5 with x 2": changed(5, 1, 0.5),
            "NaN in limits": changed(3, 0, nan),
        }
        cases = []
        for label, record_set in accepted.items():
            cases.append((label, record_set, (1.0, 1.0, 1364.0, 357368.0)))
        for label, record_set in rejected.items():
            cases.append((label, record_set, (0.0, 0.0, 0.0, 0.0)))
        out = self._evaluate([(STATE_RECORDS,) + tuple(v for entry in record_set for v in entry)
                              for _, record_set, _ in cases])
        for index, (label, _, want) in enumerate(cases):
            self._check(out[index], want, label)

    def test_storage_fit_and_integer_rounding(self):
        """The layout rounds packed width and data length as fetch_input_sample does.

        A 1024-wide, 349-high texture holds 357368 samples in rows of 1024; a
        1023-wide source or a 348-high output does not fit. The fractional cases
        check the rounding, which the shader uses for the same indices as fetch.
        """
        cases = [
            ("fits", _state_arguments(packed=1024.0, data=357368.0), (1024.0, 349.0, 1024.0, 349.0),
             (1.0, 1024.0, 357368.0, 0.0)),
            ("source too narrow", _state_arguments(packed=1024.0, data=357368.0),
             (1023.0, 349.0, 1024.0, 349.0), ZERO),
            ("output too short", _state_arguments(packed=1024.0, data=357368.0),
             (1024.0, 349.0, 1024.0, 348.0), ZERO),
            ("rounds down", _state_arguments(packed=8.4, data=10.4), (9.0, 2.0, 9.0, 2.0),
             (1.0, 8.0, 10.0, 0.0)),
            ("rounds up", _state_arguments(packed=7.6, data=10.6), (8.0, 2.0, 8.0, 2.0),
             (1.0, 8.0, 11.0, 0.0)),
        ]
        out = self._evaluate([(STORAGE,) + state + size for _, state, size, _ in cases])
        for index, (label, _, _, want) in enumerate(cases):
            self._check(out[index], want, label)

    def test_state_from_timing_derives_sync_for_each_mode_shape(self):
        """Mode 0 derives the sync from the line and height; other modes take the sync pair.

        Mode 0: horizontal sync is 1364 * 0.07 = 95.48; vertical sync is ceil(262 * 0.07) =
        ceil(18.34) = 19. Mode 2: the sync pair (5, 3) is taken as given. Both store the
        porch as the pixel rate times 6 microseconds: 1e7 * 6e-6 = 60.
        """
        out = self._evaluate([
            (STATE_TIMING,) + _timing_arguments(),
            (STATE_TIMING,) + _timing_arguments(mode=2.0),
        ])
        self._check(out[0], (1.0, 95.48, 19.0, 60.0), "mode 0")
        self._check(out[1], (1.0, 5.0, 3.0, 60.0), "mode 2")

    def test_state_from_timing_rejects_each_invalid_input_group(self):
        """Each rejection changes one input from the valid Timing state; the output is zero."""
        cases = {
            "mode -1": {"mode": -1.0},
            "working width 0": {"width": 0.0},
            "Timing width 0": {"base": 0.0},
            "Timing width at 2^31": {"base": 2147483648.0},
            "data length 0.5": {"data": 0.5},
            "packed width 0": {"packed": 0.0},
            "clock factor 0": {"clock": 0.0},
            "pixel rate 0": {"pixel_rate": 0.0},
            "placement NaN": {"placement": (NAN, 18.0, 240.0, 1.0)},
            "sync NaN": {"sync": (NAN, 3.0)},
            "porch end infinite": {"porch_end": INF},
            "Timing factor 0.5": {"factor": 0.5},
            "exception x -2": {"exception": (-2.0, 0.0)},
            "exception (0, 3)": {"exception": (0.0, 3.0)},
        }
        labels = list(cases)
        out = self._evaluate([(STATE_TIMING,) + _timing_arguments(**cases[label])
                              for label in labels])
        for label, texel in zip(labels, out):
            self._check(texel, ZERO, label)

    def test_setup_record_round_trip(self):
        """Packing a validated payload's records returns the payload, record by record.

        Record 0 carries the setup version 2, so its first channel is 2. Records 5 and 6
        keep their first two channels and store zero in the rest. The payload with the
        exception (2, 5) is also checked, since its raster pair is not the empty one.
        """
        valid = [
            (2.0, 1.0, 1364.0, 1364.0), (357368.0, 1024.0, 4.0, 0.0),
            (0.0, 18.0, 240.0, 100.0), (3.0, 1364.0, 128.86362, 8.0),
            (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (4.0, 0.0, 0.0, 0.0),
        ]
        payloads = {
            "empty raster pair": valid,
            "exception (2, 5)": valid[:5] + [(2.0, 5.0, 0.0, 0.0)] + valid[6:],
        }
        records = []
        labels = []
        for label, payload in payloads.items():
            flat = tuple(value for entry in payload for value in entry)
            for index in range(7):
                records.append((SETUP_ROUND_TRIP,) + flat + (float(index),))
                labels.append((label, index))
        out = self._evaluate(records)
        for (label, index), texel in zip(labels, out):
            payload = payloads[label]
            self._check(texel, payload[index], (label, index))


if __name__ == "__main__":
    unittest.main()
