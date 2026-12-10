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


class RfFrameTests(unittest.TestCase):
    def test_rf_frame_packed_domains_and_capacity(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        frame = (include / 'rf-frame.inc').read_text(encoding='utf-8')
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        storage = (include / 'contract-storage.inc').read_text(encoding='utf-8')
        structure = 'struct RfFrame' + frame.split('struct RfFrame', 1)[1].split('};', 1)[0] + '};'
        functions = '\n'.join((
            shader_function(contract, 'float contract_data_length('),
            shader_function(contract, 'float contract_pixel_packed_width('),
            shader_function(storage, 'bool contract_pixel_texture_fits('),
            shader_function(frame, 'RfFrame rf_frame('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil;
using std::exp2;
using std::log2;
using std::sqrt;
using uint = unsigned int;
template <typename A, typename B> double max(A a, B b) { return std::max(double(a), double(b)); }
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
};
const float DSP_SD_WORKING_FS = 32.0e6f;
const float DSP_SD_IQ_WORKING_FS = DSP_SD_WORKING_FS / 2.0f;
double contract_working_frame_width(int mode, float rate) {
    if (mode != 3 || rate != 32.0f) throw std::runtime_error("incorrect mode or rate");
    return 10.0;
}
float contract_frame_height(int mode, float height, uint frame, float odd) {
    if (mode != 3 || height != 240 || frame != 7 || odd != 1)
        throw std::runtime_error("incorrect timing inputs");
    return 10.0f;
}
float timing_profile_storage_length(int mode, float height, uint frame, float odd,
                                    double width, float nominal) {
    if (mode != 3 || height != 240 || frame != 7 || odd != 1 || width != 10 || nominal != 100)
        throw std::runtime_error("incorrect storage inputs");
    return 101.0f;
}
'''
        checks = r'''
int main() {
    for (int input_iq = 0; input_iq < 2; ++input_iq) {
        for (int output_iq = 0; output_iq < 2; ++output_iq) {
            float source_width = input_iq ? 8 : 16;
            float output_width = output_iq ? 8 : 16;
            RfFrame g = rf_frame(3, vec2(320, 240), vec2(source_width, 7),
                                       vec2(output_width, 7), 7, 1, input_iq, output_iq);
            if (g.cv_length != 101 || g.iq_length != 51 || g.cv_width != 16 ||
                g.iq_width != 8 || g.texture_fits != 1)
                throw std::runtime_error("incorrect packed frame");
            g = rf_frame(3, vec2(320, 240), vec2(source_width - 1, 7),
                            vec2(output_width, 7), 7, 1, input_iq, output_iq);
            if (g.texture_fits != 0) throw std::runtime_error("undersized source accepted");
            g = rf_frame(3, vec2(320, 240), vec2(source_width, 7),
                            vec2(output_width, 6), 7, 1, input_iq, output_iq);
            if (g.texture_fits != 0) throw std::runtime_error("undersized output accepted");
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'rf-frame.cpp'
            executable = Path(temp) / 'rf-frame-test'
            source.write_text(harness + structure + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
