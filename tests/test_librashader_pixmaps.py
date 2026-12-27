"""Tests for the static librashader pixmap generator."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import generate_librashader_pixmaps as pixmaps


class LibrashaderPixmapTests(unittest.TestCase):
    """Exercise fixture path mapping and safe image generation."""

    def setUp(self):
        """Create a small PC Engine timing profile in a temporary repository."""
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / pixmaps.SOURCE_IMAGE
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"triangle")
        timing = {
            "profiles": [{
                "id": 6,
                "name": "pcengine",
                "modes": [{"name": "line262"}, {"name": "line263"}],
                "output_modes": [{
                    "size": [282, 242],
                    "timing_modes": ["line262", "line263"],
                }],
            }],
        }
        timing_path = self.root / pixmaps.TIMING_PROFILES
        timing_path.parent.mkdir(parents=True)
        timing_path.write_text(json.dumps(timing), encoding="utf-8")
        base = self.root / pixmaps.SYSTEM_PARAMETERS / "pce" / "base.json"
        base.parent.mkdir(parents=True)
        base.write_text(
            json.dumps({"parameters": {"TIMING_PROFILE": 6.0}}),
            encoding="utf-8",
        )

    def tearDown(self):
        """Remove the temporary repository."""
        self.temporary.cleanup()

    def test_jobs_use_harness_system_and_fixture_names(self):
        """Map a profile ID to its configured system and exact mode dimensions."""
        jobs = pixmaps.pixmap_jobs(self.root)
        self.assertEqual(
            [job[0].relative_to(self.root) for job in jobs],
            [
                pixmaps.PIXMAP_ROOT / "pce" / "line262_282x242.png",
                pixmaps.PIXMAP_ROOT / "pce" / "line263_282x242.png",
            ],
        )

    def test_conversion_uses_lanczos_exact_size_and_keeps_valid_png(self):
        """Invoke ImageMagick without a shell and verify the generated size."""
        destination = (
            self.root / pixmaps.PIXMAP_ROOT / "pce" / "line262_282x242.png"
        )
        png_header = (
            b"\x89PNG\r\n\x1a\n"
            + (13).to_bytes(4, "big")
            + b"IHDR"
            + (282).to_bytes(4, "big")
            + (242).to_bytes(4, "big")
        )

        def write_output(command, **kwargs):
            """Write a size-bearing PNG header at ImageMagick's output path."""
            Path(command[-1]).write_bytes(png_header)

        with mock.patch.object(pixmaps.subprocess, "run", side_effect=write_output) as run:
            pixmaps.convert_fixture("magick.exe", self.source, destination, 282, 242)

        self.assertEqual(destination.read_bytes(), png_header)
        command = run.call_args.args[0]
        self.assertEqual(command[0], "magick.exe")
        self.assertIn("-filter", command)
        self.assertIn("Lanczos", command)
        self.assertIn("282x242!", command)
        self.assertTrue(run.call_args.kwargs["check"])


if __name__ == "__main__":
    unittest.main()
