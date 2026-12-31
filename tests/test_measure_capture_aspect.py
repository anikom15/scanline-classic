"""Tests for the arcade capture aspect measurement tool."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from tools import measure_capture_aspect as measure


def _grid(width, height, pitch_x, pitch_y, origin_x=0, origin_y=0, thickness=3):
    """Draw white grid lines on black, every `pitch_x` by `pitch_y` pixels from the origin."""
    image = np.zeros((height, width))
    for x in range(origin_x, width, pitch_x):
        image[:, x:x + thickness] = 1.0
    for y in range(origin_y, height, pitch_y):
        image[y:y + thickness, :] = 1.0
    return image


class CaptureAspectTests(unittest.TestCase):
    """Exercise each step of the measurement with drawn images of known pitch."""

    def test_fixture_grid_step_is_the_cell_size(self):
        """A grid with an extra border line still reports the cell size."""
        fixture = _grid(320, 224, 16, 16, thickness=1)
        fixture[:, -1] = 1.0
        self.assertEqual(measure.fixture_grid_step(fixture), 16)
        with self.assertRaises(ValueError):
            measure.fixture_grid_step(np.zeros((32, 32)))

    def test_line_centers_merge_split_lines(self):
        """Gaps of a few samples inside a line do not make two lines."""
        profile = np.zeros(60)
        profile[[9, 11, 30, 31, 32, 50]] = 1.0
        np.testing.assert_allclose(measure.line_centers(profile), [10.0, 31.0, 50.0])
        self.assertEqual(measure.line_centers(np.zeros(10)).size, 0)

    def test_line_pitch_allows_a_missed_line(self):
        """A missing line counts as two cells, and uneven lines are rejected."""
        self.assertAlmostEqual(measure.line_pitch(np.array([10.0, 30.0, 70.0, 90.0])), 20.0)
        with self.assertRaises(ValueError):
            measure.line_pitch(np.array([10.0, 30.0]))
        with self.assertRaises(ValueError):
            measure.line_pitch(np.array([10.0, 30.0, 59.0, 90.0]))

    def test_grid_pitch_is_measured_without_the_border(self):
        """A picture larger than the capture still gives its pitch from the middle half."""
        capture = _grid(640, 480, 40, 30, origin_x=7, origin_y=11)
        pitch_x, pitch_y = measure.grid_pitch(capture)
        self.assertAlmostEqual(pitch_x, 40.0)
        self.assertAlmostEqual(pitch_y, 30.0)

    def test_load_luma_uses_rec709_weights(self):
        """Pure green has the green weight."""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "green.png"
            Image.new("RGB", (2, 2), (0, 255, 0)).save(path)
            np.testing.assert_allclose(measure.load_luma(path), 0.7152)

    def test_main_reports_the_source_aspect_and_fails_out_of_tolerance(self):
        """A 320x240 source drawn with square cells is 4:3, and 5:4 cells are not."""
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixture.png"
            good = Path(temporary) / "good.png"
            bad = Path(temporary) / "bad.png"
            for path, image in ((fixture, _grid(320, 240, 16, 16, thickness=1)),
                                (good, _grid(640, 480, 40, 40)),
                                (bad, _grid(640, 480, 50, 40))):
                Image.fromarray((image * 255).astype(np.uint8)).save(path)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(measure.main([str(fixture), str(good)]), 0)
                self.assertEqual(measure.main([str(fixture), str(bad)]), 1)
        self.assertIn("ratio 1.3333 error +0.00% pixels per source line 2.50", output.getvalue())


if __name__ == "__main__":
    unittest.main()
