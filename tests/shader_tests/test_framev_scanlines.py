"""Check the framev line scale and scanline gap weighting."""

import json
import math
import os
import struct
import unittest

from harness import vulkan_compute

SD_PIPELINES = ("crt-rgb-sd", "crt-yc-sd", "crt-cv-sd")


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFrameVScanlineTests(unittest.TestCase):
    """Run framev_state() over every catalog output mode."""

    def test_sd_pipeline_line_scale(self):
        """Progressive content is doubled and interlaced content fits once."""
        presetdata = vulkan_compute.ROOT / "presetdata"
        profiles = json.loads((presetdata / "timing-profiles.json")
                              .read_text(encoding="utf-8"))["profiles"]
        rows = {}
        for name in SD_PIPELINES:
            pipeline = json.loads((presetdata / "pipelines" / "disp" / f"{name}.json")
                                  .read_text(encoding="utf-8"))
            rows[name] = pipeline["options"]["frame"]["scale"][1]

        cases = []
        mode_index = 0
        for profile in profiles:
            for mode in profile["modes"]:
                mode_index += 1
                heights = {output["size"][1] for output in profile["output_modes"]
                           if mode["name"] in output["timing_modes"]}
                for height in sorted(heights):
                    for frame in (0, 1):
                        for name in SD_PIPELINES:
                            cases.append(((name, profile["name"], mode["name"], height, frame),
                                          (mode_index, height, frame, rows[name])))

        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "framev-scale.comp",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])
        values = [float(value) for _, request in cases for value in request]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), len(cases))

        scans = set()
        for (case, _), (interlaced, full_height, scale, period) in zip(
                cases, struct.iter_unpack("<4f", output)):
            with self.subTest(case=case):
                scans.add(interlaced)
                self.assertEqual((scale, period), (1.0, 2.0) if interlaced else (2.0, 2.0),
                                 f"full height {full_height}")
                self.assertLessEqual(full_height * scale, rows[case[0]])
        self.assertEqual(scans, {0.0, 1.0})

    def test_blank_rows_match_the_reported_gain(self):
        """Rows never go negative and together emit the light the make-up gain assumes."""
        cases = [(rows, weight, row) for rows in range(1, 9) for weight in (0.0, 75.0, 100.0)
                 for row in range(rows)]
        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "framev-row-gain.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])
        values = [float(value) for case in cases for value in (*case, 0)]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), len(cases))

        emitted, reported = {}, {}
        for (rows, weight, row), (gain, average, _, _) in zip(
                cases, struct.iter_unpack("<4f", output)):
            with self.subTest(rows=rows, weight=weight, row=row):
                expected = 1.0 if row == 0 else 1.0 - weight / 100.0
                self.assertAlmostEqual(gain, expected, places=6)
            emitted.setdefault((rows, weight), []).append(gain)
            reported[rows, weight] = average
        for key, gains in emitted.items():
            with self.subTest(rows_and_weight=key):
                self.assertAlmostEqual(sum(gains) / len(gains), reported[key], places=6)

    def test_make_up_gain_limit(self):
        """Gains to two are kept; above, the range runs from a hard limit to the full gain."""
        # required gain, range percent, expected gain
        cases = [(gain, percent, gain) for gain in (1.0, 1.6, 2.0) for percent in (0.0, 50.0, 100.0)]
        for gain in (3.0, 4.0, 8.0):
            cases += [(gain, 0.0, 2.0), (gain, 100.0, gain)]
            for percent, headroom in ((25.0, 2.0 / 3.0), (50.0, 2.0), (75.0, 6.0)):
                cases.append((gain, percent, 2.0 + headroom * math.tanh((gain - 2.0) / headroom)))
        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "framev-limited-gain.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])
        values = [value for gain, percent, _ in cases for value in (gain, percent, 0.0, 0.0)]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), len(cases))

        for (gain, percent, expected), result in zip(cases, struct.iter_unpack("<4f", output)):
            with self.subTest(gain=gain, percent=percent):
                self.assertAlmostEqual(result[0], expected, places=4)


if __name__ == "__main__":
    unittest.main()
