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

from scripts.generate_filter_taps import calculate_filter_taps
from shader_test_support import ROOT, shader_function


class SysBandlimitTests(unittest.TestCase):
    def test_design_filter_and_packed_boundaries(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        gaussian = (include / 'gaussian.inc').read_text(encoding='utf-8')
        lowpass = (include / 'lowpass.inc').read_text(encoding='utf-8')
        decibel = (include / 'decibel.inc').read_text(encoding='utf-8')
        bandlimit = (include / 'sys-bandlimit-filter.inc').read_text(encoding='utf-8')
        dsp = (include / 'dsp.inc').read_text(encoding='utf-8')
        timing_send = (include / 'timing-send.inc').read_text(encoding='utf-8')
        setup_shader = (ROOT / 'shaders' / 'send-system-setup.slang').read_text(encoding='utf-8')
        setup_main = shader_function(setup_shader.split('#pragma stage fragment', 1)[1], 'void main()')
        setup_main = setup_main.replace('void main()', 'void render_setup()')
        setup_main = setup_main.replace('config.TimingSize.xy', 'config.TimingSize.xy()')
        cap = next(max(values.values()) for _, symbol, values in calculate_filter_taps(ROOT)
                   if symbol == 'SYS_BANDLIMIT_MAX_TAPS')
        functions = '\n'.join((
            shader_function(gaussian, 'float gaussian('),
            shader_function(gaussian, 'float gaussian_sigma('),
            shader_function(gaussian, 'float gaussian_decay_time('),
            shader_function(lowpass, 'float gaussian_lowpass_gain(float'),
            shader_function(lowpass, 'float butterworth_matched_cutoff('),
            shader_function(lowpass, 'float butterworth_alpha_from_prewarp(float'),
            shader_function(decibel, 'float linear_to_db('),
            shader_function(bandlimit, 'void sys_bandlimit_design(')
                .replace('out GaussianFilter gfilt', 'GaussianFilter& gfilt')
                .replace('out PolyphaseFilter pfilt', 'PolyphaseFilter& pfilt'),
            shader_function(bandlimit, 'vec4 sys_bandlimit_output('),
            shader_function(bandlimit, 'vec4 sys_bandlimit_sample('),
            shader_function(timing_send, 'bool timing_send_valid('),
            shader_function(dsp, 'int dyadic_max_lod('),
            setup_main,
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::abs; using std::ceil; using std::exp; using std::floor;
using std::log; using std::log10; using std::pow; using std::sin; using std::sqrt; using std::tan;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
template <typename A, typename B> float min(A a, B b) { return std::min(float(a), float(b)); }
float clamp(float x, float a, float b) { return std::max(a, std::min(x, b)); }
const float PI = 3.14159265359f, GAUSSIAN_PI = PI;
const float EPS = 1.19209289551e-7f, GAUSSIAN_EPS = EPS;
const float DECIBEL_EPS = EPS, DECIBEL_LN10 = 2.30258509299f;
const float FILTER_THRESHOLD_ANALOG = 1.0f / 1024.0f;
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
};
struct vec3 {
    float x, y, z;
    vec3(float x, float y, float z) : x(x), y(y), z(z) {}
};
struct ivec2 {
    int x, y;
    ivec2(int x, int y) : x(x), y(y) {}
};
struct vec4 {
    union { struct { float r, g, b, a; }; struct { float x, y, z, w; }; };
    vec4(float v = 0) : r(v), g(v), b(v), a(v) {}
    vec4(float x, float y, float z, float w) : r(x), g(y), b(z), a(w) {}
    vec4& operator+=(vec4 v) { r += v.r; g += v.g; b += v.b; a += v.a; return *this; }
    vec4& operator/=(float v) { r /= v; g /= v; b /= v; a /= v; return *this; }
    vec2 xy() const { return vec2(x, y); }
};
vec4 operator*(float k, vec4 v) { return vec4(k*v.r, k*v.g, k*v.b, k*v.a); }
struct GaussianFilter { float sigma, t_limit, gain; };
struct PolyphaseFilter { float taps; };
using sampler2D = int;
#ifndef OPTION_XTALK_SAMPLE_COUNT
#define OPTION_XTALK_SAMPLE_COUNT 11
#endif
int fetches = 0;
vec4 records[11], FragColor;
float geometry_length = 358000;
vec2 vTexCoord(0, 0);
int Timing = 1;
struct {
    vec4 TimingSize, OutputSize;
    float SYS_FILTER_ATTEN, COMPENSATE_SINC_ROLLOFF, SYS_FILTER_TYPE;
} config;
vec4 texelFetch(sampler2D texture, ivec2 pos, int) {
    if (texture != Timing) throw std::runtime_error("wrong setup input");
    return records[pos.x];
}
vec4 timing_send_yc_signal(sampler2D) { return vec4(0, 10.0e6f, 0, 0); }
vec3 timing_send_working_geometry(sampler2D) { return vec3(geometry_length, 1024, 32.0e6f); }
vec4 fetch_input_sample(sampler2D, vec2, float index, float, float) {
    ++fetches;
    return vec4(index, 2 * index, 3 * index, 1);
}
'''
        checks = r'''
void near(float a, float b) {
    if (std::abs(a - b) > 1e-4f) throw std::runtime_error("bandlimit regression");
}
int main() {
    config.TimingSize = vec4(11, 1, 0, 0);
    config.OutputSize = vec4(3, 1, 0, 0);
    for (int i = 0; i < 11; ++i) records[i] = vec4(float(i), float(i + 1), float(i + 2), float(i + 3));
    records[0].x = 1009;
    vTexCoord = vec2(0.5f / 3.0f, 0);
    render_setup();
    near(FragColor.x, 2); near(FragColor.y, 0); near(FragColor.z, 0); near(FragColor.w, 0);
    vTexCoord = vec2(1.5f / 3.0f, 0);
    for (float type : {0.0f, 1.0f}) for (float atten : {2.0f, 12.0f})
        for (float compensate : {0.0f, 1.0f}) {
            config.SYS_FILTER_TYPE = type;
            config.SYS_FILTER_ATTEN = atten;
            config.COMPENSATE_SINC_ROLLOFF = compensate;
            GaussianFilter expected; PolyphaseFilter expected_poly;
            sys_bandlimit_design(10.0e6f, 32.0e6f, atten, compensate, type, expected, expected_poly);
            render_setup();
            near(FragColor.x, expected.sigma); near(FragColor.y, expected.t_limit);
            near(FragColor.z, expected.gain); near(FragColor.w, expected_poly.taps);
        }
    vTexCoord = vec2(2.5f / 3.0f, 0);
    render_setup();
    near(FragColor.x, dyadic_max_lod(358000, OPTION_XTALK_SAMPLE_COUNT));
    geometry_length = 0;
    render_setup();
    near(FragColor.x, -1);
    config.TimingSize = vec4(9, 1, 0, 0);
    render_setup();
    near(FragColor.x, 0); near(FragColor.y, 0); near(FragColor.z, 0); near(FragColor.w, 0);
    for (float type : {0.0f, 1.0f}) {
        fetches = 0;
        GaussianFilter gf; PolyphaseFilter pf;
        sys_bandlimit_design(10.0e6f, 32.0e6f, 12, 1, type, gf, pf);
        if (pf.taps < 1 || pf.taps > SYS_BANDLIMIT_MAX_TAPS)
            throw std::runtime_error("bad tap count");
        vec4 bad = sys_bandlimit_sample(0, vec2(4,4), vec2(0,0), 4,4,16,16,4,4,0,gf,pf,type,false,false);
        near(bad.r, 1); near(bad.g, 0); near(bad.b, 1); near(bad.a, 1);
        vec4 padding = sys_bandlimit_sample(0, vec2(4,4), vec2(4,0), 4,4,16,16,4,4,1,gf,pf,type,true,false);
        near(padding.r, 0); near(padding.a, 0);
        padding = sys_bandlimit_sample(0, vec2(4,4), vec2(0,3), 4,4,16,12,4,4,1,gf,pf,type,false,false);
        near(padding.r, 0); near(padding.a, 0);
        if (fetches != 0) throw std::runtime_error("unexpected fetch");
        vec4 bypass = sys_bandlimit_sample(0, vec2(4,4), vec2(2,1), 4,4,16,16,4,4,1,gf,pf,type,true,true);
        near(bypass.r, 6); near(bypass.g, 0); near(bypass.b, 0); near(bypass.a, 1);
        vec4 filtered = sys_bandlimit_sample(0, vec2(4,4), vec2(2,1), 4,4,16,16,4,4,1,gf,pf,type,false,false);
        near(filtered.g, 2 * filtered.r); near(filtered.b, 3 * filtered.r);
        near(filtered.a, 1);
        vec4 cv = sys_bandlimit_sample(0, vec2(4,4), vec2(2,1), 4,4,16,16,4,4,1,gf,pf,type,true,false);
        near(cv.r, filtered.r); near(cv.g, 0); near(cv.b, 0); near(cv.a, 1);
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'sys-bandlimit.cpp'
            executable = Path(temp) / 'sys-bandlimit-test'
            source.write_text(harness + f'\nconst int SYS_BANDLIMIT_MAX_TAPS = {cap};\n' +
                              functions + checks, encoding='utf-8')
            for sample_count in (1, 11, 21):
                subprocess.run([compiler, '-std=c++17', '-O0', f'-DOPTION_XTALK_SAMPLE_COUNT={sample_count}',
                                str(source), '-o', str(executable)], check=True)
                subprocess.run([str(executable)], check=True)
