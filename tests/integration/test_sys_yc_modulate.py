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


class SysYCModulationTests(unittest.TestCase):
    def test_pixel_stage_uses_ybr_and_preserves_sync(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        shader = (include / 'sys-yc3-pixel-render.inc').read_text(encoding='utf-8')
        main = shader_function(shader, 'vec4 sys_yc3_pixel_render(').replace('sampler2D', 'int')
        main = main.replace('ybrs.rgb', 'ybrs.rgb()')
        dsp = (include / 'dsp.inc').read_text(encoding='utf-8')
        modulation = (include / 'sys-yc-modulate.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(dsp, 'float carrier_phase('),
            shader_function(modulation, 'vec2 sys_yc_carrier('),
            shader_function(modulation, 'vec3 modulate_sys_component_yc3('),
            main,
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::cos; using std::floor; using std::isinf;
using std::isnan; using std::sin;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
float fract(float x) { return x - floor(x); }
float mod(float x, float y) { return x - y * floor(x / y); }
float mix(float a, float b, float t) { return a * (1.0f - t) + b * t; }
const float PI = 3.14159265359f, EPS = 1.19209289551e-7f;
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
    vec2& operator+=(vec2 b) { x += b.x; y += b.y; return *this; }
};
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x * b.x, a.y * b.y); }
struct vec3 {
    float r, g, b;
    vec3(float a, float b, float c) : r(a), g(b), b(c) {}
};
struct vec4 {
    float r, g, b, a;
    vec4(float v = 0) : r(v), g(v), b(v), a(v) {}
    vec4(float r, float g, float b, float a) : r(r), g(g), b(b), a(a) {}
    vec4(vec3 v, float a) : r(v.r), g(v.g), b(v.b), a(a) {}
    vec2 xy() const { return vec2(r, g); }
    vec3 rgb() const { return vec3(r, g, b); }
};
struct ivec2 { int x, y; };
struct SysYC3PixelRenderParameters {
    vec2 output_size;
    double frame_width;
    float data_length, storage_width, texture_fits, phase, fs, fsc;
    vec4 raster_pattern;
    ivec2 raster_exceptions;
    float pal, encoder_setup, carrier_shape;
    bool bypass;
} p = {vec2(4, 4), 4, 12, 4, 1, 0, 4, 1, vec4(0), {0, 0}, 0, 0, 0, false};
vec2 vTexCoord(0, 0);
vec4 FragColor;
int Source = 0, fetches = 0;
vec4 input(0.5f, 0.4f, -0.3f, -0.4f);
vec4 fetch_input_sample(int, vec2, float index, float width, float limit) {
    if (index != 0 || width != 4 || limit != 11) throw std::runtime_error("incorrect sample");
    ++fetches;
    return input;
}
vec4 texture(int, vec2) { return input; }
vec2 raster_position(vec4, ivec2, float, double) { return vec2(0, 0); }
'''
        checks = r'''
