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

import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.rf_taps import RF_REGION_SETS
from shader_test_support import ROOT, shader_function

RF_SET = {region.name: index for index, region in enumerate(RF_REGION_SETS)}


class RegionSelectionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('g++')
        if compiler is None:
            raise unittest.SkipTest('g++ is required to exercise shader functions')
        region_source = (ROOT / 'shaders' / 'include' / 'region-select.inc').read_text(encoding='utf-8')
        rf_source = (ROOT / 'shaders' / 'include' / 'rf-region.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(region_source, 'float region_resolve_525('),
            shader_function(region_source, 'float region_resolve_625('),
            shader_function(region_source, 'float region_display_carrier_mode('),
            shader_function(region_source, 'float region_color_lock('),
            shader_function(region_source, 'float region_default_decoder_setup('),
            shader_function(region_source, 'float region_resolve_decoder_setup('),
            shader_function(region_source, 'float region_resolve_encoder_setup('),
            shader_function(region_source, 'float region_resolve_colorimetry('),
            shader_function(region_source, 'float region_resolve_conversion_weight('),
            shader_function(rf_source, 'int rf_region_filter_set('),
        ))
        rf_sets = ''.join(f'const int IQ_RF_SET_{name} = {index};\n' for name, index in RF_SET.items())
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        source = Path(temporary.name) / 'region-selection.cpp'
        cls.executable = Path(temporary.name) / 'region-selection'
        source.write_text(r'''
#include <cmath>
#include <iostream>
using std::abs;
bool isinf(float value) { return std::isinf(value); }
float uintBitsToFloat(unsigned int bits) {
    union { unsigned int integer; float floating; } value;
    value.integer = bits;
    return value.floating;
}
#define OPTION_DEFAULT_REGION_525 1
#define OPTION_DEFAULT_REGION_625 5
''' + rf_sets + functions + r'''
int main() {
    float fps, region_525, region_625, carrier;
    while (std::cin >> fps >> region_525 >> region_625 >> carrier) {
        std::cout << region_resolve_decoder_setup(0.0f, fps, region_525) << ' '
                  << region_resolve_encoder_setup(0.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(0.0f, fps, region_525) << ' '
                  << region_resolve_decoder_setup(1.0f, fps, region_525) << ' '
                  << region_resolve_decoder_setup(2.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(5.0f, fps, region_525) << ' '
                  << rf_region_filter_set(fps, region_625) << ' '
                  << region_resolve_encoder_setup(1.0f, fps, region_525) << ' '
                  << region_resolve_encoder_setup(2.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(1.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(2.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(3.0f, fps, region_525) << ' '
                  << region_resolve_colorimetry(4.0f, fps, region_525) << ' '
                  << region_display_carrier_mode(fps, region_525, region_625) << ' '
                  << region_color_lock(carrier, fps, region_525, region_625) << ' '
                  << region_resolve_conversion_weight(fps, 0.8f, 0.2f) << '\n';
    }
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(cls.executable)], check=True)

    def test_display_and_rf_defaults_follow_region_selection(self):
        M, BG, H, I, DK = (RF_SET[name] for name in ('M_N', 'B_G', 'H', 'I', 'D_K'))
        nan = math.nan
        cases = [
            (60, 0, 0, (1, 1, 1, 0, 1, 4, M)),
            (60, 1, 0, (0, 0, 2, 0, 1, 4, M)),
            (60, 2, 0, (1, 1, 1, 0, 1, 4, M)),
            (60, 3, 0, (0, 0, 1, 0, 1, 4, M)),
            (50, 0, 0, (0, 0, 3, 0, 1, 4, DK)),
            (50, 0, 1, (0, 0, 3, 0, 1, 4, BG)),
            (50, 0, 2, (0, 0, 3, 0, 1, 4, I)),
            (50, 0, 3, (0, 0, 3, 0, 1, 4, BG)),
            (50, 0, 4, (0, 0, 3, 0, 1, 4, H)),
            (50, 0, 5, (0, 0, 3, 0, 1, 4, M)),
            (50, 0, 6, (0, 0, 3, 0, 1, 4, DK)),
            (0, 0, 0, (nan, nan, nan, 0, 1, 4, -1)),
            (60, 4, 0, (nan, nan, nan, 0, 1, 4, M)),
            (50, 0, 7, (0, 0, 3, 0, 1, 4, -1)),
        ]
        result = subprocess.run(
            [str(self.executable)],
            input=''.join(f'{fps} {region_525} {region_625} 0\n'
                          for fps, region_525, region_625, _ in cases),
            capture_output=True, text=True, check=True,
        )
        rows = [[float(value) for value in line.split()] for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(cases))
        for row, (fps, region_525, region_625, expected) in zip(rows, cases):
            with self.subTest(fps=fps, region_525=region_525, region_625=region_625):
                self.assertEqual(row[7:13], [0, 1, 0, 1, 2, 3])
                for actual, wanted in zip(row, expected):
                    if math.isnan(wanted):
                        self.assertTrue(math.isnan(actual))
                    else:
                        self.assertAlmostEqual(actual, wanted, places=5)
                expected_weight = math.nan if fps <= 0 else (0.8 if fps > 55 else 0.2)
                if math.isnan(expected_weight):
                    self.assertTrue(math.isnan(row[-1]))
                else:
                    self.assertAlmostEqual(row[-1], expected_weight, places=5)

    def test_color_lock_and_source_follow_at_region_boundaries(self):
        cases = []
        for fps, r525, r625, nominal in (
            (60, 1, 0, 3579545), (60, 2, 0, 3579545), (60, 3, 0, 3575611),
            (50, 0, 1, 4433619), (50, 0, 2, 4433619),
            (50, 0, 3, 4433619), (50, 0, 4, 4433619),
            (50, 0, 5, 3582056.25), (50, 0, 6, 4433619),
        ):
            for offset, expected in ((-1001, 0), (-1000, 1), (0, 1), (1000, 1), (1001, 0)):
                cases.append((fps, r525, r625, nominal + offset, expected))
            cases.append((fps, r525, r625, 0, 0))
        cases.extend(((60, 4, 0, 3579545, math.nan), (50, 0, 7, 4433618.75, math.nan),
                      (0, 0, 0, 3579545, math.nan), (60, 1, 0, -1, math.nan)))
        result = subprocess.run(
            [str(self.executable)],
            input=''.join(f'{fps} {r525} {r625} {hz}\n' for fps, r525, r625, hz, _ in cases),
            capture_output=True, text=True, check=True,
        )
        rows = [line.split() for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(cases))
        for row, (fps, r525, r625, hz, expected) in zip(rows, cases):
            with self.subTest(fps=fps, region_525=r525, region_625=r625, carrier=hz):
                lock = float(row[-2])
                if math.isnan(expected):
                    self.assertTrue(math.isnan(lock))
                else:
                    self.assertEqual(float(row[-3]), -1)
                    self.assertEqual(lock, expected)

