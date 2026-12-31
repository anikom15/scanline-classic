"""GPU checks for the clamp renderers' rejection and diagnostic paths.

The renderers receive hand-built states, so each rejection rule is set up directly. A
vertical sync line with an empty sync window is rejected; a porch line is accepted. With
uniform 4-clock lines the sample range of line L is [4L, 4L + 4), and a porch window covers
that whole range. Expected values follow from the documented rules, with the walk and taps
from `harness.reference_math`. None is read back from the shader.
"""

import os
import struct
import unittest
from pathlib import Path

from harness import reference_math
from harness import vulkan_compute

# Texels in one runner row; the source row is 11 texels wide.
COLUMNS = 11
# Words per case record: pixel x and y, frame, tap count, domain, mask, then 22 state arguments.
RECORD_WORDS = 32
# Words holding the 11 source texels, which precede the records in the input buffer.
TEXEL_WORDS = 44
# Absolute tolerance for comparing shader output with expected values.
TOLERANCE = 1e-5
# Colour of a rejected line. Its alpha is the input texel's: diagnostics do not change metadata.
DIAGNOSTIC_COLOR = (1.0, 0.0, 1.0)
# Output for a texel outside the stored data.
ZERO = (0.0, 0.0, 0.0, 0.0)
# Mask that corrects all four channels (RGB clamp).
MASK_RGBA = (1.0, 1.0, 1.0, 1.0)
# Mask that leaves alpha alone (YBR clamp).
MASK_YBR = (1.0, 1.0, 1.0, 0.0)
# Domain code for the working domain, and the pixel domain.
WORKING = 0.0
PIXEL = 1.0
# Mask selector for the RGBA and YBR masks.
RGBA = 0.0
YBR = 1.0
# Stored samples in the test layout: packed width and data length are both 8.
PACKED_WIDTH = 8
DATA_LENGTH = 8
# Samples per line in the uniform state used by every case.
UNIFORM_LINE = 4
# Order of the state arguments in each record, after the case fields.
STATE_KEYS = ("width", "base", "data", "packed", "hsync", "max_porch", "guard", "porch_end",
              "active_left", "tracks", "active_top", "active_height", "vsync", "mode",
              "phase", "pattern", "exception")
# Uniform state: 4-clock lines, one 4-clock porch, no sync, mode 1, uniform raster.
BASE_STATE = {
    "width": 4.0, "base": 4.0, "data": DATA_LENGTH, "packed": PACKED_WIDTH, "hsync": 0.0,
    "max_porch": 4.0, "guard": 0.0, "porch_end": 4.0, "active_left": 4.0, "tracks": 0.0,
    "active_top": 0.0, "active_height": 2.0, "vsync": 0.0, "mode": 1.0,
    "phase": (1.0, 0.0), "pattern": (4.0, 4.0, 4.0, 4.0), "exception": (-1.0, 0.0),
}


def _source_texels():
    """Return the 11 source texels written to the test texture, as binary32 values.

    Parameters: none.

    Returns: list of 11 (x, y, z, w) tuples
    """
    texels = []
    for index in range(COLUMNS):
        values = (index / 16.0 + 0.1, index * index / 64.0 - 0.2,
                  (index % 5) / 7.0 + 0.05, 0.5 + index / 32.0)
        texels.append(tuple(reference_math.binary32(value) for value in values))
    return texels


# The 11 source texels, as binary32 values; the test writes them to the source row.
SOURCE = _source_texels()


def _record(params):
    """Return the words of one case record.

    Parameters:
      - `params`: dict with `x`, `frame`, `count`, `domain`, `mask`, and any BASE_STATE
        keys to override (`vsync` and `width` are the ones the cases change)

    Returns: list of RECORD_WORDS floats
    """
    state = dict(BASE_STATE)
    state.update({key: params[key] for key in ("vsync", "width") if key in params})
    words = [float(params["x"]), 0.0, float(params["frame"]), float(params["count"]),
             params["domain"], params["mask"]]
    for key in STATE_KEYS:
        value = state[key]
        words.extend(value if isinstance(value, tuple) else (value,))
    return words + [0.0] * (RECORD_WORDS - len(words))


