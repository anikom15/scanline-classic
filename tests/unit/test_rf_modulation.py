#
# Copyright (C) 2026 W. M. Martinez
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

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class RfModulationTests(unittest.TestCase):
    def test_negative_modulation_amplitude_and_round_trip(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        modulation = (ROOT / 'shaders' / 'include' / 'rf-modulation.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(modulation, 'float rf_cv_modulation_amplitude('),
            shader_function(modulation, 'float rf_cv_demodulate_amplitude('),
        ))
        harness = r'''
#include <cmath>
#include <stdexcept>
int main() {
    const float samples[] = {0.0f, 0.25f, 0.75f, 1.0f, 1.25f, -0.1f};
    for (float cv : samples) {
        float amplitude = rf_cv_modulation_amplitude(cv);
        if (std::abs(amplitude - (1.0f - 0.9f * cv)) > 1e-6f)
            throw std::runtime_error("incorrect negative modulation amplitude");
        if (std::abs(rf_cv_demodulate_amplitude(amplitude) - cv) > 1e-6f)
            throw std::runtime_error("RF-IQ modulation round trip failed");
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'rf-modulation.cpp'
            executable = Path(temp) / 'rf-modulation-test'
            source.write_text(functions + harness, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
