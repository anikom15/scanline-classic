"""GPU checks for the Arcade General Timing send, `send-arcade-timing.slang`.

The expected records come from `reference()`, an independent Python implementation of the
derivation in doc/JAMMA_TIMING.md. The GPU result is compared record by record, and every
accepted payload must also pass the cfetch validity check.
"""

import math
import os
import struct
import unittest
from pathlib import Path

from harness import timing_texture
from harness import vulkan_compute

# Records written by the send: 0 to 10, each four floats.
RECORDS = 11
# Words in the input buffer read by the producer template.
INPUT_WORDS = 44

LINE_RATE = (15625.0, 23437.5, 31250.0)
REF_HZ = (135000000.0 / 22.0, 2.25 * 135000000.0 / 22.0, 4.0 * 135000000.0 / 22.0)
WORKING_RATE = (32000000.0, 48000000.0, 64000000.0)
OUTPUT_RATE = (16000000.0, 24000000.0, 32000000.0)
SWITCH = (328.0, 432.0, 656.0)
NATIVE_TEXELS = (2048, 2048)
WORKING_TEXELS = (2048, 1024)


def reference(source_width, source_height, aspect, fps, frame, field_odd, subframes,
              monitor, interlace, timing_mode, profile=0.0):
    """Return the expected records 0 to 10, or None when the send must reject the frame.

    Parameters:
      - `source_width`, `source_height`: OriginalSize.xy
      - `aspect`: OriginalAspectRotated
      - `fps`: OriginalFPS
      - `frame`: FrameCount
      - `field_odd`: FIELD_ODD
      - `subframes`: TotalSubFrames, at least 1
      - `monitor`, `interlace`, `timing_mode`, `profile`: the preset parameters

    Returns: list of 11 tuples of four floats, or None
    """
    # The send reads binary32 inputs, so the reference starts from the same rounded values.
    source_width, source_height, aspect, fps = (_round(value) for value in
                                                (source_width, source_height, aspect, fps))
    values = (source_width, source_height, aspect, fps)
    if not all(math.isfinite(value) and value > 0.0 for value in values) or subframes < 1:
        return None
    if not math.isfinite(fps * subframes) or profile != 0.0:
        return None
    if source_height > 1056.0:
        return None
    if monitor not in (0.0, 1.0, 2.0) or interlace not in (0.0, 1.0):
        return None
    if timing_mode not in (0.0, 1.0, 2.0, 3.0):
        return None
    monitor = int(monitor)
    interlaced = interlace == 1.0 and source_height >= SWITCH[monitor]
    height = math.ceil(source_height / 2.0) if interlaced else source_height
    if timing_mode:
        content = int(timing_mode) - 1
    else:
        content = 0 if height < 328.0 else 1 if height < 432.0 else 2
    if content > monitor or (monitor == 0 and height > 300.0):
        return None

    rate = LINE_RATE[content]
    n = rate / fps
    if interlaced:
        lines = max(math.floor(n) + 0.5, math.ceil(1.04 * height - 0.5) + 0.5)
    else:
        lines = max(math.floor(2.0 * n + 0.5) / 2.0, math.ceil(1.04 * height))
    h_frequency = lines * fps
    pixel_aspect = aspect * height / source_width
    dot = max(REF_HZ[content] / pixel_aspect, source_width * h_frequency / 0.84)
    dots = dot / h_frequency
    working_rate = WORKING_RATE[content]
    half_lines = (2.0 * lines) % 2.0 == 1.0
    best = None
    for factor in range(1, 257):
        if factor * dot > 2.0 * working_rate:
            break
        if factor * dot < working_rate:
            continue
        exact = factor * dots
        whole = 2.0 * math.floor(exact / 2.0 + 0.5) if half_lines else math.floor(exact + 0.5)
        error = abs(whole - exact) / exact
        if best is None or error < best[1] - 1.0e-6:
            best = (factor, error, whole)
    if best is None:
        return None
    factor, _, clocks = best

    output_rate = OUTPUT_RATE[monitor]
    working_width = working_rate / h_frequency
    output_width = output_rate / h_frequency
    native = math.ceil(clocks * lines)
    working = math.ceil(working_width * lines)
    native_packed, native_rows = _fit(native, NATIVE_TEXELS)
    working_packed, working_rows = _fit(working, WORKING_TEXELS)
    if not native_packed or not working_packed:
        return None

    parity = (int(frame) % 2 + (1 if field_odd > 0.5 else 0)) % 2 if interlaced else 0
    active = math.floor((source_height - parity + 1.0) / 2.0) if interlaced else source_height
    blanking = clocks - source_width * factor
    hsync = math.floor(min(0.45 * blanking, 0.0735 * clocks))
    hback = math.floor(0.40 * blanking)
    top = math.floor((math.ceil(lines) - active) * 0.5)
    full = 2.0 * lines if interlaced else lines
    return [
        (1016.0, 0.0, clocks, lines),
        (1.0 if interlaced else 0.0, float(parity), clocks, float(factor)),
        (float(native_packed), float(native), 1.0, full),
        (blanking * 0.5, top, active, 0.0),
        (clocks, clocks, clocks, lines),
        (0.0, 11.0, hsync, 3.0),
        (0.0, 0.0, hsync + hback, top),
        (0.0, clocks * h_frequency, 0.0, 0.0),
        (working_width, output_width, output_rate, 0.0),
        (float(working), float(working_packed), working_rate, h_frequency),
        (fps, fps * subframes, 1.0, 1.0),
    ]


