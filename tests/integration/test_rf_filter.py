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

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.generate_filter_taps import calculate_filter_taps
from shader_test_support import ROOT, shader_function


class RfFilterIntegrationTests(unittest.TestCase):
    def test_design_and_constant_signal(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        window = (include / 'window.inc').read_text(encoding='utf-8')
        rf_filter = (include / 'rf-filter.inc').read_text(encoding='utf-8')
        constants = []
        for name in ('IQ_RF_HAMMING_TRANSITION', 'IQ_RF_CONSUMER_SHELF_OFFSET_MHZ'):
            constants.append(re.search(r'^const float ' + name + r'\s*=.*;$',
                                       rf_filter, re.MULTILINE).group())
        cap = next(max(values.values()) for _, symbol, values in calculate_filter_taps(ROOT)
                   if symbol == 'IQ_RF_FILTER_MAX_TAPS')
        functions = '\n'.join((
            shader_function(window, 'float hamming('),
            shader_function(rf_filter, 'float iq_rf_taps('),
            shader_function(rf_filter, 'float iq_rf_tracking('),
            shader_function(rf_filter, 'vec2 iq_rf_kernel('),
            shader_function(rf_filter, 'bool rf_filter_design(').replace('out vec4 design', 'vec4& design'),
            shader_function(rf_filter, 'vec4 rf_filter_sample(').replace('.rg;', '.xy();'),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::abs;
using std::ceil;
using std::cos;
using std::sin;
template <typename A, typename B> double max(A a, B b) { return std::max(double(a), double(b)); }
const float PI = 3.14159265359f;
const float EPS = 1.19209289551e-7f;
const float DSP_SD_IQ_WORKING_FS = 16.0e6f;
struct vec2 {
    float x, y;
    vec2(float a = 0) : x(a), y(a) {}
    vec2(float a, float b) : x(a), y(b) {}
    vec2& operator+=(vec2 other) { x += other.x; y += other.y; return *this; }
};
vec2 operator/(vec2 value, float divisor) { return vec2(value.x / divisor, value.y / divisor); }
struct vec4 {
    float x, y, z, w;
    vec4(float a = 0) : x(a), y(a), z(a), w(a) {}
    vec4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
    vec4(vec2 a, float c, float d) : x(a.x), y(a.y), z(c), w(d) {}
    vec2 xy() const { return vec2(x, y); }
};
using sampler2D = int;
int fetches = 0;
vec4 fetch_input_sample(sampler2D, vec2, float, float, float) {
    ++fetches;
    return vec4(1, 0, 0, 1);
}
'''
        checks = r'''
void require(bool condition) {
    if (!condition) throw std::runtime_error("RF filter regression");
}
int main() {
    vec2 upper(4.2f, 0.55f);
    for (int kind = 0; kind < 3; ++kind) {
        bool transmitter = kind != 0;
        bool vsb = kind == 2;
        vec4 design;
        require(rf_filter_design(upper, 0.75f, 0.5f, 50.0f, transmitter, vsb, design));
        require(design.z > 0.0f && design.w == float(vsb));
        vec4 result = rf_filter_sample(0, vec2(16, 8), vec2(2, 1), 16, 100, 1,
                                       design, upper, 0.75f, 50, transmitter);
        require(std::abs(result.x - 1.0f) < 1e-5f && std::abs(result.y) < 1e-5f);
        require(result.z == 0 && result.w == 1);

        fetches = 0;
        result = rf_filter_sample(0, vec2(16, 8), vec2(0, 0), 16, 100, 0,
                                  design, upper, 0.75f, 50, transmitter);
        require(result.x == 1 && result.y == 0 && result.z == 1 && result.w == 1 && fetches == 0);
        result = rf_filter_sample(0, vec2(16, 8), vec2(4, 6), 16, 100, 1,
                                  design, upper, 0.75f, 50, transmitter);
        require(result.x == 0 && result.y == 0 && result.z == 0 && result.w == 0 && fetches == 0);
    }
    vec4 design;
    require(!rf_filter_design(vec2(0.75f, 0.55f), 0.75f, 0.5f, 50, true, false, design));
    require(design.x == 0 && design.y == 0 && design.z == 0 && design.w == 0);
    require(!rf_filter_design(vec2(4.2f, 0.24f), 0.75f, 0.5f, 50, true, false, design));
    require(!rf_filter_design(vec2(7.9f, 0.55f), 0.75f, 0.5f, 50, true, false, design));
    require(!rf_filter_design(upper, 0.75f, 0.5f, 101, true, false, design));
    require(rf_filter_design(upper, 0.75f, 0.5f, 101, false, false, design));
    require(rf_filter_design(upper, 0.75f, 0.5f, 101, true, true, design));
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'rf-filter.cpp'
            executable = Path(temp) / 'rf-filter-test'
            source.write_text(harness + '\n'.join(constants) +
                              f'\nconst int IQ_RF_FILTER_MAX_TAPS = {cap};\n' +
                              functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
