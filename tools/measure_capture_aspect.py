#!/usr/bin/env python3
"""Measure the drawn aspect ratio of an arcade capture from the fixture's grid.

The capture may overscan: only the grid lines in the middle half of the picture are used, so the
border does not have to be visible. Render the capture with deflection, screen angles and magnetic
correction at zero, so that the grid lines are straight. The preset's sizes stay as they are.

The fixture's grid cells are square in source pixels. With a cell of `step` pixels drawn every
`pitch_x` by `pitch_y` screen pixels, a whole source of `width` by `height` pixels is drawn with
the aspect ratio `(pitch_x * width) / (pitch_y * height)`.

Usage: measure_capture_aspect.py FIXTURE CAPTURE [--aspect RATIO] [--tolerance FRACTION]
"""
import argparse
import sys

import numpy as np
from PIL import Image

# A grid line is at least this fraction of lit pixels along its whole length.
FIXTURE_LINE_FILL = 0.8
# Runs of bright samples closer than this belong to one line split by scanlines or the mask.
MERGE_GAP = 3
# Line spacings may differ from a whole number of pitches by this fraction of one pitch.
SPACING_TOLERANCE = 0.15
# The percentile across the band that a line must reach. A line crosses the whole band, while the
# circle and the other direction's lines cover only a small part of it. Scanline gaps dash the
# vertical lines, so columns take a high percentile. Horizontal lines are unbroken but faint in an
# interlaced field, so rows take the median, which the flat top of the circle does not reach.
COLUMN_PERCENTILE = 75
ROW_PERCENTILE = 50


def load_luma(path):
    """Load an image as a luma array.

    Args:
        path: Image file path.

    Returns:
        A float array of shape (rows, columns) with values from 0 to 1.
    """
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=float) / 255.0
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def fixture_grid_step(luma):
    """Return the grid cell size of a fixture, in source pixels.

    Args:
        luma: Fixture luma array.

    Returns:
        The most common spacing of the vertical grid lines.

    Raises:
        ValueError: If the fixture has fewer than three vertical lines.
    """
    lit = luma > 0.2
    columns = np.flatnonzero(lit.mean(axis=0) > FIXTURE_LINE_FILL)
    spacing = np.diff(columns)
    spacing = spacing[spacing > 1]
    if spacing.size < 2:
        raise ValueError("the fixture has no grid")
    return int(np.bincount(spacing).argmax())


def line_centers(profile):
    """Return the centers of the bright lines in a one-dimensional profile.

    Args:
        profile: Brightness at each position.

    Returns:
        A float array of line centers, each weighted by the brightness above the threshold. The
        threshold is halfway between the lowest and highest value.
    """
    threshold = (profile.min() + profile.max()) / 2.0
    positions = np.flatnonzero(profile > threshold)
    if positions.size == 0:
        return np.zeros(0)
    groups = np.split(positions, np.flatnonzero(np.diff(positions) > MERGE_GAP) + 1)
    return np.array([np.average(group, weights=profile[group] - threshold) for group in groups])


def line_pitch(centers):
    """Fit the spacing of evenly spaced lines, allowing for missed lines.

    Args:
        centers: Line centers in ascending order.

    Returns:
        The spacing in pixels.

    Raises:
        ValueError: If there are fewer than three lines, or they are not evenly spaced.
    """
    if len(centers) < 3:
        raise ValueError("fewer than three grid lines found")
    spacing = np.diff(centers)
    cells = spacing / np.median(spacing)
    steps = np.rint(cells)
    if np.any(steps < 1) or np.any(np.abs(cells - steps) > SPACING_TOLERANCE):
        raise ValueError("the lines found are not evenly spaced")
    index = np.concatenate(([0.0], np.cumsum(steps)))
    return float(np.polyfit(index, centers, 1)[0])


def grid_pitch(capture):
    """Return the grid pitch of a capture in both directions, from its middle half.

    Args:
        capture: Capture luma array, rendered with straight grid lines.

    Returns:
        A tuple `(pitch_x, pitch_y)` in screen pixels.

    Raises:
        ValueError: If either direction has no evenly spaced grid.
    """
    rows, columns = capture.shape
    band = capture[rows // 4:rows * 3 // 4, columns // 4:columns * 3 // 4]
    pitch_x = line_pitch(line_centers(np.percentile(band, COLUMN_PERCENTILE, axis=0)))
    pitch_y = line_pitch(line_centers(np.percentile(band, ROW_PERCENTILE, axis=1)))
    return pitch_x, pitch_y


def main(argv=None):
    """Measure a capture and compare it with the expected aspect ratio.

    Args:
        argv: Command line arguments, or None to use `sys.argv`.

    Returns:
        0 when the error is within the tolerance, otherwise 1.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("fixture")
    parser.add_argument("capture")
    parser.add_argument("--aspect", type=float, default=4.0 / 3.0, help="expected ratio")
    parser.add_argument("--tolerance", type=float, default=0.01, help="allowed fraction of error")
    args = parser.parse_args(argv)

    fixture = load_luma(args.fixture)
    height, width = fixture.shape
    step = fixture_grid_step(fixture)
    pitch_x, pitch_y = grid_pitch(load_luma(args.capture))
    ratio = (pitch_x * width) / (pitch_y * height)
    error = ratio / args.aspect - 1.0
    print(f"ratio {ratio:.4f} error {error * 100:+.2f}% "
          f"pixels per source line {pitch_y / step:.2f}")
    return 0 if abs(error) <= args.tolerance else 1


if __name__ == "__main__":
    sys.exit(main())
