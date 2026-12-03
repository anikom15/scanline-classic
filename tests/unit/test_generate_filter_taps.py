#
# Copyright (C) 2025-2026 W. M. Martinez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import cmath
import math
import unittest

from scripts.generate_filter_taps import (
    _butterworth_taps,
    _gaussian_taps,
    _iq_hilbert_coefficients,
    _kaiser_taps,
    _number_expression,
    _sigma,
)


class FilterTapFunctionTests(unittest.TestCase):
    def test__number_expression_accepts_arithmetic(self):
        self.assertEqual(_number_expression('-(2 + 3) * 4 / 2'), -10)

    def test__number_expression_rejects_other_expressions(self):
        for expression in ('2 ** 3', 'value', 'True', 'abs(1)'):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                _number_expression(expression)

    def test__sigma_validates_cutoff_and_attenuation(self):
        self.assertAlmostEqual(_sigma(0.6e6, 30), 6.971784126536267e-7)
        self.assertEqual(_sigma(0.6e6, 0), 0)
        with self.assertRaises(ValueError):
            _sigma(0, 30)

    def test__gaussian_taps_returns_centered_odd_length(self):
        self.assertEqual(_gaussian_taps(1e-6, 10e6, math.exp(-0.5)), 21)

    def test__butterworth_taps_reference_and_invalid_cutoff(self):
        self.assertEqual(_butterworth_taps(
            0.6e6, 30.0, 32.0e6, 0.01, 1.19209289551e-7,
            guarded_sigma=True, clamp_cutoff=False), 124)
        with self.assertRaises(ValueError):
            _butterworth_taps(20e6, 3, 32e6, 0.01, 1e-7,
                              guarded_sigma=True, clamp_cutoff=False)

    def test__kaiser_taps_reference_and_invalid_inputs(self):
        self.assertEqual(_kaiser_taps(32e6, 0.5e6, 40), 143)
        for transition, attenuation in ((0, 40), (0.5e6, 8)):
            with self.subTest(transition=transition, attenuation=attenuation), self.assertRaises(ValueError):
                _kaiser_taps(32e6, transition, attenuation)

    def test__iq_hilbert_coefficients_quadrature_and_dc(self):
        coefficients = _iq_hilbert_coefficients(0.01)
        omega = math.pi / 4
        response = sum(value * cmath.exp(-1j * omega * offset)
                       for offset, value in coefficients.items())
        self.assertLess(abs(response + 1j), 0.01)
        self.assertAlmostEqual(sum(coefficients.values()), 0.0, places=12)


if __name__ == '__main__':
    unittest.main()
