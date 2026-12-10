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

from shader_test_support import ROOT, shader_function


YIQ_CHECKS = r'''
void check_yq(vec3 color, float expected_y) {
    float a = YIQ_TO_RGB.v[3] - YIQ_TO_RGB.v[4];
    float b = YIQ_TO_RGB.v[6] - YIQ_TO_RGB.v[7];
    float c = YIQ_TO_RGB.v[5] - YIQ_TO_RGB.v[4];
    float d = YIQ_TO_RGB.v[8] - YIQ_TO_RGB.v[7];
    float rg = color.r - color.g;
    float bg = color.b - color.g;
    float determinant = a*d - b*c;
    float i = (rg*d - b*bg) / determinant;
    float q = (a*bg - c*rg) / determinant;
    float y = color.g - YIQ_TO_RGB.v[4]*i - YIQ_TO_RGB.v[7]*q;
    near(y, expected_y);
    near(q, 0.0f);
}
'''


class DisplayBeamHelperTests(unittest.TestCase):
    def test_monochrome_component_sampling_and_bypasses(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        component = (include / 'display-component-filter.inc').read_text(encoding='utf-8')
        color = (include / 'color.inc').read_text(encoding='utf-8')
        matrix = re.search(r'mat3 YIQ_TO_RGB = mat3\([^;]+\);', color)
        self.assertIsNotNone(matrix)
        sample = shader_function(component, 'vec4 display_component_sample(')
        sample = sample.replace('center_sample.rgb', 'rgb(center_sample)')
        sample = re.sub(
            r'(fetch_input_sample\(source, source_size, [^;\n]+?\))\.rgb',
            r'rgb(\1)', sample)
        sample = sample.replace('display_component_to_ybr(sample_value, weights, ypbpr).gb',
                                'chroma(display_component_to_ybr(sample_value, weights, ypbpr))')
        for channels in ('gb', 'rb', 'rg'):
            sample = sample.replace(f'component.{channels} = vec2(0.0);',
                                    f'component.{channels[0]} = component.{channels[1]} = 0.0;')
        functions = '\n'.join((
            matrix.group(0),
            shader_function(color, 'vec3 luma_chroma_to_rgb(vec3 yuv, vec3 weights)'),
            shader_function(component, 'vec3 display_component_to_ybr('),
            shader_function(component, 'vec3 display_component_output('),
            sample,
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::floor; using std::isinf; using std::isnan;
template <typename A, typename B> auto max(A a, B b) -> decltype(a+b) { return std::max(decltype(a+b)(a), decltype(a+b)(b)); }
float clamp(float x, float lo, float hi) { return std::max(lo, std::min(x, hi)); }
float mix(float a, float b, float t) { return a*(1-t) + b*t; }
const float EPS = 1.1920929e-7f;
struct vec2 {
    float x, y;
    vec2(float a=0) : x(a), y(a) {}
    vec2(float a, float b) : x(a), y(b) {}
    vec2& operator+=(vec2 a) { x+=a.x; y+=a.y; return *this; }
    vec2& operator/=(float a) { x/=a; y/=a; return *this; }
};
vec2 operator*(float a, vec2 b) { return vec2(a*b.x, a*b.y); }
struct vec3 {
    union { float r, x; }; union { float g, y; }; union { float b, z; };
    vec3(float a=0) : r(a), g(a), b(a) {}
    vec3(float a, float d, float c) : r(a), g(d), b(c) {}
    vec3(float a, vec2 b) : r(a), g(b.x), b(b.y) {}
    vec3& operator+=(vec3 a) { r+=a.r; g+=a.g; b+=a.b; return *this; }
    vec3& operator/=(float a) { r/=a; g/=a; b/=a; return *this; }
};
vec3 operator+(vec3 a, vec3 b) { return vec3(a.r+b.r, a.g+b.g, a.b+b.b); }
vec3 operator*(vec3 a, vec3 b) { return vec3(a.r*b.r, a.g*b.g, a.b*b.b); }
vec3 operator*(float a, vec3 b) { return vec3(a*b.r, a*b.g, a*b.b); }
struct vec4 {
    float r, g, b, a;
    vec4(float v=0) : r(v), g(v), b(v), a(v) {}
    vec4(float x, float y, float z, float w) : r(x), g(y), b(z), a(w) {}
    vec4(vec3 c, float alpha) : r(c.r), g(c.g), b(c.b), a(alpha) {}
};
vec3 rgb(vec4 v) { return vec3(v.r, v.g, v.b); }
vec2 chroma(vec3 v) { return vec2(v.g, v.b); }
struct mat3 {
    float v[9];
    mat3(float a, float b, float c, float d, float e, float f, float g, float h, float i)
        : v{a,b,c,d,e,f,g,h,i} {}
};
vec3 operator*(mat3 m, vec3 a) {
    return vec3(m.v[0]*a.x+m.v[3]*a.y+m.v[6]*a.z,
                m.v[1]*a.x+m.v[4]*a.y+m.v[7]*a.z,
                m.v[2]*a.x+m.v[5]*a.y+m.v[8]*a.z);
}
struct ivec2 { int x, y; };
struct KaiserFilter { float fc_norm, taps, beta, gain; };
struct PolyphaseFilter { float Delta; };
using sampler2D = int;
vec2 raster_line_range(vec4, ivec2, float, double width) { return vec2(0, float(width)); }
float contract_row_carry_sample_offset(int, float, float, float) { return 0; }
float contract_hsync_sample_offset(float, float, double, float) { return 0; }
vec4 fetch_input_sample(sampler2D, vec2, float, float, float) { return vec4(0.5f, 0.2f, -0.3f, 0.8f); }
float kaiser(float, float, float) { return 1; }
float sinc(float, float) { return 1; }
float zoh_area(float t, float, float) { return t == 0 ? 1 : 0; }
'''
        checks = r'''
void near(float a, float b) { if (std::abs(a-b) > 1e-5f) throw std::runtime_error("component sample regression"); }
''' + YIQ_CHECKS + r'''
vec4 run(float monochrome, float stage_bypass, float filter_bypass, float fits, bool ypbpr) {
    return display_component_sample(0, vec2(4,4), vec2(1,0),
        KaiserFilter{0.25f,1,0,1}, KaiserFilter{0.25f,1,0,1}, PolyphaseFilter{1},
        4, 16, 16, 4, 4, vec3(1), vec3(0), 1, 0, 1, 4, fits, 4,
        vec4(0), ivec2{0,0}, vec3(0.299f,0.587f,0.114f), ypbpr, !ypbpr,
        0, monochrome, stage_bypass, filter_bypass, 0);
}
void check_gray(vec4 v) { near(v.r,0.5f); near(v.g,0.5f); near(v.b,0.5f); near(v.a,1); }
void check_sepia(vec4 v) { check_yq(rgb(v), 0.5f); near(v.a,1); }
int main() {
    for (bool ypbpr : {false, true}) {
        check_gray(run(1, 0, 0, 1, ypbpr));
        check_sepia(run(2, 0, 0, 1, ypbpr));
        check_gray(run(1, 0, 1, 1, ypbpr));
        check_sepia(run(2, 0, 1, 1, ypbpr));
        vec4 bypass = run(2, 1, 0, 1, ypbpr);
        near(bypass.r,0.5f); near(bypass.g,0.2f); near(bypass.b,-0.3f); near(bypass.a,0.8f);
        vec4 invalid = run(2, 0, 0, 0, ypbpr);
        near(invalid.r,1); near(invalid.g,0); near(invalid.b,1); near(invalid.a,1);
        vec4 color = run(0, 0, 0, 1, ypbpr);
        near(color.r, ypbpr ? 0.0794f : 0.2f);
        near(color.b, ypbpr ? 0.8544f : 0.7f);
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'component-sampling.cpp'
            executable = Path(temp) / 'component-sampling-test.exe'
            source.write_text(harness + functions + checks, encoding='utf-8')
            for crispy in (False, True):
                options = ['-DOPTION_DEBUG']
                if crispy:
                    options.append('-DOPTION_CRISPY')
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source),
                                '-o', str(executable)], check=True)
                subprocess.run([str(executable)], check=True)

    def test_conversion_deskew_and_geometry(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        component = (include / 'display-component-filter.inc').read_text(encoding='utf-8')
        color = (include / 'color.inc').read_text(encoding='utf-8')
        interpolation = (ROOT / 'shaders' / '3do-interpolation.slang').read_text(encoding='utf-8')
        weights = re.findall(r'const vec3 RGB_TO_Y_(?:601|HV|709) = vec3\([^;]+\);', color)
        self.assertEqual(len(weights), 3)
        yiq_matrix = re.search(r'mat3 YIQ_TO_RGB = mat3\([^;]+\);', color)
        self.assertIsNotNone(yiq_matrix)
        contract = (include / 'contract-storage.inc').read_text(encoding='utf-8')
        beam = (include / 'beam-render.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            *weights,
            shader_function(interpolation, 'float get_luminance('),
            shader_function(component, 'vec3 display_component_to_ybr('),
            shader_function(component, 'vec3 display_ypbpr_luma_weights('),
            yiq_matrix.group(0),
            shader_function(color, 'vec3 luma_chroma_to_rgb(vec3 yuv, vec3 weights)'),
            shader_function(component, 'vec3 display_component_output('),
            shader_function(contract, 'float contract_row_carry_sample_offset('),
            shader_function(beam, 'vec2 active_center_offset('),
            shader_function(beam, 'void apply_geometry_pipeline_nodistort(')
                .replace('out vec2 input_tex', 'vec2& input_tex'),
        ))
        harness = r'''
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
};
vec2 operator*(vec2 a, float b) { return vec2(a.x*b, a.y*b); }
vec2 operator-(vec2 a, float b) { return vec2(a.x-b, a.y-b); }
vec2 operator-(vec2 a, vec2 b) { return vec2(a.x-b.x, a.y-b.y); }
vec2 operator+(vec2 a, float b) { return vec2(a.x+b, a.y+b); }
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x*b.x, a.y*b.y); }
vec2 operator/(vec2 a, vec2 b) { return vec2(a.x/b.x, a.y/b.y); }
struct vec3 {
    union { float r, x; };
    union { float g, y; };
    union { float b, z; };
    vec3(float a) : r(a), g(a), b(a) {}
    vec3(float a, float d, float c) : r(a), g(d), b(c) {}
};
float dot(vec3 a, vec3 b) { return a.r*b.r + a.g*b.g + a.b*b.b; }
struct mat3 {
    float v[9];
    mat3(float a, float b, float c, float d, float e, float f, float g, float h, float i)
        : v{a,b,c,d,e,f,g,h,i} {}
};
vec3 operator*(mat3 m, vec3 a) {
    return vec3(m.v[0]*a.x + m.v[3]*a.y + m.v[6]*a.z,
                m.v[1]*a.x + m.v[4]*a.y + m.v[7]*a.z,
                m.v[2]*a.x + m.v[5]*a.y + m.v[8]*a.z);
}
float uintBitsToFloat(unsigned x) { float result; std::memcpy(&result, &x, sizeof(result)); return result; }
struct BeamGeometry {
    float deflection_angle, magnetic_correction, user_h_size, user_v_size;
    float user_h_pos, user_v_pos, user_underscan_toggle, underscan;
    float trapezoidal_correction, corner_correction, s_correction_h, s_correction_v;
};
'''
        checks = r'''
void near(float a, float b) {
    if (std::abs(a-b) > 1e-5f) {
        std::cerr << "expected " << b << ", got " << a << '\n';
        throw std::runtime_error("display/beam regression");
    }
}
''' + YIQ_CHECKS + r'''
int main() {
    vec3 w = display_ypbpr_luma_weights(0);
    vec3 sample(0.5f, 0.2f, -0.3f);
    vec3 ybr = display_component_to_ybr(sample, w, true);
    near(ybr.r, 0.5f); near(ybr.g, 0.3544f); near(ybr.b, -0.4206f);
    ybr = display_component_to_ybr(sample, w, false);
    near(ybr.r, sample.r); near(ybr.g, sample.g); near(ybr.b, sample.b);
    vec3 decoded = display_component_output(sample, w, 0.0f);
    near(decoded.r, 0.2f); near(decoded.g, (0.5f - 0.299f*0.2f - 0.114f*0.7f)/0.587f);
    near(decoded.b, 0.7f);
    vec3 gray = display_component_output(sample, w, 1.0f);
    near(gray.r, 0.5f); near(gray.g, 0.5f); near(gray.b, 0.5f);
    vec3 sepia = display_component_output(sample, w, 2.0f);
    check_yq(sepia, 0.5f);
    sepia = display_component_output(vec3(0.0f, -0.9f, 0.8f), w, 2.0f);
    check_yq(sepia, 0.0f);
    sepia = display_component_output(vec3(1.2f, -0.9f, 0.8f), w, 2.0f);
    check_yq(sepia, 1.2f);
    gray = display_component_output(vec3(1.2f, -0.9f, 0.8f), w, 1.0f);
    near(gray.r, 1.2f); near(gray.g, 1.2f); near(gray.b, 1.2f);
    const vec3 expected[] = {
        vec3(0.299f, 0.587f, 0.114f),
        vec3(0.212f, 0.701f, 0.087f),
        vec3(0.2126f, 0.7152f, 0.0722f)
    };
    for (int mode = 0; mode < 3; ++mode) {
        vec3 actual = display_ypbpr_luma_weights(float(mode));
        near(actual.r, expected[mode].r);
        near(actual.g, expected[mode].g);
        near(actual.b, expected[mode].b);
    }
    for (float mode : {-1.0f, 0.5f, 3.0f}) {
        vec3 invalid = display_ypbpr_luma_weights(mode);
        if (!std::isnan(invalid.r) || !std::isnan(invalid.g) || !std::isnan(invalid.b))
            throw std::runtime_error("invalid mode");
    }
    near(get_luminance(vec3(1, 0, 0)), 0.299f);
    near(get_luminance(vec3(0, 1, 0)), 0.587f);
    near(get_luminance(vec3(0, 0, 1)), 0.114f);
    near(contract_row_carry_sample_offset(3, 5, 7, 0.25f), 0.25f);
    near(contract_row_carry_sample_offset(3, 5, 0, 0.25f), 0);
    vec2 center = active_center_offset(100, 50, 40, 20, 2, 5, 10, false);
    near(center.x, 0.0f); near(center.y, -0.2f);
    center = active_center_offset(100, 50, 40, 20, 2, 5, 10, true);
    near(center.x, 0.0f); near(center.y, -0.3f);
    BeamGeometry g = {0, 0, 50, 50, 60, 50, 1, 10, 0, 0, 0, 0};
    vec2 result(0, 0);
    apply_geometry_pipeline_nodistort(vec2(0.75f, 0.25f), 4.0f/3.0f, g, result);
    near(result.x, 0.62962963f); near(result.y, 0.22222222f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-beam.cpp'
            executable = Path(temp) / 'display-beam-test.exe'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
