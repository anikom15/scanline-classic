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

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class FamicomFunctionTests(unittest.TestCase):
    def test_famicom_monochrome_voltage_averages_waveform_and_emphasis(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'famicom-special.slang').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(shader, 'bool phase_gate_high('),
            shader_function(shader, 'float famicom_monochrome_voltage('),
        ))
        harness = r'''
#include <cmath>
#include <stdexcept>
float mod(float a,float b) { return a-b*std::floor(a/b); }
'''
        checks = r'''
int main() {
    auto check=[](float actual,float expected) {
        if (std::abs(actual-expected)>1e-6f) throw std::runtime_error("incorrect phase average");
    };
    check(famicom_monochrome_voltage(0,0,0,2,4,8),1);
    check(famicom_monochrome_voltage(0,2,0,2,4,8),40.0f/12.0f);
    check(famicom_monochrome_voltage(0,7,0,2,4,8),6);
    check(famicom_monochrome_voltage(14,7,0,2,4,8),1);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'famicom-monochrome.cpp'
            executable = Path(temp) / 'famicom-monochrome'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

