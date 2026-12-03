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


class DacNoiseFunctionTests(unittest.TestCase):
    def test_compute_jitter_samples_percentage_rms(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        shader = (ROOT / 'shaders' / 'noise-dac.slang').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(random, 'uint hash_u32('),
            shader_function(random, 'float hash_float('),
            shader_function(random, 'vec2 box_muller('),
            shader_function(random, 'vec3 gaussian_noise3('),
            shader_function(random, 'float tpdf_blue_noise_1x('),
            shader_function(shader, 'float compute_jitter_samples('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::cos; using std::floor; using std::log; using std::max; using std::sin; using std::sqrt;
struct vec2 {
    float x,y;
    vec2(float a): x(a),y(a) {}
    vec2(float a,float b): x(a),y(b) {}
};
vec2 floor(vec2 v) { return {floor(v.x),floor(v.y)}; }
vec2 max(vec2 a,vec2 b) { return {max(a.x,b.x),max(a.y,b.y)}; }
struct ivec2 { int x,y; ivec2(vec2 v): x(int(v.x)),y(int(v.y)) {} };
struct uvec2 {
    uint x,y;
    uvec2(uint a,uint b): x(a),y(b) {}
    uvec2(ivec2 v): x(uint(v.x)),y(uint(v.y)) {}
};
struct vec3 { float x,y,z; vec3(float a,float b,float c): x(a),y(b),z(c) {} };
'''
        checks = r'''
int main() {
    if (compute_jitter_samples(10,0,0,0)!=0)
        throw std::runtime_error("zero jitter is not zero");
    double sum=0, sum_sq=0;
    int count=0;
    for (uint frame=0;frame<256;++frame) {
        for (int line=0;line<263;++line) {
            float sample=float(line*3413+101);
            float jitter=compute_jitter_samples(sample,line,frame,3);
            float full=compute_jitter_samples(sample,line,frame,100);
            if (std::abs(full-jitter*(100.0f/3.0f))>1e-5f)
                throw std::runtime_error("jitter does not scale with the setting");
            sum+=jitter;
            sum_sq+=jitter*jitter;
            ++count;
        }
    }
    double rms=sqrt(sum_sq/count);
    if (std::abs(sum/count)>0.001 || std::abs(rms-0.03)>0.0006)
        throw std::runtime_error("jitter RMS differs from its percentage setting");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dac-jitter.cpp'
            executable = Path(temp) / 'dac-jitter'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

