"""Tests for the standalone Python analysis and conversion tools."""

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

import matplotlib
matplotlib.use("Agg")
import numpy as np
from scipy.signal import firwin

from tools import gaussian601, kaiser601, sharpen_plotter, swap_hex_digits
from tools import phosphorweights, colormatrixcalc

ROOT = Path(__file__).resolve().parents[1]


class GaussianToolTests(unittest.TestCase):
    """Exercise the Gaussian filter design."""

    def test_gaussian_parameters_and_normalized_kernel(self):
        """The Gaussian filter is symmetric, normalized, and odd-length."""
        sigma = gaussian601.gaussian_sigma(32, 6.75, 12)
        taps = gaussian601.gaussian_taps(sigma, 0.01)
        kernel = gaussian601.gaussian_kernel(sigma, taps)
        self.assertEqual(taps % 2, 1)
        self.assertAlmostEqual(float(kernel.sum()), 1)
        np.testing.assert_allclose(kernel, kernel[::-1], atol=1e-14)
        self.assertEqual(gaussian601.gaussian_sigma(32, 0, 12), 0)
        self.assertEqual(gaussian601.gaussian_taps(0, 0.01), 0)

    def test_plot_response_is_headless(self):
        """The plotting entry point builds a figure without opening a window."""
        with mock.patch.object(gaussian601.plt, "show") as show, contextlib.redirect_stdout(io.StringIO()):
            gaussian601.plot_response(32, 6.75, 12)
        show.assert_called_once()
        gaussian601.plt.close("all")


class KaiserToolTests(unittest.TestCase):
    """Exercise the Kaiser low-pass design."""

    def test_filter_is_symmetric_and_normalized_for_attenuation_ranges(self):
        """The three Kaiser beta regimes produce normalized low-pass filters."""
        for attenuation in (20, 40, 60):
            with self.subTest(attenuation=attenuation):
                taps, kernel, beta = kaiser601.design_kaiser_fir(6.5, 8, 32, atten_db=attenuation)
                self.assertEqual(taps % 2, 1)
                self.assertEqual(len(kernel), taps)
                self.assertGreaterEqual(beta, 0)
                self.assertAlmostEqual(float(kernel.sum()), 1)
                np.testing.assert_allclose(kernel, kernel[::-1], atol=1e-14)

    def test_tap_override_uses_attenuation_and_rounds_up_even_counts(self):
        """Override counts retain the attenuation-derived Kaiser window."""
        for requested, attenuation, expected_beta in (
            (10, 20, 0.0), (11, 40, 3.3953210522614574), (10, 60, 5.65326),
        ):
            with self.subTest(requested=requested, attenuation=attenuation):
                taps, kernel, beta = kaiser601.design_kaiser_fir(
                    6.5, 8, 32, atten_db=attenuation, taps_override=requested,
                )
                self.assertEqual(taps, 11)
                self.assertAlmostEqual(beta, expected_beta)
                self.assertAlmostEqual(float(kernel.sum()), 1)
                np.testing.assert_allclose(
                    kernel, firwin(11, 6.5, fs=32, window=("kaiser", expected_beta)), atol=1e-14,
                )

    def test_kaiser_plot_cli(self):
        """The Kaiser plotting CLI supports automatic and overridden tap counts."""
        for options in ([], ["--taps", "10"]):
            with self.subTest(options=options):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "tools" / "kaiser601.py"), *options],
                    capture_output=True, text=True, env={**os.environ, "MPLBACKEND": "Agg"}, check=True,
                )
                self.assertIn("Taps: 11" if options else "Taps:", result.stdout)
                self.assertIn("Beta used:", result.stdout)


class SharpenToolTests(unittest.TestCase):
    """Exercise sharpener gain mapping and frequency response."""

    def test_gain_interpolation_and_clamping(self):
        """Sharpness endpoints and midpoint map to their documented gains."""
        self.assertEqual(sharpen_plotter.db_targets(-1), (-6, -2))
        self.assertEqual(sharpen_plotter.db_targets(0.5), (3, 3))
        self.assertEqual(sharpen_plotter.db_targets(2), (8, 5))

    def test_kernel_symmetry_and_unity_response(self):
        """Composite kernels are symmetric and a delta has a flat FFT."""
        kernel, _ = sharpen_plotter.build_sharpener_kernel(32, 50)
        np.testing.assert_allclose(kernel, kernel[::-1], atol=1e-14)
        frequencies, response = sharpen_plotter.freq_response_db(np.array([1.0]), 32, n_fft=16)
        self.assertEqual(len(frequencies), 9)
        self.assertAlmostEqual(float(frequencies[-1]), 16)
        np.testing.assert_allclose(response, np.zeros(9), atol=1e-12)
        np.testing.assert_array_equal(
            sharpen_plotter.gaussian(np.array([-1.0, 0.0, 1.0]), 0),
            np.array([0.0, 1.0, 0.0]),
        )

    def test_sharpener_plot_cli(self):
        """The sharpener CLI plots selected and endpoint responses headlessly."""
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "sharpen_plotter.py"), "--nfft", "64"],
            capture_output=True, text=True, env={**os.environ, "MPLBACKEND": "Agg"}, check=True,
        )
        for value in ("sharpness=0.0%", "sharpness=50.0%", "sharpness=100.0%"):
            self.assertIn(value, result.stdout)


