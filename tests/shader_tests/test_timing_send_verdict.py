"""GPU checks for the Timing verdict, `timing_send_valid`.

Each rule is checked by changing one value of a valid mode 1 payload, with the expected
verdict stated in the case. The verdict covers only the values that consumers read by position;
the raster exception is data, and is not part of the verdict.
"""

import os
import struct
import unittest
from pathlib import Path

from harness import reference_math
from harness import vulkan_compute

# Texels per output row; record index is row * COLUMNS + column.
COLUMNS = 11
# Words per record: the unused word 0 and the 35 arguments of the harness.
RECORD_WORDS = 40
NAN = float("nan")
INF = float("inf")
# Smallest value at or above 2^31, which the verdict rejects.
TWO_TO_31 = 2147483648.0

# A valid mode 1 frame: 1364 clocks per line, 240 lines, 357368 stored samples in 1024-wide rows.
VALID = {
    "mode": (1.0,), "width": (1364.0,), "height": (240.0,), "full": (240.0,),
    "interlaced": (0.0,), "field": (0.0,), "clocks": (1364.0,), "factor": (4.0,),
    "packed": (1024.0,), "data": (357368.0,), "working_length": (357368.0,),
    "placement": (100.0, 18.0, 240.0, 1.0), "pattern": (4.0, 4.0, 4.0, 2.0),
    "yc": (0.25, 1.0e7, 4.0e6, 1.0), "output": (1364.0, 1024.0, 1.0e7, 0.0),
    "working": (357368.0, 1024.0, 1.0e7, 15734.26), "porch_top": (1364.0, 18.0),
    "sync": (5.0, 3.0),
}
# Order of the arguments in a record, after the unused word 0.
ORDER = ("mode", "width", "height", "full", "interlaced", "field", "clocks", "factor",
         "packed", "data", "working_length", "placement", "pattern", "yc", "output",
         "working", "porch_top", "sync")


def _record(values):
    """Flatten a payload into one record of RECORD_WORDS floats.

    Parameters:
      - `values`: payload, a mapping from the names in ORDER to one value or a tuple

    Returns: tuple of RECORD_WORDS floats
    """
    flat = [0.0]
    for key in ORDER:
        flat.extend(values[key])
    return tuple(flat + [0.0] * (RECORD_WORDS - len(flat)))


def _changed(key, index, value):
    """Return the valid payload with one value replaced.

    Parameters:
      - `key`: name from ORDER
      - `index`: position inside the value; 0 for a scalar
      - `value`: replacement value

    Returns: mapping as for `_record`
    """
    values = dict(VALID)
    entry = list(values[key])
    entry[index] = value
    values[key] = tuple(entry)
    return values


# Each rejection: label, key, index inside the value, and the replacement.
REJECTIONS = (
    ("mode -1", "mode", 0, -1.0),
    ("mode 0 (profile 0 is invalid)", "mode", 0, 0.0),
    ("width 0", "width", 0, 0.0),
    ("width at 2^31", "width", 0, TWO_TO_31),
    ("width 1364.5", "width", 0, 1364.5),
    ("height 0", "height", 0, 0.0),
    ("height at 2^31", "height", 0, TWO_TO_31),
    ("height NaN", "height", 0, NAN),
    ("full height 0", "full", 0, 0.0),
    ("full height NaN", "full", 0, NAN),
    ("interlaced 0.5", "interlaced", 0, 0.5),
    ("field 2", "field", 0, 2.0),
    ("clocks 0", "clocks", 0, 0.0),
    ("clocks NaN", "clocks", 0, NAN),
    ("clock factor 0", "factor", 0, 0.0),
    ("clock factor 4.5", "factor", 0, 4.5),
    ("clock factor at 2^31", "factor", 0, TWO_TO_31),
    ("packed width 0", "packed", 0, 0.0),
    ("packed width 1024.5", "packed", 0, 1024.5),
    ("data length 0", "data", 0, 0.0),
    ("data length 0.5", "data", 0, 0.5),
    ("data length NaN", "data", 0, NAN),
    ("data length at 2^31", "data", 0, TWO_TO_31),
    ("working length 0", "working_length", 0, 0.0),
    ("working length 357368.5", "working_length", 0, 357368.5),
    ("working length NaN", "working_length", 0, NAN),
    ("placement NaN", "placement", 0, NAN),
    ("pattern infinite", "pattern", 0, INF),
    ("porch end NaN", "porch_top", 0, NAN),
    ("active top NaN", "porch_top", 1, NAN),
    ("sync NaN", "sync", 0, NAN),
    ("YC phase NaN", "yc", 0, NAN),
    ("pixel rate 0", "yc", 1, 0.0),
    ("subcarrier rate -1", "yc", 2, -1.0),
    ("output width 0", "output", 0, 0.0),
    ("working width at 2^31", "output", 0, TWO_TO_31),
    ("output frame width 0", "output", 1, 0.0),
    ("output rate 0", "output", 2, 0.0),
    ("output reserved 1", "output", 3, 1.0),
    ("working packed width 0", "working", 1, 0.0),
    ("working packed width 1024.5", "working", 1, 1024.5),
    ("working rate 0", "working", 2, 0.0),
    ("horizontal frequency 0", "working", 3, 0.0),
    ("horizontal frequency -5", "working", 3, -5.0),
    ("horizontal frequency NaN", "working", 3, NAN),
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingVerdictTests(unittest.TestCase):
    """Check each rule of the Timing verdict with one bad value at a time."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, writer and verdict harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = vulkan_compute.compile_shader(
            Path("integration") / "timing-send-verdict.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def _verdicts(self, payloads):
        """Return the verdict for each payload.

        Parameters:
          - `payloads`: list of payload mappings, as for `_record`

        Returns: list of booleans, one for each payload
        """
        records = [_record(payload) for payload in payloads]
        rows = -(-len(records) // COLUMNS)
        records += [(0.0,) * RECORD_WORDS] * (rows * COLUMNS - len(records))
        words = []
        for record in records:
            words.extend(reference_math.float_word(value) for value in record)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        texels = list(struct.iter_unpack("<4f", output))[:len(payloads)]
        return [texel[0] == 1.0 for texel in texels]

    def test_valid_payload_is_published(self):
        """The valid mode 1 frame passes every rule, and a fractional working width is allowed."""
        self.assertEqual(self._verdicts([VALID, _changed("output", 0, 1364.5)]), [True, True])

    def test_each_rule_rejects_its_bad_value(self):
        """Each change to one value makes the verdict false, for every rule."""
        payloads = [_changed(key, index, value) for _, key, index, value in REJECTIONS]
        verdicts = self._verdicts(payloads)
        for (label, _, _, _), verdict in zip(REJECTIONS, verdicts):
            with self.subTest(case=label):
                self.assertFalse(verdict)


if __name__ == "__main__":
    unittest.main()