void near(float a, float b) {
    if (std::abs(a - b) > 1e-5f) throw std::runtime_error("incorrect pixel output");
}
int main() {
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
    near(FragColor.r, 0.5f); near(FragColor.g, 0);
    near(FragColor.b, -0.3f); near(FragColor.a, -0.4f);
    if (fetches != 1) throw std::runtime_error("missing sample");
    p.bypass = true;
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
    near(FragColor.r, input.r); near(FragColor.g, input.g);
    near(FragColor.b, input.b); near(FragColor.a, input.a);
    p.bypass = false;
    p.texture_fits = 0;
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
    near(FragColor.r, 1); near(FragColor.g, 0); near(FragColor.b, 1); near(FragColor.a, 1);
    p.texture_fits = 1;
    p.phase = std::numeric_limits<float>::quiet_NaN();
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
    near(FragColor.r, 1); near(FragColor.b, 1);
    p.phase = 0;
    vTexCoord = vec2(1, 0);
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
    near(FragColor.r, 0); near(FragColor.a, 0);
    if (fetches != 1) throw std::runtime_error("unexpected sample");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'sys-ybr-yc3.cpp'
            executable = Path(temp) / 'sys-ybr-yc3-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            for debug in (False, True):
                command = [compiler, '-std=c++17', '-O0']
                if debug:
                    command.append('-DOPTION_DEBUG')
                subprocess.run(command + [str(source), '-o', str(executable)], check=True)
                subprocess.run([str(executable)], check=True)

    def test_digital_color_differences_and_carrier(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        dsp = (include / 'dsp.inc').read_text(encoding='utf-8')
        modulation = (include / 'sys-yc-modulate.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(dsp, 'float carrier_phase('),
            shader_function(modulation, 'vec2 sys_yc_carrier('),
            shader_function(modulation, 'vec2 modulate_sys_component_yc(')
                .replace('component.gb', 'vec2(component.g, component.b)'),
            shader_function(modulation, 'vec3 modulate_sys_component_yc3('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::cos;
using std::floor;
using std::pow;
using std::sin;
using std::sqrt;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
float fract(float x) { return x - floor(x); }
float mod(float x, float y) { return x - y * floor(x / y); }
float mix(float a, float b, float t) { return a * (1.0f - t) + b * t; }
const float PI = 3.14159265359f;
const float EPS = 1.19209289551e-7f;
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
    vec2& operator+=(vec2 b) { x += b.x; y += b.y; return *this; }
};
vec2 operator*(float a, vec2 b) { return vec2(a*b.x, a*b.y); }
float dot(vec2 a, vec2 b) { return a.x*b.x + a.y*b.y; }
struct vec3 {
    float r, g, b;
    vec3(float a, float c, float d) : r(a), g(c), b(d) {}
};
'''
        checks = r'''
void near(float a, float b) {
    if (std::abs(a - b) > 1e-5f) throw std::runtime_error("YC3 modulation regression");
}
int main() {
    vec3 input(0.5f, 0.4f, -0.3f);
    vec3 zero = modulate_sys_component_yc3(input, 0, 0, 0, 16, 0, 0, 0, 0);
    near(zero.r, 0.5f); near(zero.g, 0); near(zero.b, 0);
    vec3 q = modulate_sys_component_yc3(input, 0, 0, 1, 16, 0, 0, 0, 0);
    near(q.r, 0.5f); near(q.g, 0); near(q.b, -0.3f);
    vec3 i = modulate_sys_component_yc3(input, 4, 0, 1, 16, 0, 0, 0, 0);
    near(i.g, 0.4f); near(i.b, 0);
    vec3 pal = modulate_sys_component_yc3(input, 0, 1, 1, 16, 0, 1, 1, 0);
    near(pal.r, 0.925f * 0.575f); near(pal.g, 0); near(pal.b, 0.925f * 0.3f);
    vec3 distorted = modulate_sys_component_yc3(input, 0, 0, 1, 16, 0, 0, 0, 1);
    near(distorted.b, -0.3f * (1.0f + 1.0f/3.0f + 1.0f/5.0f + 1.0f/7.0f));
    float leakage = 0.1f / sqrt(0.492111f*0.492111f + 0.877283f*0.877283f);
    vec2 analog_v = modulate_sys_component_yc(input, 0, 0, 1, 16, 0, 0.1f, 4, 0,
                                               0.2f, 0, 0, 0, 0, 0);
    near(analog_v.x, 0.5f); near(analog_v.y, (-0.3f * 2.0f + leakage * 2.0f) * 0.877283f * 0.95f);
    vec2 analog_u = modulate_sys_component_yc(input, 4, 0, 1, 16, 0, 0.1f, 4, 0,
                                               0.2f, 0, 0, 0, 0, 0);
    near(analog_u.x, 0.5f); near(analog_u.y, (0.4f / 2.0f + leakage / 2.0f) * 0.492111f * 0.95f);
    vec2 svideo = modulate_sys_component_yc(input, 4, 0, 1, 16, 0, 0, 4, 0,
                                             0.2f, 45, 0, 0, 1, 0);
    near(svideo.y, 0.4f * 0.492111f / 2.0f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'sys-yc.cpp'
            executable = Path(temp) / 'sys-yc-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