def _line_window(line, vsync):
    """Return the sample window of one line in the uniform state, or None when rejected.

    Parameters:
      - `line`: zero-based raster line
      - `vsync`: number of lines in vertical sync; each such line has an empty sync window

    Returns: (first, end) sample indices, or None when the line is in vertical sync
    """
    if line < vsync:
        return None
    return (float(UNIFORM_LINE * line), float(UNIFORM_LINE * (line + 1)))


def _diagnostic(x):
    """Return the rejected-line output for output pixel x.

    Parameters:
      - `x`: output pixel index inside the stored data

    Returns: (x, y, z, w) tuple
    """
    return DIAGNOSTIC_COLOR + (_source_texels()[int(x)][3],)


def _expected(params):
    """Return the renderer output for one case, from the documented rules.

    Parameters:
      - `params`: the case dict given to `_record`

    Returns: (x, y, z, w) tuple
    """
    x = params["x"]
    if x >= PACKED_WIDTH or x >= DATA_LENGTH:
        return ZERO
    # A zero working width maps no clocks to samples. The working domain fails at the
    # position, and the pixel domain fails at the sample window, which scales by that width.
    if params.get("width", BASE_STATE["width"]) <= 0.0:
        return _diagnostic(x)
    line = int(x) // UNIFORM_LINE
    previous = line - 1 if line > 0 else 1
    vsync = params.get("vsync", BASE_STATE["vsync"])
    window = _line_window(line, vsync)
    previous_window = _line_window(previous, vsync)
    if window is None or previous_window is None:
        return _diagnostic(x)
    means = []
    for current, span in ((line, window), (previous, previous_window)):
        start, length = reference_math.expected_taps(span, params["frame"],
                                                     current ^ 0xBB67, params["count"])
        taps = SOURCE[int(start):int(start) + int(length)]
        means.append([sum(texel[channel] for texel in taps) / length for channel in range(4)])
    mask = MASK_YBR if params["mask"] == YBR else MASK_RGBA
    sample = SOURCE[int(x)]
    return tuple(sample[c] - (means[0][c] + means[1][c]) * 0.5 * mask[c] for c in range(4))


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampRenderCaseTests(unittest.TestCase):
    """Check the renderers' diagnostic, zero and corrected outputs on hand-built states."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, the source writer and the render-case harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = vulkan_compute.compile_shader(
            Path("integration") / "clamp-render-cases.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def _run(self, cases):
        """Render each case record and return one output texel per case.

        Parameters:
          - `cases`: list of (label, params) pairs, as `_record` takes

        Returns: list of (x, y, z, w) tuples in case order
        """
        texel_words = []
        for texel in SOURCE:
            texel_words.extend(struct.unpack("<I", struct.pack("<f", value))[0] for value in texel)
        texel_words.extend([0] * (TEXEL_WORDS - len(texel_words)))
        records = [_record(params) for _, params in cases]
        rows = -(-len(records) // COLUMNS)
        records += [[0.0] * RECORD_WORDS] * (rows * COLUMNS - len(records))
        words = list(texel_words)
        for record in records:
            words.extend(struct.unpack("<I", struct.pack("<f", value))[0] for value in record)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        return list(struct.iter_unpack("<4f", output))[:len(cases)]

    def _assert_cases(self, cases):
        """Render the cases and compare each output with its documented expectation.

        Parameters:
          - `cases`: list of (label, params) pairs

        Returns: none; fails on the first mismatching channel
        """
        out = self._run(cases)
        for (label, params), got in zip(cases, out):
            want = _expected(params)
            for channel in range(4):
                self.assertTrue(abs(got[channel] - want[channel]) <= TOLERANCE,
                                (label, channel, got, want))

    def test_both_lines_accepted_correct_each_channel(self):
        """Both lines are porch windows, so the output is the sample minus the line mean.

        Pixel 5 is on line 1; line 0 is the previous line. The YBR mask leaves alpha as read.
        The working and pixel domains agree, since their line ranges coincide here.
        """
        base = dict(x=5, frame=5, count=2, vsync=0)
        self._assert_cases([
            ("working RGBA", dict(base, domain=WORKING, mask=RGBA)),
            ("pixel RGBA", dict(base, domain=PIXEL, mask=RGBA)),
            ("working YBR", dict(base, domain=WORKING, mask=YBR)),
        ])
        ybr = self._run([("working YBR", dict(base, domain=WORKING, mask=YBR))])[0]
        self.assertAlmostEqual(ybr[3], SOURCE[5][3], delta=TOLERANCE)

    def test_line_zero_uses_line_one_as_its_previous_line(self):
        """Pixel 1 is on line 0. Its previous line is line 1, so the reference averages both."""
        base = dict(x=1, frame=7, count=3, vsync=0)
        self._assert_cases([
            ("working", dict(base, domain=WORKING, mask=RGBA)),
            ("pixel", dict(base, domain=PIXEL, mask=RGBA)),
        ])

    def test_current_line_alone_rejected_is_diagnostic(self):
        """Line 0 is in vertical sync with an empty window; line 1 is a porch line.

        Pixel 1 is on line 0, so the current line alone is rejected. The output is the
        diagnostic colour with the input alpha, in both domains.
        """
        base = dict(x=1, frame=5, count=2, mask=RGBA, vsync=1)
        self._assert_cases([
            ("working", dict(base, domain=WORKING)),
            ("pixel", dict(base, domain=PIXEL)),
        ])
        for domain in (WORKING, PIXEL):
            with self.subTest(domain=domain):
                self.assertEqual(self._run([("c", dict(base, domain=domain))])[0],
                                 _diagnostic(base["x"]))

    def test_previous_line_alone_rejected_is_diagnostic(self):
        """Pixel 5 is on line 1, a porch line, whose previous line 0 is in vertical sync."""
        base = dict(x=5, frame=5, count=2, mask=RGBA, vsync=1)
        for domain in (WORKING, PIXEL):
            with self.subTest(domain=domain):
                self.assertEqual(self._run([("p", dict(base, domain=domain))])[0],
                                 _diagnostic(base["x"]))

    def test_both_lines_rejected_is_diagnostic(self):
        """With two lines in vertical sync, pixel 5 has both its lines rejected."""
        base = dict(x=5, frame=5, count=2, mask=RGBA, vsync=2)
        for domain in (WORKING, PIXEL):
            with self.subTest(domain=domain):
                self.assertEqual(self._run([("b", dict(base, domain=domain))])[0],
                                 _diagnostic(base["x"]))

    def test_texel_outside_stored_data_is_zero(self):
        """Pixels past the packed width or the data length return zero, not a diagnostic."""
        cases = [(f"pixel {x}", dict(x=x, frame=5, count=2, domain=domain, mask=RGBA, vsync=0))
                 for x in (8, 9) for domain in (WORKING, PIXEL)]
        for (label, _), got in zip(cases, self._run(cases)):
            self.assertEqual(got, ZERO, label)

    def test_zero_working_width_is_diagnostic_in_both_domains(self):
        """A zero working width rejects every line, in both domains.

        The working domain has no line position for the index. The pixel domain still has
        its line, but the sample window scales clocks by the working width, which is zero,
        so its window is rejected.
        """
        base = dict(x=5, frame=5, count=2, mask=RGBA, vsync=0, width=0.0)
        for domain in (WORKING, PIXEL):
            with self.subTest(domain=domain):
                self.assertEqual(self._run([("w", dict(base, domain=domain))])[0],
                                 _diagnostic(base["x"]))


if __name__ == "__main__":
    unittest.main()
