"""Check that the SD display pipelines leave room for scanline gaps."""

import json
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


if __name__ == "__main__":
    unittest.main()
