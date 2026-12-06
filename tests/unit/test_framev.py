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


class FrameVTests(unittest.TestCase):
    def test_debug_zero_blank_weight(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        source = (ROOT / 'shaders' / 'framev.slang').read_text(encoding='utf-8')
        defines = source[source.index('#ifdef OPTION_DEBUG\n#define SCANLINE_BLANK_WEIGHT'):
                         source.index('// Subframe support')]
        functions = '\n'.join((
            shader_function(source, 'float compute_blank_mix('),
            shader_function(source, 'float average_signal_gain('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::min;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
float clamp(float x, float lo, float hi) { return std::max(lo, std::min(x, hi)); }
struct FrameVState {
    float num_blanks, is_odd_blanks, line_period, is_interlaced, effective_double_refresh;
};
struct Config {
    float SCANLINE_BLANK_WEIGHT = 75.0f;
#ifdef OPTION_DEBUG
    float DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 0.0f;
#endif
} config;
#define HAS_SUBFRAMES false
'''
        checks = r'''
void expect_close(float actual, float expected) {
    if (std::abs(actual - expected) > 0.00001f)
        throw std::runtime_error("unexpected blank mix or signal gain");
}
int main() {
    FrameVState state{3.0f, 1.0f, 4.0f, 0.0f, 0.0f};
    expect_close(compute_blank_mix(1.0f, 4.0f, state), 0.5625f);
    expect_close(compute_blank_mix(2.0f, 4.0f, state), 1.125f);
    expect_close(average_signal_gain(state), 0.4375f);
#ifdef OPTION_DEBUG
    config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 1.0f;
    expect_close(compute_blank_mix(1.0f, 4.0f, state), 0.0f);
    expect_close(compute_blank_mix(2.0f, 4.0f, state), 0.0f);
    expect_close(average_signal_gain(state), 1.0f);
    config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 0.0f;
    expect_close(average_signal_gain(state), 0.4375f);
#endif
    state.is_interlaced = 1.0f;
    state.effective_double_refresh = 1.0f;
    expect_close(average_signal_gain(state), 1.0f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'framev.cpp'
            executable = Path(temp) / 'framev-test'
            cpp.write_text(harness + defines + functions + checks, encoding='utf-8')
            for debug in (False, True):
                command = [compiler, '-std=c++17', '-O0', str(cpp), '-o', str(executable)]
                if debug:
                    command.insert(1, '-DOPTION_DEBUG')
                subprocess.run(command, check=True)
                subprocess.run([str(executable)], check=True)