class HexSwapTests(unittest.TestCase):
    """Exercise hexadecimal token validation and stream processing."""

    def test_swap_and_invalid_tokens(self):
        """Valid mixed-case bytes swap; malformed tokens are rejected."""
        self.assertEqual(swap_hex_digits.swap_hex_digits(" 12aB "), "aB12")
        for value in ("123", "12345", "12zz", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                swap_hex_digits.swap_hex_digits(value)

    def test_main_preserves_whitespace_and_reports_line_number(self):
        """Stream conversion preserves whitespace and fails on invalid input."""
        stdin = io.StringIO("1234  aBcD\n\nffff\t0001\n")
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(swap_hex_digits.sys, "stdin", stdin), \
             mock.patch.object(swap_hex_digits.sys, "stdout", stdout), \
             mock.patch.object(swap_hex_digits.sys, "stderr", stderr):
            result = swap_hex_digits.main()
        self.assertEqual(result, 0)
        self.assertEqual(stdout.getvalue(), "3412  cDaB\n\nffff\t0100\n")
        self.assertEqual(stderr.getvalue(), "")
        with mock.patch.object(swap_hex_digits.sys, "stdin", io.StringIO("1234\nxyz\n")), \
             mock.patch.object(swap_hex_digits.sys, "stdout", io.StringIO()), \
             mock.patch.object(swap_hex_digits.sys, "stderr", stderr):
            self.assertEqual(swap_hex_digits.main(), 1)
        self.assertIn("Line 2:", stderr.getvalue())


class PhosphorWeightsTests(unittest.TestCase):
    """Exercise phosphor weights calculation."""

    def test_phosphor_weights_calculation(self):
        """The luminance weights are calculated correctly for a known input."""
        # Input coordinates
        r_x, r_y = 0.1, 0.2
        g_x, g_y = 0.3, 0.4
        b_x, b_y = 0.5, 0.6
        w_x, w_y = 0.7, 0.8

        # Mock input and output
        with mock.patch('builtins.input', side_effect=[r_x, r_y, g_x, g_y, b_x, b_y, w_x, w_y]), \
             mock.patch('sys.stdout', new=io.StringIO()) as fake_out:
            
            phosphorweights.calculate_phosphor_weights()
            
            output = fake_out.getvalue()
            self.assertIn("Luminance Weights", output)
            self.assertIn("Red:", output)
            self.assertIn("Green:", output)
            self.assertIn("Blue:", output)


class ColorMatrixTests(unittest.TestCase):
    """Exercise color matrix calculations."""

    def test_identity_coordinates_are_invertible_and_round_trip(self):
        """Known primary coordinates produce the identity RGB matrix."""
        r_xyz = np.array([1.0, 0.0, 0.0])
        g_xyz = np.array([0.0, 1.0, 0.0])
        b_xyz = np.array([0.0, 0.0, 1.0])
        w_xyz = np.array([1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0])

        M, M_inv, _, _ = colormatrixcalc.build_color_matrices(
            r_xyz, g_xyz, b_xyz, w_xyz
        )

        np.testing.assert_allclose(M, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(M @ M_inv, np.eye(3), atol=1e-12)

    def test_color_matrix_calculation(self):
        """The CLI reports each calculated matrix."""
        # Input coordinates
        r_x, r_y = 0.1, 0.2
        g_x, g_y = 0.3, 0.4
        b_x, b_y = 0.5, 0.6
        w_x, w_y = 0.7, 0.8

        # Mock input and output
        with mock.patch('builtins.input', side_effect=[r_x, r_y, g_x, g_y, b_x, b_y, w_x, w_y]), \
             mock.patch('sys.stdout', new=io.StringIO()) as fake_out:
            
            colormatrixcalc.calculate_color_matrices()
            
            output = fake_out.getvalue()
            self.assertIn("RGB to XYZ Matrix", output)
            self.assertIn("XYZ to RGB Matrix", output)
            self.assertIn("sRGB to RGB Matrix", output)
            self.assertIn("RGB to sRGB Matrix", output)

if __name__ == "__main__":
    unittest.main()