def _fit(samples, texels):
    """Return the packed width and rows of a field, or (0, 0) when it does not fit."""
    packed = 1
    while packed * packed < samples:
        packed *= 2
        if packed > 32768:
            return 0, 0
    rows = -(-samples // packed)
    if packed > texels[0] or rows > texels[1]:
        return 0, 0
    return packed, rows


def _round(value):
    """Return a value rounded to binary32, as the shader receives it."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _bits(value):
    """Return the binary32 bit pattern of a value."""
    return struct.unpack("<I", struct.pack("<f", value))[0]


# Accepted sources: name, width, height, aspect, fps, monitor, interlace, timing mode.
ACCEPTED = (
    ("SD progressive", 384.0, 224.0, 4.0 / 3.0, 59.637, 0.0, 0.0, 0.0),
    ("SD interlaced", 384.0, 360.0, 4.0 / 3.0, 59.637, 0.0, 1.0, 0.0),
    ("medium monitor, low forced", 320.0, 240.0, 4.0 / 3.0, 59.186, 1.0, 0.0, 1.0),
    ("medium monitor, medium progressive", 320.0, 400.0, 4.0 / 3.0, 59.186, 1.0, 0.0, 0.0),
    ("medium monitor, medium interlaced", 320.0, 700.0, 4.0 / 3.0, 59.186, 1.0, 1.0, 0.0),
    ("high monitor, low forced", 320.0, 240.0, 4.0 / 3.0, 59.186, 2.0, 0.0, 1.0),
    ("high monitor, medium progressive", 320.0, 400.0, 4.0 / 3.0, 59.186, 2.0, 0.0, 0.0),
    ("high monitor, high progressive", 320.0, 500.0, 4.0 / 3.0, 59.186, 2.0, 0.0, 0.0),
    ("high monitor, high interlaced", 320.0, 900.0, 4.0 / 3.0, 59.186, 2.0, 1.0, 0.0),
)

# Rejected sources, each breaking one rule of the Send contract.
REJECTED = (
    ("fps zero", 384.0, 224.0, 4.0 / 3.0, 0.0, 2.0, 0.0, 0.0, 0.0),
    ("fps infinite", 384.0, 224.0, 4.0 / 3.0, math.inf, 2.0, 0.0, 0.0, 0.0),
    ("width zero", 0.0, 224.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 0.0, 0.0),
    ("aspect zero", 384.0, 224.0, 0.0, 59.637, 2.0, 0.0, 0.0, 0.0),
    ("height zero", 384.0, 0.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 0.0, 0.0),
    ("height NaN", 384.0, math.nan, 4.0 / 3.0, 59.637, 2.0, 0.0, 0.0, 0.0),
    ("height above 1056", 384.0, 1100.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 0.0, 0.0),
    ("TIMING_PROFILE not 0", 384.0, 224.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 0.0, 1.0),
    ("high content on SD monitor", 320.0, 500.0, 4.0 / 3.0, 59.186, 0.0, 0.0, 0.0, 0.0),
    ("SD field above 300 lines", 320.0, 320.0, 4.0 / 3.0, 59.186, 0.0, 0.0, 1.0, 0.0),
    ("TIMING_MODE 4", 384.0, 224.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 4.0, 0.0),
    ("TIMING_MODE fractional", 384.0, 224.0, 4.0 / 3.0, 59.637, 2.0, 0.0, 1.5, 0.0),
    ("ARCADE_INTERLACE 2", 384.0, 224.0, 4.0 / 3.0, 59.637, 2.0, 2.0, 0.0, 0.0),
    ("ARCADE_MONITOR 3", 384.0, 224.0, 4.0 / 3.0, 59.637, 3.0, 0.0, 0.0, 0.0),
    ("no clock factor", 240.0, 240.0, 0.001, 59.186, 2.0, 0.0, 1.0, 0.0),
    ("field overflows the texture", 320.0, 900.0, 4.0 / 3.0, 20.0, 2.0, 0.0, 0.0, 0.0),
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanArcadeTimingSendTests(unittest.TestCase):
    """Compare each Arcade General record with the reference, and check the verdict."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex stage, the real send fragment, and the two readers."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.producer = timing_texture.compile_arcade_producer()
        cls.raw_reader = timing_texture.compile_raw_reader()
        cls.validation_reader = vulkan_compute.compile_shader(
            Path("integration") / "timing-validation-reader.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def _send(self, width, height, aspect, fps, frame, field_odd, subframes, monitor,
              interlace, timing_mode, profile=0.0):
        """Return the eleven texels of the send and the cfetch validity flag."""
        words = [_bits(width), _bits(height), _bits(aspect), _bits(fps), frame, subframes,
                 _bits(field_odd), _bits(profile), _bits(timing_mode), _bits(monitor),
                 _bits(interlace)]
        words += [0] * (INPUT_WORDS - len(words))
        data = struct.pack(f"<{INPUT_WORDS}I", *words)
        records, _ = vulkan_compute.execute_fragments(
            self.vertex, self.producer, self.raw_reader, data,
            source_size=(64, 1), buffer_words=INPUT_WORDS)
        texels = [tuple(texel) for texel in struct.iter_unpack("<4f", records)][:RECORDS]
        valid, _ = vulkan_compute.execute_fragments(
            self.vertex, self.producer, self.validation_reader, data,
            source_size=(64, 1), buffer_words=INPUT_WORDS)
        flag = struct.unpack("<4f", valid[:16])[0]
        return texels, flag

    def test_accepted_frames_match_the_reference_for_each_class_scan_and_parity(self):
        """Every accepted record equals the reference, and each payload passes the cfetch check."""
        covered = set()
        scans = set()
        for name, width, height, aspect, fps, monitor, interlace, timing_mode in ACCEPTED:
            for frame in (0, 1):
                for field_odd in (0.0, 1.0):
                    with self.subTest(source=name, frame=frame, field_odd=field_odd):
                        expected = reference(width, height, aspect, fps, frame, field_odd, 1,
                                             monitor, interlace, timing_mode)
                        self.assertIsNotNone(expected, "reference rejected an accepted source")
                        actual, flag = self._send(width, height, aspect, fps, frame, field_odd,
                                                  1, monitor, interlace, timing_mode)
                        self.assertEqual(flag, 1.0, "cfetch_timing_valid rejected the payload")
                        for index, (record, want) in enumerate(zip(actual, expected)):
                            for got, value in zip(record, want):
                                self.assertTrue(
                                    math.isclose(got, value, rel_tol=1e-5, abs_tol=1e-4),
                                    f"record {index}: GPU {record} != reference {want}")
                        covered.add((int(monitor), _content(height, interlace, monitor, timing_mode)))
                        scans.add(bool(expected[1][0]))
        self.assertEqual(covered, {(0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (2, 2)})
        self.assertEqual(scans, {False, True})

    def test_rejected_frames_write_zero_and_fail_the_cfetch_check(self):
        """Every rejection in the Send contract writes an all-zero texture."""
        for name, width, height, aspect, fps, monitor, interlace, timing_mode, profile in REJECTED:
            with self.subTest(case=name):
                self.assertIsNone(reference(width, height, aspect, fps, 0, 0.0, 1, monitor,
                                            interlace, timing_mode, profile),
                                  "the reference accepts a case meant to be rejected")
                actual, flag = self._send(width, height, aspect, fps, 0, 0.0, 1, monitor,
                                          interlace, timing_mode, profile)
                self.assertEqual(flag, 0.0)
                self.assertTrue(all(value == 0.0 for texel in actual for value in texel), actual)

    def test_sd_monitor_scan_follows_the_field_height(self):
        """With the jamma-sd settings, 240 is progressive, 480 is interlaced and 320 is rejected."""
        for height, interlaced, active in ((240.0, 0.0, 240.0), (480.0, 1.0, 240.0)):
            with self.subTest(height=height):
                actual, flag = self._send(320.0, height, 4.0 / 3.0, 59.94, 0, 0.0, 1, 0.0, 1.0, 0.0)
                self.assertEqual(flag, 1.0)
                self.assertEqual(actual[1][0], interlaced)
                self.assertEqual(actual[3][2], active)
        actual, flag = self._send(320.0, 320.0, 4.0 / 3.0, 59.94, 0, 0.0, 1, 0.0, 1.0, 0.0)
        self.assertEqual(flag, 0.0)
        self.assertTrue(all(value == 0.0 for texel in actual for value in texel), actual)


def _content(height, interlace, monitor, timing_mode):
    """Return the content class of a source, for the coverage check."""
    interlaced = interlace == 1.0 and height >= SWITCH[int(monitor)]
    field = math.ceil(height / 2.0) if interlaced else height
    if timing_mode:
        return int(timing_mode) - 1
    return 0 if field < 328.0 else 1 if field < 432.0 else 2


if __name__ == "__main__":
    unittest.main()
