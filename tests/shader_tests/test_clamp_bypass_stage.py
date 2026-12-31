"""GPU stage tests for the debug bypass of the three production clamp image passes.

Each pass body is spliced into a test wrapper, so the production fast exit runs
unchanged. The bypass returns the texel under the output pixel centre without
reading setup, whatever the setup holds.
"""

import os
import struct
import unittest
from fractions import Fraction
from pathlib import Path

from harness import vulkan_compute


ROOT = vulkan_compute.ROOT
PASSES = ("display-clamp-rgb.slang", "display-clamp-rgb-vga.slang", "display-clamp-ybr.slang")
OUTPUT_WIDTH = 11


def production_body(name):
    """Return the body of a pass's fragment main, without its braces.

    Parameters:
      - `name`: pass file name under shaders/

    Returns: the text between the opening and closing braces of main()
    """
    text = (ROOT / "shaders" / name).read_text(encoding="utf-8")
    fragment = text.split("#pragma stage fragment\n", 1)[1]
    return fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]


def compile_pass(name):
    """Compile a pass body inside the clamp test wrapper.

    Parameters:
      - `name`: pass file name under shaders/

    Returns: path to the compiled SPIR-V
    """
    template = (ROOT / "tests" / "shadercases" / "integration" / "clamp-pass-wrapper.frag.in").read_text(
        encoding="utf-8")
    source = template.replace("@PRODUCTION_FRAGMENT_BODY@", production_body(name))
    directory = vulkan_compute.CACHE / ("clamp-bypass-" + name.replace(".slang", ""))
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "clamp-pass.frag"
    path.write_text(source, encoding="utf-8")
    return vulkan_compute.compile_shader(path, [vulkan_compute.generate_timing_include(),
                                                ROOT / "shaders" / "include"])


def assert_texels_close(test, actual, expected, tolerance=1e-6):
    """Assert two texel lists match, allowing for float division error in the writer.

    The source writer divides on the GPU, and SPIR-V permits a few ulp of error there,
    so the synthesized pattern is compared with a tolerance; stored texels are exact
    and compared bit for bit by the caller where the test needs it.

    Parameters:
      - `test`: the unittest case, for its assertion helpers
      - `actual`: texels read back from the pass
      - `expected`: texels computed in Python
      - `tolerance`: absolute tolerance per channel
    """
    test.assertEqual(len(actual), len(expected))
    for column, (got, want) in enumerate(zip(actual, expected)):
        for channel in range(4):
            test.assertAlmostEqual(got[channel], want[channel], delta=tolerance,
                                   msg=f"column {column} channel {channel}")


def source_texel(index, words):
    """Return the source texel the writer produces at a column of the source row.

    Parameters:
      - `index`: column of the source row
      - `words`: the 44 input words holding the first 11 texels

    Returns: four binary32 channel values
    """
    if index < OUTPUT_WIDTH:
        return tuple(struct.unpack("<f", struct.pack("<I", words[index * 4 + channel]))[0]
                     for channel in range(4))
    # Matches presentation-send-producer.frag for columns past the 11 stored texels.
    f32 = lambda value: struct.unpack("<f", struct.pack("<f", value))[0]
    return (f32(float(index % 16) / 15.0), 0.0, f32(float((index // 16) % 8) / 7.0), 1.0)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampBypassStageTests(unittest.TestCase):
    """Run each production pass's bypass on a generated source row."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared vertex stage, the source writer and the three passes."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        cls.passes = {name: compile_pass(name) for name in PASSES}

    def run_pass(self, name, words, source_width, output_width, bypass):
        """Render one row through a pass and return its texels.

        Parameters:
          - `name`: pass file name
          - `words`: the 44 texel words, with setup in texel 0
          - `source_width`: width of the source row in texels
          - `output_width`: output width used for the texture coordinate
          - `bypass`: debug bypass flag

        Returns: list of four-float tuples, one per output column
        """
        data = list(words)
        data.extend([struct.unpack("<I", struct.pack("<f", value))[0] for value in (
            float(bypass), float(source_width), 1.0, float(output_width), 1.0)])
        data = struct.pack(f"<{len(data)}I", *data)
        actual, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.passes[name], data, buffer_words=len(data) // 4,
            source_size=(source_width, 1))
        return [texel for texel in struct.iter_unpack("<4f", actual)][:OUTPUT_WIDTH]

    def words(self, version):
        """Build 44 texel words with the given value in the setup version slot.

        Parameters:
          - `version`: value stored in texel 0, channel 0

        Returns: list of 44 binary32 words
        """
        values = []
        for texel in range(OUTPUT_WIDTH):
            for channel in range(4):
                values.append(float(version) if (texel, channel) == (0, 0)
                              else (texel * 4 + channel) / 64.0 - 0.25)
        return [struct.unpack("<I", struct.pack("<f", value))[0] for value in values]

    def expected(self, words, source_width, output_width):
        """Return the texel the bypass must produce for each output column.

        Parameters:
          - `words`: texel words used for the source row
          - `source_width`: source row width in texels
          - `output_width`: output width in pixels

        Returns: list of four-float tuples, from the exact sample-centre mapping
        """
        result = []
        for column in range(OUTPUT_WIDTH):
            index = int(Fraction(2 * column + 1, 2) * source_width / output_width)
            index = min(max(index, 0), source_width - 1)
            result.append(source_texel(index, words))
        return result

    def test_bypass_returns_source_texel_with_valid_and_invalid_setup(self):
        """With version 2 or an invalid version 1014, bypass returns the stored texel."""
        for name in PASSES:
            for version in (2.0, 1014.0):
                words = self.words(version)
                with self.subTest(pass_=name, version=version):
                    actual = self.run_pass(name, words, OUTPUT_WIDTH, OUTPUT_WIDTH, bypass=1.0)
                    self.assertEqual(actual, self.expected(words, OUTPUT_WIDTH, OUTPUT_WIDTH))

    def test_bypass_passes_texels_past_the_stored_data(self):
        """A source wider than the stored data returns the texels beyond it, not zeros."""
        for name in PASSES:
            words = self.words(2.0)
            with self.subTest(pass_=name):
                actual = self.run_pass(name, words, 20, OUTPUT_WIDTH, bypass=1.0)
                assert_texels_close(self, actual, self.expected(words, 20, OUTPUT_WIDTH))
                self.assertNotEqual(actual[-1], (0.0, 0.0, 0.0, 0.0))

    def test_bypass_maps_wider_and_narrower_sources(self):
        """Each output column reads source column floor((x + 0.5) * source / output)."""
        for name in PASSES:
            words = self.words(2.0)
            for source_width in (5, 11, 20):
                with self.subTest(pass_=name, source=source_width):
                    actual = self.run_pass(name, words, source_width, OUTPUT_WIDTH, bypass=1.0)
                    assert_texels_close(self, actual, self.expected(words, source_width, OUTPUT_WIDTH))

    def test_invalid_setup_is_diagnostic_without_bypass(self):
        """The same invalid setup makes the normal path magenta, so the bypass is what differs."""
        words = self.words(1014.0)
        actual = self.run_pass("display-clamp-rgb.slang", words, OUTPUT_WIDTH, OUTPUT_WIDTH, bypass=0.0)
        # Magenta replaces the colour only; each column keeps its input alpha.
        self.assertEqual(actual, [(1.0, 0.0, 1.0, source_texel(column, words)[3])
                                  for column in range(OUTPUT_WIDTH)])


if __name__ == "__main__":
    unittest.main()
