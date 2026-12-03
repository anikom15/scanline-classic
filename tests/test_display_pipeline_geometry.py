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

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_dyadic_pyramid import shader_function, timing_profile_source


ROOT = Path(__file__).resolve().parent.parent


def load_json(*parts):
    return json.loads(ROOT.joinpath(*parts).read_text(encoding='utf-8'))


def canonical_pal_width(sample_rate_hz):
    profile = load_json('presetdata', 'timing-profiles.json')['profiles'][2]
    mode = next(mode for mode in profile['modes'] if mode['name'] == 'pal')
    numerator, denominator = mode['pixel_clock_multiplier']
    pixel_clock_hz = mode['subcarrier_hz'] * numerator / denominator
    return round(mode['clocks_per_line'] * sample_rate_hz / pixel_clock_hz)


class DisplayPipelineGeometryTests(unittest.TestCase):
    def test_double_refresh_modes_follow_source_line_standard(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        source = (ROOT / 'shaders' / 'framev.slang').read_text(encoding='utf-8')
        state_start = source.index('struct FrameVState {')
        state = source[state_start:source.index('};', state_start) + 2]
        functions = '\n'.join(shader_function(source, signature) for signature in (
            'FrameVState compute_framev_state(', 'float compute_blank_mix(',
            'vec3 sample_source_signal(', 'vec3 sample_signal_content(', 'float average_signal_gain(',
        ))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+)\b', r'\1f', functions)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>
using std::ceil; using std::floor; using std::max; using std::min;
using uint = unsigned int;
struct vec2 { float x,y; vec2(float a,float b):x(a),y(b) {} };
vec2 operator+(vec2 a,float b) { return {a.x+b,a.y+b}; }
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec3 { float r; explicit vec3(float a):r(a) {} };
vec3 mix(vec3 a,vec3 b,float t) { return vec3(a.r*(1-t)+b.r*t); }
struct vec4 { vec3 rgb; };
struct Size { float x,y; vec2 xy{0,0},zw{1,1}; };
struct { Size OriginalSize,SourceSize,OutputSize; float OriginalFPS,DOUBLE_REFRESH;
         uint FrameCount,CurrentSubFrame,TotalSubFrames; } config;
struct { float FIELD_ODD; } global;
float interlaced;
int Source=0, CRTLinearFeedback=1;
vec4 texture(int sampler,vec2) { return {vec3(sampler ? 2 : 1)}; }
float mod(float a,float b) { return a-b*floor(a/b); }
float clamp(float x,float a,float b) { return std::clamp(x,a,b); }
float contract_frame_height(...) { return 2; }
float contract_full_frame_height(...) { return 4; }
float contract_is_interlaced(...) { return interlaced; }
float contract_field(uint frame) { return float(frame); }
float contract_field_parity(...) { return 0; }
float timing_profile_full_frame_height(int,float,float value) { return value; }
float timing_profile_first_field_odd(int,float value) { return value; }
#define TIMING_PROFILE_MODE timingProfileMode
#define V_FREQ_MODE 0
#define V_FREQ 0
#define SC_FREQ_MODE 0
#define SC_FREQ 0
#define PIXEL_CLOCK_MODE 0
#define PIXEL_CLOCK 0
#define H_FREQ_MODE 0
#define H_FREQ 0
#define DOUBLE_REFRESH config.DOUBLE_REFRESH
#define SCANLINE_BLANK_WEIGHT 100.0f
#define CURRENT_SUBFRAME config.CurrentSubFrame
#define HAS_SUBFRAMES (config.TotalSubFrames > 1u)
'''
        checks = r'''
int main() {
    config.OriginalSize.y=4;
    config.OutputSize.y=8;
    config.SourceSize.x=4;
    config.SourceSize.y=4;
    config.FrameCount=0;
    for (float fps : {50.0f,55.0f,55.01f,59.94f}) {
        for (float mode : {0.0f,1.0f,2.0f}) {
            for (float scan : {0.0f,1.0f}) for (uint subframes : {1u,2u}) {
                config.OriginalFPS=fps;
                DOUBLE_REFRESH=mode;
                config.TotalSubFrames=subframes;
                config.CurrentSubFrame=1;
                interlaced=scan;
                FrameVState state=compute_framev_state(0);
                bool enabled=mode==2 || (mode==1 && fps<=55);
                if (state.effective_double_refresh != float(enabled))
                    throw std::runtime_error("incorrect double-refresh mode");
                float offset=enabled && scan==1 && subframes==2 ? 1 : 0;
                if (state.subframe_field_offset != offset)
                    throw std::runtime_error("incorrect subframe field offset");
                if (scan==1 && subframes==1) {
                    float pixel=sample_signal_content(0,1,state).r;
                    if ((pixel==2) != enabled || (average_signal_gain(state)==1) != enabled)
                        throw std::runtime_error("incorrect feedback behavior");
                }
                if (scan==1 && subframes==2) {
                    float live_row=enabled ? 2 : 0;
                    if (sample_signal_content(0,live_row,state).r != 1)
                        throw std::runtime_error("incorrect subframe placement");
                }
            }
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'double-refresh.cpp'
            executable = Path(temp) / 'double-refresh'
            cpp.write_text(harness + state + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(cpp), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_ntsc_conversion_uses_refresh_rate_weight(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        source = (ROOT / 'shaders' / 'display-rgb-amp.slang').read_text(encoding='utf-8')
        vertex, fragment = source.split('#pragma stage vertex', 1)[1].split('#pragma stage fragment', 1)
        main = shader_function(vertex, 'void main()').replace('void main()', 'void render_vertex()', 1)
        self.assertIn('mix(color, correctionMatrix * color, conversionWeight)', fragment)
        harness = r'''
#include <cmath>
#include <initializer_list>
#include <stdexcept>
struct vec2 {
    float x, y;
    vec2(float a=0, float b=0): x(a), y(b) {}
};
vec2 operator+(vec2 a, vec2 b) { return {a.x+b.x, a.y+b.y}; }
vec2 operator-(vec2 a, vec2 b) { return {a.x-b.x, a.y-b.y}; }
vec2 operator*(vec2 a, float b) { return {a.x*b, a.y*b}; }
struct vec3 {
    float x, y, z;
    vec3(float a=0, float b=0, float c=0): x(a), y(b), z(c) {}
};
struct vec4 {};
struct mat3 { float value; mat3(float a=1): value(a) {} };
mat3 operator*(mat3 a, mat3 b) { return mat3(a.value*b.value); }
vec3 operator*(mat3 a, vec3 b) { return vec3(a.value*b.x, a.value*b.y, a.value*b.z); }
vec4 operator*(int, vec4 a) { return a; }
struct Colorimetry {
    vec2 red_xy, green_xy, blue_xy, white_xy;
    Colorimetry(vec2 r, vec2 g, vec2 b, vec2 w): red_xy(r), green_xy(g), blue_xy(b), white_xy(w) {}
    Colorimetry() = default;
};
vec3 xyY_to_XYZ(vec3 a) { return a; }
mat3 get_RGB_to_XYZ(vec3 red, vec3, vec3, vec3) { return mat3(red.x); }
mat3 bradford_linear(vec3, vec3) { return mat3(1); }
mat3 inverse(mat3 a) { return mat3(1/a.value); }
float db_to_linear(float) { return 1; }
const mat3 NTSC_TO_XYZ(1);
const vec3 WHITE(1,1,1);
vec4 gl_Position, Position;
vec2 vTexCoord, TexCoord;
vec3 rgbGain, rgbBias;
mat3 correctionMatrix;
float conversionWeight;
struct { int MVP; } global;
struct { float OriginalFPS; } config;
float DISPLAY_CONVERSION, CONVERSION_WEIGHT_60=0.8f, CONVERSION_WEIGHT_50=0.4f, COLORIMETRY_PRESET=1;
float R_X=0, R_Y=0, G_X=0, G_Y=0, B_X=0, B_Y=0, W_X=0, W_Y=0;
float DISPLAY_GAIN_R=0, DISPLAY_GAIN_G=0, DISPLAY_GAIN_B=0;
float DISPLAY_BIAS_R=0, DISPLAY_BIAS_G=0, DISPLAY_BIAS_B=0;
'''
        checks = r'''
int main() {
    for (float fps : {50.0f, 55.0f, 55.01f, 59.94f}) {
        for (float enabled : {0.0f, 1.0f}) {
            config.OriginalFPS = fps;
            DISPLAY_CONVERSION = enabled;
            render_vertex();
            float expected_weight = fps > 55.0f ? CONVERSION_WEIGHT_60 : CONVERSION_WEIGHT_50;
            if (std::fabs(conversionWeight - expected_weight) > 1e-6f)
                throw std::runtime_error("incorrect refresh-rate conversion weight");
            float expected_red = 0.670f + (0.630f - 0.670f) * expected_weight;
            float expected_matrix = enabled > 0.5f ? 1.0f / expected_red : 1.0f;
            if (std::fabs(correctionMatrix.value - expected_matrix) > 1e-6f)
                throw std::runtime_error("incorrect display conversion matrix");
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'ntsc-conversion.cpp'
            executable = Path(temp) / 'ntsc-conversion'
            cpp.write_text(harness + main + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(cpp), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_dac_jitter_matches_percentage_rms(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        shader = (ROOT / 'shaders' / 'noise-dac.slang').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(common, 'uint hash_u32('),
            shader_function(common, 'float hash_float('),
            shader_function(common, 'vec2 box_muller('),
            shader_function(common, 'vec3 gaussian_noise3('),
            shader_function(common, 'float tpdf_blue_noise_1x('),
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

    def test_dither_streams_do_not_reuse_channels_or_effects(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        digital = (ROOT / 'shaders' / 'digital.inc').read_text(encoding='utf-8')
        functions = '\n'.join(
            [shader_function(common, signature) for signature in (
                'uint hash_u32(', 'float tpdf_noise(', 'float tpdf_blue_noise(',
                'float tpdf_blue_noise_1x(')] +
            [shader_function(digital, signature) for signature in (
                'float apply_dither(', 'float apply_dither_blue(',
                'float apply_dither_blue_1x(', 'vec3 apply_dither(',
                'vec3 apply_dither_blue(', 'vec3 apply_dither_blue_1x(')])
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::floor; using std::pow;
struct vec2 {
    float x,y;
    vec2(float a,float b): x(a),y(b) {}
};
vec2 floor(vec2 v) { return {floor(v.x),floor(v.y)}; }
struct ivec2 { int x,y; ivec2(vec2 v): x(int(v.x)),y(int(v.y)) {} };
struct uvec2 {
    uint x,y;
    uvec2(uint a,uint b): x(a),y(b) {}
    uvec2(ivec2 v): x(uint(v.x)),y(uint(v.y)) {}
};
struct vec3 {
    float r,g,b;
    vec3(float a,float b,float c): r(a),g(b),b(c) {}
};
'''
        checks = r'''
int main() {
    using Fn = vec3 (*)(vec3,int,int,vec2,uint,uint);
    Fn dithers[] = {apply_dither, apply_dither_blue, apply_dither_blue_1x};
    for (auto dither : dithers) {
        double sx=0, sy=0, xx=0, yy=0, xy=0;
        int reused=0;
        constexpr int n=32768;
        for (int i=0; i<n; ++i) {
            vec2 p(float(i%256)+0.5f,float(i/256)+0.5f);
            vec3 c=dither(vec3(0,0,0),16,8,p,7u,0xC6EF3720u);
            vec3 next=dither(vec3(0,0,0),16,8,vec2(p.x+1,p.y),7u,0xC6EF3720u);
            reused+=c.g==next.r;
            sx+=c.r; sy+=c.g; xx+=c.r*c.r; yy+=c.g*c.g; xy+=c.r*c.g;
            vec3 bypass=dither(vec3(0.1f,0.2f,0.3f),8,8,p,7u,1u);
            if (bypass.r!=0.1f || bypass.g!=0.2f || bypass.b!=0.3f)
                throw std::runtime_error("unneeded dither was applied");
        }
        double corr=(n*xy-sx*sy)/std::sqrt((n*xx-sx*sx)*(n*yy-sy*sy));
        if (std::abs(corr)>0.03 || reused>n/100)
            throw std::runtime_error("dither channels are correlated");
    }
    double sx=0, sy=0, xx=0, yy=0, xy=0;
    double ys=0, cs=0, y2=0, c2=0, yc=0;
    constexpr int n=32768;
    int reused=0;
    for (int i=0; i<n; ++i) {
        vec2 p(float(i%256)+0.5f,float(i/256)+0.5f);
        float y=apply_dither(0,16,8,p,7u,0xB7E15163u);
        float c=apply_dither(0,16,8,p,7u,0x8AED2A6Bu);
        float output=tpdf_blue_noise(p,7u,0xC6EF3720u);
        float glow=tpdf_blue_noise(p,7u,0xBB67AE85u);
        reused+=(y==c) + (output==glow);
        ys+=y; cs+=c; y2+=y*y; c2+=c*c; yc+=y*c;
        sx+=output; sy+=glow; xx+=output*output; yy+=glow*glow; xy+=output*glow;
    }
    double corr=(n*xy-sx*sy)/std::sqrt((n*xx-sx*sx)*(n*yy-sy*sy));
    double yc_corr=(n*yc-ys*cs)/std::sqrt((n*y2-ys*ys)*(n*c2-cs*cs));
    if (std::abs(corr)>0.03 || std::abs(yc_corr)>0.03 || reused>n/100)
        throw std::runtime_error("independent effects use correlated dither");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dither-streams.cpp'
            executable = Path(temp) / 'dither-streams'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_iq_noise_filters_one_field_and_varies_impulse_sign(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        subframe = (ROOT / 'shaders' / 'subframe.inc').read_text(encoding='utf-8')
        shader = (ROOT / 'shaders_legacy' / 'iq-noise.slang').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        functions = '\n'.join((
            shader_function(common, 'uint hash_u32('),
            shader_function(common, 'float hash_float('),
            shader_function(common, 'vec2 box_muller('),
            shader_function(common, 'vec2 gaussian_noise2('),
            shader_function(subframe, 'uint temporal_frame_index('),
            shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::cos; using std::floor; using std::log; using std::max;
using std::min; using std::sin; using std::sqrt;
struct vec2 {
    float x,y;
    vec2(float a=0): x(a),y(a) {}
    vec2(float a,float b): x(a),y(b) {}
    vec2& operator+=(vec2 b) { x+=b.x; y+=b.y; return *this; }
};
vec2 operator+(vec2 a,vec2 b) { return {a.x+b.x,a.y+b.y}; }
vec2 operator-(vec2 a,vec2 b) { return {a.x-b.x,a.y-b.y}; }
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 operator*(vec2 a,float b) { return {a.x*b,a.y*b}; }
vec2 floor(vec2 v) { return {floor(v.x),floor(v.y)}; }
vec2 max(vec2 a,vec2 b) { return {max(a.x,b.x),max(a.y,b.y)}; }
struct ivec2 {
    int x,y;
    ivec2(vec2 a): x(int(a.x)),y(int(a.y)) {}
    ivec2(int a,int b): x(a),y(b) {}
};
ivec2 operator+(ivec2 a,ivec2 b) { return {a.x+b.x,a.y+b.y}; }
struct uvec2 {
    uint x,y;
    uvec2(uint a,uint b): x(a),y(b) {}
    uvec2(ivec2 a): x(uint(a.x)),y(uint(a.y)) {}
};
struct vec4 {
    vec2 rg;
    vec4(): rg(0) {}
    vec4(vec2 a,float,float): rg(a) {}
};
struct { vec2 xy; float z; } output_size = {{32768,1},1.0f/32768};
struct { decltype(output_size) OutputSize; uint FrameCount, CurrentSubFrame, TotalSubFrames; } config;
vec2 vTexCoord(0); vec4 FragColor; int Source;
vec4 texture(int,vec2) { return vec4(vec2(0),0,1); }
float db_to_linear(float db) { return std::pow(10.0f,db/20.0f); }
float NOISE_MODE=1, NOISE_AWGN_DB=0, NOISE_PHASE_JITTER_DEG=0;
float NOISE_GHOST1_DB=0, NOISE_GHOST1_PIX=0, NOISE_IMPULSE_RATE=0, NOISE_IMPULSE_DB=0;
'''
        checks = r'''
int main() {
    config.OutputSize=output_size;
    config.FrameCount=17;
    constexpr int n=32768;
    double sum=0, sq=0, cross=0;
    float previous=0;
    for (int i=0;i<n;++i) {
        vTexCoord=vec2((i+0.5f)/n,0.5f);
        render_sample();
        float sample=FragColor.rg.x;
        if (i) cross+=sample*previous;
        sum+=sample; sq+=sample*sample; previous=sample;
    }
    double mean=sum/n, variance=sq/n-mean*mean;
    double corr=(cross/(n-1)-mean*mean)/variance;
    if (std::abs(variance-0.375)>0.02 || std::abs(corr-2.0/3.0)>0.03)
        throw std::runtime_error("IQ noise is not a three-tap filtered noise field");
    NOISE_AWGN_DB=-1000;
    NOISE_IMPULSE_RATE=1000000;
    vTexCoord=vec2(0.5f/n,0.5f);
    int positive=0;
    for (uint frame=0;frame<512;++frame) {
        config.FrameCount=frame;
        render_sample();
        positive+=FragColor.rg.x>0;
    }
    if (positive<200 || positive>312)
        throw std::runtime_error("IQ impulse polarity is not time-varying and balanced");
    NOISE_IMPULSE_RATE=500000;
    int events=0;
    positive=0;
    for (int i=0;i<n;++i) {
        vTexCoord=vec2((i+0.5f)/n,0.5f);
        render_sample();
        events+=FragColor.rg.x!=0;
        positive+=FragColor.rg.x>0;
    }
    if (std::abs(events-n/2)>n/40 || std::abs(positive-events/2)>n/40)
        throw std::runtime_error("IQ impulse occurrence and polarity are correlated");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'iq-noise.cpp'
            executable = Path(temp) / 'iq-noise'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_modulator_leaks_the_carrier_not_dc(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'sys-ybr-yc-common.inc').read_text(encoding='utf-8')
        dsp = (ROOT / 'shaders' / 'dsp.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(dsp, 'float carrier_phase('),
            shader_function(shader, 'vec2 modulate_sys_component_yc(')
            .replace('component.gb', 'vec2(component.g, component.b)'),
            shader_function(shader, 'vec3 modulate_sys_component_yc3('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::cos; using std::floor; using std::max; using std::pow; using std::sin; using std::sqrt;
const float PI=3.14159265358979323846f, EPS=1e-6f;
float fract(float x) { return x-floor(x); }
float mod(float a,float b) { return a-b*floor(a/b); }
float mix(float a,float b,float t) { return a*(1-t)+b*t; }
struct vec2 {
    union { struct { float x,y; }; struct { float r,g; }; };
    vec2(float a,float b): x(a),y(b) {}
    vec2& operator+=(vec2 v) { x+=v.x; y+=v.y; return *this; }
};
vec2 operator*(float s,vec2 v) { return {s*v.x,s*v.y}; }
float dot(vec2 a,vec2 b) { return a.x*b.x+a.y*b.y; }
struct vec3 {
    float r,g,b;
    vec3(float red,float green,float blue): r(red),g(green),b(blue) {}
};
float CARRIER_SHAPE=0, ENCODER_SETUP=0;
float SVIDEO=0;
'''
        checks = r'''
void near(float actual,float expected) {
    if (std::abs(actual-expected)>1e-5f)
        throw std::runtime_error("carrier leakage mismatch: " + std::to_string(actual) + " vs " + std::to_string(expected));
}
int main() {
    float leak=std::pow(10.0f,-34.0f/20.0f);
    vec3 input={0.5f,0.2f,-0.1f};
    for (float svideo : {0.0f,1.0f}) {
        SVIDEO=svideo;
        for (int line : {0,1}) {
            float sign=line == 0 ? 1.0f : -1.0f;
            auto sine=modulate_sys_component_yc(input,1,line,1,4,0,0,1,0,0,0,1);
            auto cosine=modulate_sys_component_yc(input,0,line,1,4,0,0,1,0,0,0,1);
            auto split_sine=modulate_sys_component_yc3(input,1,line,1,4,0,0,1,0,0,0,1);
            auto split_cosine=modulate_sys_component_yc3(input,0,line,1,4,0,0,1,0,0,0,1);
            near(sine.g,0.492111f*input.g);
            near(cosine.g,sign*0.877283f*input.b);
            near(split_sine.g,0.492111f*input.g);
            near(split_sine.b,0);
            near(split_cosine.g,0);
            near(split_cosine.b,sign*0.877283f*input.b);
        }
    }
    for (int line : {0,1}) {
        for (int i=0;i<4;++i) {
            auto base=modulate_sys_component_yc(input,i,line,1,4,0,0,2,0.3f,0,0,1);
            auto with_leak=modulate_sys_component_yc(input,i,line,1,4,0,leak,2,0.3f,0,0,1);
            near(with_leak.r,base.r);
            near(with_leak.g-base.g,leak*std::cos(2*PI*i/4));
        }
    }
    auto shifted=modulate_sys_component_yc({0.5f,0,0},0,0,1,4,0.25f,leak,1,0,0,0,0);
    near(shifted.g,0);
    CARRIER_SHAPE=1;
    auto distorted=modulate_sys_component_yc({0.5f,0,0},0,0,1,8,0,leak,1,0,0,0,0);
    near(distorted.g,leak*(1+1.0f/3));
    for (float shape : {0.0f,1.0f}) {
        ENCODER_SETUP=0;
        SVIDEO=0;
        CARRIER_SHAPE=shape;
        auto monochrome=modulate_sys_component_yc(input,0,0,0,8,0,leak,2,0.3f,0,0,1);
        near(monochrome.g,0);
        near(monochrome.r,0.5f);
        for (float setup : {0.0f,1.0f}) {
            ENCODER_SETUP=setup;
            for (float svideo : {0.0f,1.0f}) {
                SVIDEO=svideo;
                for (int line : {0,1}) {
                    for (int i=0;i<4;++i) {
                        auto combined=modulate_sys_component_yc(
                            input,i,line,1,8,0.17f,leak,1.3f,0.2f,0.12f,5.0f,0.7f);
                        auto split=modulate_sys_component_yc3(
                            input,i,line,1,8,0.17f,leak,1.3f,0.2f,0.12f,5.0f,0.7f);
                        if (std::abs(split.r-combined.r)>1e-5f ||
                            std::abs(split.g+split.b-combined.g)>1e-5f)
                            throw std::runtime_error("YC3 channels do not recombine to YC");
                    }
                }
            }
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'carrier-leakage.cpp'
            executable = Path(temp) / 'carrier-leakage'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_famicom_carrier_off_averages_waveform_and_emphasis(self):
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

    def test_dac_carrier_off_preserves_luma_and_component(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders_legacy' / 'dac.slang').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render()', 1)
        main = main.replace('vTexCoord.xy', 'vTexCoord')
        harness = r'''
#include <cmath>
#include <stdexcept>
using std::isnan; using std::isinf;
using uint = unsigned int;
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 operator+(vec2 a,vec2 b) { return {a.x+b.x,a.y+b.y}; }
struct vec3 { union { struct { float x,y,z; }; struct { float r,g,b; }; };
    vec3(float a=0,float b=0,float c=0): x(a),y(b),z(c) {} };
vec3 operator+(vec3 a,vec3 b) { return {a.x+b.x,a.y+b.y,a.z+b.z}; }
vec3 operator*(vec3 a,vec3 b) { return {a.x*b.x,a.y*b.y,a.z*b.z}; }
struct vec4 { vec3 rgb; float a; vec4(float r=0,float g=0,float b=0,float d=0): rgb(r,g,b),a(d) {}
    vec4(vec3 c,float d): rgb(c),a(d) {} };
vec4 texture(int,vec2) { return vec4(0.4f,0.7f,0.3f,1); }
template<class T> T quantize_6bit(T a) { return a; }
template<class T> T quantize_8bit(T a) { return a; }
template<class T> T quantize_10bit(T a) { return a; }
template<class T> T quantize(T a,int) { return a; }
template<class T> T apply_dither(T a,int,int,vec2,uint,uint) { return a; }
vec3 unlimit_ycbcr(vec3 a,int) { return a; }
uint temporal_frame_index(uint,uint,uint) { return 0; }
struct { struct { vec2 xy; } OutputSize; uint FrameCount,CurrentSubFrame,TotalSubFrames; } config;
int Source; vec2 vTexCoord; vec3 gain(1,1,1),bias(0,0.2f,0.1f); vec4 FragColor;
float CarrierPresent=0, VIDEO_MODE=0, DITHER=0, DAC_BITS=8, WORKING_BITS=8, ENCODER_SETUP=0;
'''
        checks = r'''
int main() {
    auto near=[](float a,float b) { if (std::abs(a-b)>1e-5f) throw std::runtime_error("DAC output mismatch"); };
    render(); near(FragColor.rgb.r,0.4f); near(FragColor.rgb.g,0);
    VIDEO_MODE=1; render(); near(FragColor.rgb.r,0.4f); near(FragColor.rgb.g,0);
    VIDEO_MODE=2; render(); near(FragColor.rgb.r,0.4f); near(FragColor.rgb.g,0.9f);
    VIDEO_MODE=1; CarrierPresent=1; render();
    if (FragColor.rgb.g == 0) throw std::runtime_error("color carrier lost");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dac-carrier.cpp'
            executable = Path(temp) / 'dac-carrier'
            source.write_text(harness + main + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_yc_amplifier_does_not_restore_carrier_off_chroma(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'sys-yc-amp.slang').read_text(encoding='utf-8')
        main = shader_function(shader.split('#pragma stage fragment', 1)[1], 'void main()')
        main = main.replace('void main()', 'void render()', 1)
        harness = r'''
#include <cmath>
#include <stdexcept>
using std::isnan; using std::isinf;
struct vec2 { union { struct { float x,y; }; struct { float r,g; }; };
    vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 operator+(vec2 a,vec2 b) { return {a.x+b.x,a.y+b.y}; }
struct vec4 { vec2 rg; float b,a;
    vec4(float r,float g,float blue,float alpha): rg(r,g),b(blue),a(alpha) {}
    vec4(vec2 v,float blue,float alpha): rg(v),b(blue),a(alpha) {} };
vec4 texture(int,vec2) { return vec4(0.5f,0,0,1); }
int Source; vec2 vTexCoord,gain(2,2),bias(0.1f,0.2f); vec4 FragColor(0,0,0,0);
float CarrierPresent=0;
'''
        checks = r'''
int main() {
    render();
    if (std::abs(FragColor.rg.r-1.1f)>1e-5f || FragColor.rg.g!=0)
        throw std::runtime_error("carrier-off YC output mismatch");
    CarrierPresent=1; render();
    if (std::abs(FragColor.rg.g-0.2f)>1e-5f)
        throw std::runtime_error("carrier-on YC bias lost");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'yc-amp.cpp'
            executable = Path(temp) / 'yc-amp'
            source.write_text(harness + main + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_working_resampler_packs_independently_of_raster_width(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'sys-bandlimit.inc').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1)
        main = main.replace('    float input_data_limit =',
                            '    captured_floor = input_index_int; captured_fraction = frac_offset;\n'
                            '    float input_data_limit =')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::floor; using std::max; using std::pow; using std::clamp;
float max(float x,double y) { return std::max(x,float(y)); }
float clamp(float x,double a,double b) { return std::clamp(x,float(a),float(b)); }
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct ivec2 { int x,y; ivec2(int a,int b): x(a),y(b) {} };
struct vec4 {
    float r,g,b,a;
    vec4(float v=0): r(v),g(v),b(v),a(v) {}
    vec4(float x,float y,float z,float w): r(x),g(y),b(z),a(w) {}
    vec4& operator+=(vec4 v) { r+=v.r; g+=v.g; b+=v.b; a+=v.a; return *this; }
    vec4& operator/=(float v) { r/=v; g/=v; b/=v; a/=v; return *this; }
};
vec4 operator*(float s,vec4 v) { return vec4(s*v.r,s*v.g,s*v.b,s*v.a); }
struct Size { float x,y; vec2 xy; };
struct { Size OutputSize,SourceSize; } config;
struct { float Delta,taps; } pfilt;
struct { float sigma,t_limit,gain; } gfilt;
float InputPackedWidth,OutputPackedWidth,InputDataLength,OutputDataLength,InputTextureFits;
float OutputFrameWidth,OutputFrameHeight,InputFrameWidth,captured_floor,captured_fraction;
int profile_mode;
int Source; vec2 vTexCoord; vec4 FragColor;
#define OPTION_CRISPY
#define SYS_FILTER_TYPE 0.0
#define TIMING_PROFILE_MODE profile_mode
#define EPS 1.0e-6f
float gaussian(float,float) { return 1; }
vec4 texelFetch(int,ivec2 p,int) { return vec4(float(p.y*1024+p.x)); }
'''
        checks = r'''
void sample(int index,float expected) {
    int x=index%int(OutputPackedWidth), y=index/int(OutputPackedWidth);
    vTexCoord=vec2((x+0.5f)/2048,(y+0.5f)/2048);
    render_sample();
    if (FragColor.r!=expected) throw std::runtime_error("incorrect packed resampling");
}
int main() {
    config.OutputSize={2048,2048,{2048,2048}};
    config.SourceSize=config.OutputSize;
    InputPackedWidth=1024; InputDataLength=357364; InputTextureFits=1;
    InputFrameWidth=1364; OutputFrameWidth=1364; OutputDataLength=357364; OutputPackedWidth=1024;
    pfilt.Delta=1; pfilt.taps=1; gfilt.gain=1;
    sample(1023,1023); sample(1024,1024); sample(1364,1364);
    sample(357363,357363); sample(357364,0);
    vTexCoord=vec2((1024.5f)/2048,0.5f/2048);
    render_sample();
    if (FragColor.r!=0) throw std::runtime_error("storage padding is not blank");
    OutputFrameWidth=4092; OutputDataLength=1072092; OutputPackedWidth=2048; pfilt.Delta=3;
    sample(2047,682); sample(2048,683); sample(4092,1364);
    sample(1072091,357363); sample(1072092,0);
    profile_mode=5; InputFrameWidth=3413; OutputFrameWidth=2034; OutputDataLength=600000;
    InputDataLength=897487;
    double expected=260000.0*3413/2034;
    sample(260000,float(std::floor(expected+0.5)));
    if (captured_floor!=std::floor(expected) ||
        std::abs(captured_fraction-(expected-std::floor(expected)))>0.0001)
        throw std::runtime_error("working resampler lost the physical sample phase");
    InputTextureFits=0; render_sample();
    if (FragColor.r!=1 || FragColor.g!=0 || FragColor.b!=1)
        throw std::runtime_error("insufficient storage was not reported");
}
'''
        code = '\n'.join((
            shader_function(fragment, 'vec4 fetch_input_sample('),
            main,
        ))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'working-resampler.cpp'
            executable = Path(temp) / 'working-resampler'
            source.write_text(harness + code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_composite_modulator_uses_physical_line_not_storage_row(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'sys-ybr-yc-common.inc').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        fragment = shader.split('#pragma stage fragment', 1)[1]
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::isnan; using std::isinf;
using uint = unsigned int;
struct vec2 { union { struct { float x,y; }; struct { float r,g; }; }; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 mix(vec2 a,vec2 b,float v) { return {(1-v)*a.x+v*b.x,(1-v)*a.y+v*b.y}; }
struct vec3 { float r,g,b; vec3(float a=0,float c=0,float d=0): r(a),g(c),b(d) {} };
struct vec4 {
    vec3 rgb; float a;
    vec4(float v=0): rgb(v,v,v),a(v) {}
    vec4(float r,float g,float b,float a): rgb(r,g,b),a(a) {}
    vec4(vec2 v,float b,float a): rgb(v.x,v.y,b),a(a) {}
};
struct Size { float x,y; vec2 xy; };
struct { Size OutputSize,OriginalSize; uint FrameCount; } config;
struct { float CV_DIFFERENTIAL_GAIN; float CV_DIFFERENTIAL_PHASE; } global;
float FrameWidth,DataLength,StorageWidth,TextureFits,InitialSubcarrierPhaseFrac;
float Fs,Fsc,c_leakage,g_iq,p_iq,field_odd,PalMode; int Source,profile_mode;
#define vTimingProfileMode profile_mode
vec2 vTexCoord; vec4 FragColor;
#define SYS_COMPONENT_YC_MODE
#define SVIDEO 1.0
#define TIMING_PROFILE_MODE profile_mode
#define FIELD_ODD field_odd
#define raster_position(pattern, span, index, width) timing_profile_raster_position(profile_mode, config.OriginalSize.y, config.FrameCount, field_odd, index, width)
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
vec4 fetch_input_sample(int,vec2,float index,float width,float) {
    if (width!=1024) throw std::runtime_error("incorrect modulator input stride");
    return vec4(index,0,0,1);
}
vec2 modulate_sys_component_yc(vec3 component,float index,float line,float,float,float,float,float,float,float,float,float) {
    if (component.r!=index) throw std::runtime_error("incorrect modulator input index");
    return {index,line};
}
'''
        checks = r'''
void sample(int index,float line) {
    int x=index%1024,y=index/1024;
    vTexCoord=vec2((x+0.5f)/2048,(y+0.5f)/512);
    render_sample();
    if (FragColor.rgb.r!=index || FragColor.rgb.g!=line)
        throw std::runtime_error("modulator raster mapping differs");
}
int main() {
    config.OutputSize={2048,512,{2048,512}};
    config.OriginalSize={256,239,{256,239}};
    config.FrameCount=1; profile_mode=1; field_odd=0;
    FrameWidth=1364; DataLength=357364; StorageWidth=1024; TextureFits=1;
    sample(1023,0); sample(1024,0); sample(1363,0); sample(1364,1);
    sample(259*1364-5,258); sample(259*1364-4,259);
    sample(357363,261);
}
'''
        code = '\n'.join((
            shader_function(profiles, 'vec2 timing_profile_raster_position('),
            shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1),
        ))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'composite-modulator.cpp'
            executable = Path(temp) / 'composite-modulator'
            source.write_text(harness + code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_display_resampler_restores_physical_line_positions(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        profiles = timing_profile_source()
        contract = (ROOT / 'shaders' / 'contract.inc').read_text(encoding='utf-8')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::min; using std::max;
using std::sqrt; using std::log2; using std::exp2;
using uint = unsigned int;
float max(float x, double y) { return std::max(x,float(y)); }
float clamp(float v, float a, float b) { return std::clamp(v,a,b); }
float mix(float a,float b,float f) { return a*(1-f)+b*f; }
struct vec2 {
    float x,y;
    vec2(float a=0,float b=0): x(a),y(b) {}
};
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec3 {
    float r,g,b;
    vec3(float a=0): r(a),g(a),b(a) {}
    vec3(float a,float c,float d): r(a),g(c),b(d) {}
    vec3& operator+=(vec3 v) { r+=v.r; g+=v.g; b+=v.b; return *this; }
    vec3& operator/=(float v) { r/=v; g/=v; b/=v; return *this; }
};
vec3 operator*(float s,vec3 v) { return {s*v.r,s*v.g,s*v.b}; }
struct vec4 {
    vec3 rgb; float a;
    vec4(float x=0): rgb(x),a(x) {}
    vec4(vec3 c,float d): rgb(c),a(d) {}
    vec4(float r,float g,float b,float d): rgb(r,g,b),a(d) {}
};
struct Size { float x,y; vec2 xy; };
struct { Size OutputSize, OriginalSize, SourceSize; } config;
struct { uint FrameCount; float FIELD_ODD; } global;
struct { float Delta, taps; } pfilt;
float OutputFrameHeight, InputDataLength, OutputDataLength, InputFrameWidth, OutputFrameWidth;
float InputPackedWidth, InputTextureFits;
float DeskewSampleRatio, LineCarryClocksOut, ClockFactorOut, BaseFrameWidthOut;
float captured_floor, captured_fraction;
vec2 vTexCoord; vec4 FragColor; int Source, profile_mode;
#define TIMING_PROFILE_MODE profile_mode
#define raster_line_range(pattern, span, line, width) timing_profile_line_range(profile_mode, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, line, width)
#define OPTION_DEBUG
#define OPTION_CRISPY
#define DISPLAY_RGB_FILTER_BYPASS 1.0
#define DESKEW_BYPASS 0.0
#define EPS 1.0e-6f
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
float zoh_area(float,float,float) { return 1; }
vec4 fetch_input_sample(int,vec2,float index,float width,float) {
    if (width != 1024) throw std::runtime_error("incorrect packed input stride");
    return vec4(vec3(index),1);
}
'''
        checks = r'''
void sample(int x,int y,float expected,bool padding=false) {
    vTexCoord=vec2((x+0.5f)/2048,(y+0.5f)/512);
    render_sample();
    if (padding ? FragColor.a!=0 : (FragColor.a!=1 || FragColor.rgb.r!=expected)) {
        std::cerr << "at " << x << "," << y << " got " << FragColor.rgb.r << " expected " << expected << '\n';
        throw std::runtime_error("display row does not map to the physical stream");
    }
}
int main() {
    config.OutputSize={2048,512,{2048,512}};
    config.SourceSize={2048,512,{2048,512}};
    config.OriginalSize={256,239,{256,239}};
    profile_mode=1; global.FrameCount=1; global.FIELD_ODD=0;
    OutputFrameHeight=262; InputFrameWidth=1364; OutputFrameWidth=1364;
    BaseFrameWidthOut=1364;
    InputDataLength=OutputDataLength=357364; pfilt.Delta=1; pfilt.taps=1;
    InputPackedWidth=1024; InputTextureFits=1;
    ClockFactorOut=4; LineCarryClocksOut=0; DeskewSampleRatio=1;
    sample(1359,258,258*1364+1359);
    sample(1360,258,0,true);
    sample(0,259,259*1364-4);
    LineCarryClocksOut=3; DeskewSampleRatio=2;
    sample(0,259,259*1364-2);
    LineCarryClocksOut=0; DeskewSampleRatio=1;
    sample(1363,261,357363);
    OutputFrameWidth=2047; OutputDataLength=262*2047-6; pfilt.Delta=2047.0f/1364.0f;
    sample(0,259,float(std::floor(double(259*2047-6)*1364/2047+0.5)));
    sample(2041,258,0,true);
    profile_mode=2; global.FrameCount=0; config.OriginalSize.y=478;
    OutputFrameHeight=312; OutputFrameWidth=1364; InputFrameWidth=1364;
    InputDataLength=OutputDataLength=425572; pfilt.Delta=1;
    sample(1363,17,18*1364-1);
    sample(0,18,18*1364+4);
    sample(0,311,311*1364+4);
    sample(1363,311,312*1364+3);
    profile_mode=5; global.FrameCount=0; config.OriginalSize.y=240;
    BaseFrameWidthOut=3413;
    OutputFrameHeight=263; OutputFrameWidth=InputFrameWidth=2047;
    InputDataLength=OutputDataLength=std::ceil(897487.0*2047/3413);
    pfilt.Delta=1; LineCarryClocksOut=0;
    sample(2045,2,6138);
    sample(2046,2,6139);
    sample(0,3,6140);
    config.OriginalSize.y=480; InputFrameWidth=2047; OutputFrameWidth=1017;
    for (int frame : {0,1}) for (int line=0;line<(frame ? 262 : 263);++line) {
        global.FrameCount=frame;
        int clock_start=(line/2)*6825+(line%2)*3412;
        double expected=double(clock_start)*2047/3413;
        sample(0,line,float(std::floor(expected+0.5)));
        if (captured_floor!=std::floor(expected) ||
            std::abs(captured_fraction-(expected-std::floor(expected)))>0.0001)
            throw std::runtime_error("RGB horizontal sync phase mismatch");
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            for name in ('display-rgb-filter', 'hd-rgb-filter'):
                with self.subTest(shader=name):
                    extension = 'inc' if name == 'display-rgb-filter' else 'slang'
                    shader_root = 'shaders' if name == 'display-rgb-filter' else 'shaders_legacy'
                    source = (ROOT / shader_root / f'{name}.{extension}').read_text(encoding='utf-8')
                    fragment = source.split('#pragma stage fragment', 1)[1]
                    main = shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1)
                    main = main.split('    if (BW_MODE < 0.5)', 1)[0] + '    FragColor = vec4(color, 1.0);\n}\n'
                    main = main.replace('    vec3 color =',
                                        '    captured_floor = input_index_int; captured_fraction = frac_offset;\n'
                                        '    vec3 color =')
                    path = Path(temp) / 'display-raster.cpp'
                    executable = Path(temp) / 'display-raster'
                    code = '\n'.join((shader_function(contract, 'float contract_pixel_packed_width('),
                                      shader_function(contract, 'bool contract_pixel_texture_fits('),
                                      shader_function(contract, 'float contract_hsync_sample_offset('),
                                      shader_function(profiles, 'vec2 timing_profile_line_range('),
                                      shader_function(fragment, 'float compute_row_shift_output_samples('), main))
                    path.write_text(harness + code + checks, encoding='utf-8')
                    subprocess.run([compiler, '-std=c++17', '-O0', str(path), '-o', str(executable)], check=True)
                    subprocess.run([str(executable)], check=True)

    def test_ypbpr_modes_decode_standard_scaled_components(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'display-ypbpr.slang').read_text(encoding='utf-8')
        digital = (ROOT / 'shaders_legacy' / 'digital-direct-ybr.slang').read_text(encoding='utf-8')
        color = (ROOT / 'shaders' / 'color.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(color, 'vec3 rgb_to_luma_chroma('),
            shader_function(shader, 'vec3 display_ypbpr_luma_weights('),
            shader_function(shader, 'vec3 display_ypbpr_to_ybr('),
            shader_function(color, 'vec3 ybr_to_yuv('),
            shader_function(color, 'vec3 yuv_to_ybr('),
            shader_function(digital, 'vec3 digital_direct_to_ybr('),
            shader_function(color, 'vec3 luma_chroma_to_rgb(vec3 yuv, vec3 weights)'),
            shader_function(color, 'vec3 luma_chroma_to_rgb(vec3 yuv)'),
        ))
        harness = r'''
#include <cmath>
#include <stdexcept>
using std::floor;
using uint = unsigned int;
struct vec3 {
    union { struct { float r,g,b; }; struct { float x,y,z; }; };
    explicit vec3(float value): r(value),g(value),b(value) {}
    vec3(float red,float green,float blue): r(red),g(green),b(blue) {}
};
const vec3 RGB_TO_Y_601(0.299f,0.587f,0.114f);
float dot(vec3 a,vec3 b) { return a.r*b.r+a.g*b.g+a.b*b.b; }
float uintBitsToFloat(uint value) {
    union { uint u; float f; } bits = {value};
    return bits.f;
}
'''
        checks = r'''
void near(float actual,float expected) {
    if (std::abs(actual-expected)>1e-5f)
        throw std::runtime_error("YPbPr standard decode mismatch");
}
int main() {
    const float kr[3] = {0.299f,0.212f,0.2126f};
    const float kg[3] = {0.587f,0.701f,0.7152f};
    const float kb[3] = {0.114f,0.087f,0.0722f};
    const float samples[5][3] = {
        {0.2f,0.7f,0.1f},{0.8f,0.3f,0.9f},
        {1,0,0},{0,1,0},{0,0,1}
    };
    for (int mode=0;mode<3;++mode) {
        float pb_scale=0.5f/(1.0f-kb[mode]);
        float pr_scale=0.5f/(1.0f-kr[mode]);
        for (const auto& rgb : samples) {
            float y=kr[mode]*rgb[0]+kg[mode]*rgb[1]+kb[mode]*rgb[2];
            vec3 ypbpr(y,pb_scale*(rgb[2]-y),pr_scale*(rgb[0]-y));
            vec3 weights=display_ypbpr_luma_weights(float(mode));
            vec3 ybr=display_ypbpr_to_ybr(ypbpr,weights);
            near(ybr.r,y);
            near(ybr.g,rgb[2]-y);
            near(ybr.b,rgb[0]-y);
            vec3 decoded=luma_chroma_to_rgb(ybr,weights);
            near(decoded.r,rgb[0]);
            near(decoded.g,rgb[1]);
            near(decoded.b,rgb[2]);
            if (mode != 1) {
                vec3 direct=digital_direct_to_ybr(ypbpr,2.0f,mode == 0 ? 0.0f : 1.0f);
                near(direct.r,ybr.r);
                near(direct.g,ybr.g);
                near(direct.b,ybr.b);
            }
            if (mode == 0) {
                vec3 encoded=rgb_to_luma_chroma(vec3(rgb[0],rgb[1],rgb[2]));
                near(encoded.r,y);
                near(encoded.g,rgb[2]-y);
                near(encoded.b,rgb[0]-y);
                vec3 modulated=ybr_to_yuv(encoded);
                near(modulated.g,0.492111f*(rgb[2]-y));
                near(modulated.b,0.877283f*(rgb[0]-y));
                vec3 demodulated=yuv_to_ybr(vec3(
                    y,0.492111f*(rgb[2]-y),0.877283f*(rgb[0]-y)));
                near(demodulated.g,encoded.g);
                near(demodulated.b,encoded.b);
                vec3 svideo=luma_chroma_to_rgb(ybr);
                near(svideo.r,decoded.r);
                near(svideo.g,decoded.g);
                near(svideo.b,decoded.b);
            }
        }
    }
    vec3 invalid=display_ypbpr_luma_weights(3.0f);
    if (!std::isnan(invalid.r) || !std::isnan(invalid.g) || !std::isnan(invalid.b))
        throw std::runtime_error("invalid YPbPr mode was accepted");
    vec3 direct=digital_direct_to_ybr(vec3(0.5f,0.2f,-0.1f),0.0f,0.0f);
    vec3 restored=ybr_to_yuv(direct);
    near(restored.r,0.5f);
    near(restored.g,0.2f);
    near(restored.b,-0.1f);
    if (!std::isnan(digital_direct_to_ybr(vec3(0,0,0),2.0f,3.0f).r))
        throw std::runtime_error("invalid digital component mode was accepted");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'ypbpr.cpp'
            executable = Path(temp) / 'ypbpr'
            path.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(path), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

        for name in ('digital-direct-cv.json', 'digital-direct-rf.json'):
            stages = load_json('presetdata_legacy', 'pipelines', 'sys', name)['shaders']
            names = list(stages.values())
            self.assertEqual(names[names.index('dac') + 1:names.index('dac') + 3],
                             ['digital-direct-ybr', 'cv-mod'])

    def test_svideo_filter_deskews_packed_input_in_presentation_rows(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders' / 'display-ybr-filter.inc').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        contract = (ROOT / 'shaders' / 'contract.inc').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1)
        main = main.split('    if (DISPLAY_COMPONENT_FILTER_BYPASS > 0.5)', 1)[0] + '#endif\n}\n'
        main = main.replace('    vec4 center_sample =',
                            '    captured_fraction = frac_offset; captured_floor = input_index_int;\n'
                            '    vec4 center_sample =')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::min; using std::max;
using std::sqrt; using std::log2; using std::exp2;
using uint = unsigned int;
float max(float x,double y) { return std::max(x,float(y)); }
float clamp(float x,double a,float b) { return std::clamp(x,float(a),b); }
float mix(float a,float b,float v) { return a*(1-v)+b*v; }
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec4 {
    float r,g,b,a;
    vec4(float v=0): r(v),g(v),b(v),a(v) {}
    vec4(float x,float y,float z,float w): r(x),g(y),b(z),a(w) {}
};
struct Size { float x,y; vec2 xy; };
struct { Size OutputSize,SourceSize,OriginalSize; uint FrameCount; } config;
struct { float FIELD_ODD; } global;
struct { float Delta; } pfilt;
float OutputFrameHeight,InputDataLength,OutputDataLength,InputFrameWidth,OutputFrameWidth;
float InputPackedWidth,InputTextureFits;
float DeskewSampleRatio,LineCarryClocksOut,ClockFactorOut,BaseFrameWidthOut;
float deskew_bypass,captured_fraction,captured_floor; int profile_mode,Source; vec2 vTexCoord; vec4 FragColor;
#define TIMING_PROFILE_MODE profile_mode
#define raster_line_range(pattern, span, line, width) timing_profile_line_range(profile_mode, config.OriginalSize.y, config.FrameCount, global.FIELD_ODD, line, width)
#define OPTION_DEBUG
#define DISPLAY_COMPONENT_BYPASS 1.0
#define DESKEW_BYPASS deskew_bypass
#define EPS 1.0e-6f
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
vec4 fetch_input_sample(int,vec2,float index,float width,float) {
    if (width!=1024) throw std::runtime_error("incorrect S-video input stride");
    return vec4(index,0,0,1);
}
'''
        checks = r'''
void sample(int x,int y,float expected,bool padding=false) {
    vTexCoord=vec2((x+0.5f)/2048,(y+0.5f)/512);
    render_sample();
    if (padding ? FragColor.a!=0 : (FragColor.a!=1 || FragColor.r!=expected))
        throw std::runtime_error("S-video presentation mapping differs");
}
int main() {
    config.OutputSize={2048,512,{2048,512}};
    config.SourceSize={2048,512,{2048,512}};
    config.OriginalSize={256,239,{256,239}};
    config.FrameCount=1; global.FIELD_ODD=0; profile_mode=1;
    InputFrameWidth=OutputFrameWidth=1364; OutputFrameHeight=262;
    BaseFrameWidthOut=1364;
    InputDataLength=OutputDataLength=357364; pfilt.Delta=1;
    InputPackedWidth=1024; InputTextureFits=1;
    ClockFactorOut=4; LineCarryClocksOut=3; DeskewSampleRatio=1.5f;
    sample(0,259,259*1364-2);
    if (captured_fraction!=0.5f) throw std::runtime_error("fractional deskew was lost");
    sample(1360,258,0,true);
    deskew_bypass=1;
    sample(0,259,259*1364-4);
    profile_mode=5; config.OriginalSize={640,480,{640,480}};
    InputFrameWidth=2047; OutputFrameWidth=1017; BaseFrameWidthOut=3413;
    OutputFrameHeight=263; InputDataLength=538239; OutputDataLength=267455;
    LineCarryClocksOut=0; deskew_bypass=0;
    for (int frame : {0,1}) for (int line=0;line<(frame ? 262 : 263);++line) {
        config.FrameCount=frame;
        int clock_start=(line/2)*6825+(line%2)*3412;
        double expected=double(clock_start)*2047/3413;
        sample(0,line,float(std::floor(expected+0.5)));
        if (captured_floor!=std::floor(expected) ||
            std::abs(captured_fraction-(expected-std::floor(expected)))>0.0001)
            throw std::runtime_error("PSX horizontal sync phase mismatch");
    }
    deskew_bypass=1;
    sample(0,1,2047);
    if (captured_fraction!=0) throw std::runtime_error("deskew bypass did not preserve stored boundary");
    deskew_bypass=0;
    for (int mode : {1,2,3,6}) for (int frame : {0,1}) {
        profile_mode=mode; config.FrameCount=frame; config.OriginalSize.y=mode==6 ? 576 : 478;
        BaseFrameWidthOut=mode==6 ? 3405 : 1364;
        OutputFrameHeight=mode==6 ? (frame==0 ? 312 : 313) : (mode==2 ? (frame==0 ? 312 : 313) : (frame==0 ? 263 : 262));
        InputDataLength=OutputDataLength=1000000;
        for (int line=0;line<int(OutputFrameHeight);++line) {
            int clock_start=line*int(BaseFrameWidthOut);
            if (mode==2 && frame==0 && line>=18) clock_start+=4;
            double expected=double(clock_start)*2047/BaseFrameWidthOut;
            sample(0,line,float(std::floor(expected+0.5)));
            if (captured_floor!=std::floor(expected) ||
                std::abs(captured_fraction-(expected-std::floor(expected)))>0.0001)
                throw std::runtime_error("profile horizontal sync phase mismatch");
        }
    }
    for (int mode : {1,3}) {
        profile_mode=mode; config.FrameCount=1; config.OriginalSize.y=239;
        BaseFrameWidthOut=1364;
        for (int line=258;line<262;++line) {
            int clock_start=line*1364-(line>=259 ? 4 : 0);
            double expected=double(clock_start)*2047/1364;
            sample(0,line,float(std::floor(expected+0.5)));
            if (captured_floor!=std::floor(expected) ||
                std::abs(captured_fraction-(expected-std::floor(expected)))>0.0001)
                throw std::runtime_error("shortened SFC line sync phase mismatch");
        }
    }
}
'''
        code = '\n'.join((
            shader_function(contract, 'float contract_pixel_packed_width('),
            shader_function(contract, 'bool contract_pixel_texture_fits('),
            shader_function(contract, 'float contract_hsync_sample_offset('),
            shader_function(profiles, 'vec2 timing_profile_line_range('),
            shader_function(fragment, 'float compute_row_shift_output_samples('),
            main,
        ))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'svideo-deskew.cpp'
            executable = Path(temp) / 'svideo-deskew'
            source.write_text(harness + code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_standalone_deskew_tracks_physical_hsync(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        shader = (ROOT / 'shaders_legacy' / 'deskew.slang').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        contract = (ROOT / 'shaders' / 'contract.inc').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor;
using uint = unsigned int;
struct vec2 {
    float x,y;
    vec2(float v=0): x(v),y(v) {}
    vec2(float x,float y): x(x),y(y) {}
};
vec2 operator+(vec2 a,vec2 b) { return {a.x+b.x,a.y+b.y}; }
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec3 { float x,y,z; vec3(float v=0):x(v),y(v),z(v) {} };
struct vec4 { vec3 rgb; };
struct Size { float x,y; vec2 zw; };
struct { Size OriginalSize,SourceSize; } config;
struct { uint FrameCount; float FIELD_ODD; } global;
float LineCarryClocksOut,ClockFactorOut,SampleRatio,BaseFrameWidthOut,deskew_bypass;
int profile_mode,Source;
#define TIMING_PROFILE_MODE profile_mode
#define raster_line_range(pattern, span, line, width) timing_profile_line_range(profile_mode, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, line, width)
struct RasterExceptions { int x; };
#define vRasterExceptions (RasterExceptions{profile_mode > 0 ? 0 : -1})
#define DESKEW_BYPASS deskew_bypass
float mix(float a,float b,float t) { return a*(1-t)+b*t; }
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
vec4 texture(int,vec2 uv) { return {vec3(uv.x*config.SourceSize.x-0.5f)}; }
'''
        checks = r'''
int main() {
    config.OriginalSize.y=480; config.SourceSize={2048,512,{1.0f/2048,1.0f/512}};
    profile_mode=5; BaseFrameWidthOut=3413; ClockFactorOut=4; SampleRatio=1;
    for (int line=0;line<263;++line) {
        int clocks=(line/2)*6825+(line%2)*3412;
        double exact=double(clocks)*1017/3413;
        double shift=exact-std::ceil(exact);
        float actual=sample_deskewed(100,line,1017).x;
        if (std::abs(actual-(100+shift))>0.0001)
            throw std::runtime_error("standalone physical sync shift mismatch");
    }
    deskew_bypass=1;
    if (sample_deskewed(100,1,1017).x!=100)
        throw std::runtime_error("standalone deskew bypass mismatch");
    deskew_bypass=0; profile_mode=0; LineCarryClocksOut=3;
    if (sample_deskewed(100,3,1017).x!=101)
        throw std::runtime_error("legacy deskew changed");
}
'''
        code = '\n'.join((
            shader_function(contract, 'float contract_hsync_sample_offset('),
            shader_function(profiles, 'vec2 timing_profile_line_range('),
            shader_function(fragment, 'vec3 sample_deskewed('),
        ))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'standalone-deskew.cpp'
            executable = Path(temp) / 'standalone-deskew'
            source.write_text(harness + code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_profile_blanking_is_centered_in_presentation(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        beam = (ROOT / 'shaders' / 'beam.inc').read_text(encoding='utf-8')
        function = shader_function(beam, 'vec2 active_center_offset(')
        harness = r'''
#include <cmath>
#include <stdexcept>
struct vec2 {
    float x, y;
    vec2(float x, float y) : x(x), y(y) {}
};
''' + function + r'''
void check(float height, float width, float source_height, float factor, bool interlaced,
           float expected_x, float expected_y) {
    vec2 result = active_center_offset(1364, height, width, source_height, factor, 18, 252, interlaced);
    if (std::abs(result.x - expected_x) > 1e-6f || std::abs(result.y - expected_y) > 1e-6f)
        throw std::runtime_error("physical active area is not centered");
}
int main() {
    check(262, 256, 224, 4, false, 764.0f / 1364 - 0.5f, 130.0f / 262 - 0.5f);
    check(312, 512, 239, 2, false, 764.0f / 1364 - 0.5f, 137.5f / 312 - 0.5f);
    check(262.5f, 256, 448, 4, true, 764.0f / 1364 - 0.5f, 260.0f / 525 - 0.5f);
    check(312.5f, 512, 478, 2, true, 764.0f / 1364 - 0.5f, 275.0f / 625 - 0.5f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'center.cpp'
            executable = Path(temp) / 'center-test'
            source.write_text(harness, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_beam_uses_stable_interlaced_presentation_height(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        beam = (ROOT / 'shaders' / 'beam.inc').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        vertex = beam.split('#pragma stage vertex', 1)[1].split('#pragma stage fragment', 1)[0]
        main = shader_function(vertex, 'void main()').replace('void main()', 'void render_vertex()', 1)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::floor; using std::max;
using uint = unsigned int;
float max(float x, double y) { return std::max(x,float(y)); }
struct vec2 {
    float x,y;
    vec2(float a=0,float b=0): x(a),y(b) {}
};
struct Size { float x,y; vec2 xy; };
struct { Size OriginalSize,SourceSize; float H_FREQ_MODE; } config;
struct { float OriginalFPS,FIELD_ODD,TIMING_PROFILE,TIMING_MODE,REGION_SELECT_525,REGION_SELECT_625; uint FrameCount; int MVP; } global;
int Position,gl_Position,profile_mode,selection_count;
int timing_profile_select(float, vec2, float, float, float, float) { ++selection_count; return profile_mode; }
vec2 TexCoord,vTexCoord,ActiveCenterOffset;
float maskAR,OriginalFrameWidth,OriginalFrameHeight,OriginalFullFrameHeight;
float IsInterlaced,OutputFrameWidth,OutputFrameHeight;
#define TIMING_PROFILE_MODE profile_mode
#define V_FREQ_MODE timing_profile_v_mode(profile_mode, config.OriginalSize.y, 6)
#define V_FREQ timing_profile_v_freq(profile_mode, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, 262.5)
#define ASPECT 0.0
#define SC_FREQ_MODE 0.0
#define SC_FREQ 0.0
#define PIXEL_CLOCK_MODE 0.0
#define PIXEL_CLOCK 0.0
#define H_FREQ_MODE 0.0
#define H_FREQ 0.0
#define DSP_WORKING_FS 0.0
#define DSP_OUTPUT_FS 0.0
#define H_BLANK_FUZZ 0.0
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
float contract_output_sample_rate(float,float,float,float,float,float,float,float,float) { return 1; }
float contract_display_frame_width(vec2,float,float,float,float,float,float,float,float) { return 341; }
float contract_output_frame_width(float,float,float,float,float,float,float,float,float) { return 1364; }
double timing_profile_rate_width(int, double width, float) { return width; }
float contract_frame_height(vec2,float,float,float v,float,float,float,float,float,float) { return v; }
float contract_full_frame_height(vec2,float,float mode,float v,float,float,float,float,float,float) {
    return mode > 5.5f ? 2*v : v;
}
float contract_is_interlaced(vec2,float,float mode,float,float,float,float,float,float,float) {
    return mode > 5.5f;
}
float contract_clocks_per_line(float,float,float,float,float,float,float) { return 1364; }
float contract_clock_factor(float,float,float,float,float,float,float,float,float) { return 4; }
float timing_profile_top_blank_lines(int, float) { return 18; }
float timing_profile_left_blank_cycles(int, float) { return 252; }
float timing_profile_clock_factor(int, float, float legacy) { return legacy; }
float timing_profile_active_top(int, float, float legacy) { return legacy; }
float timing_profile_active_left(int, float, float, float, float legacy) { return legacy; }
float timing_profile_centered_overscan(int, float) { return 0; }
'''
        checks = r'''
void check(int mode, float source_height, float field_height, float expected_full, float expected_output) {
    profile_mode=mode;
    config.OriginalSize={256,field_height,{256,field_height}};
    config.SourceSize={2048,source_height,{2048,source_height}};
    float first_offset=0;
    for (int reversed=0; reversed<2; ++reversed) {
        global.FIELD_ODD=float(reversed);
        for (uint frame=0; frame<2; ++frame) {
            global.FrameCount=frame;
            selection_count=0;
            render_vertex();
            if (selection_count!=1)
                throw std::runtime_error("profile selection repeated in vertex");
            if (OriginalFullFrameHeight != expected_full || OutputFrameHeight != expected_output
                || OriginalFrameHeight != expected_full/2)
                throw std::runtime_error("interlaced presentation height changed");
            if (frame==0 && reversed==0) first_offset=ActiveCenterOffset.y;
            if (std::abs(ActiveCenterOffset.y-first_offset)>1e-6f)
                throw std::runtime_error("interlaced active center changed");
        }
    }
}
int main() {
    check(1,626,448,525,525);
    check(1,1049,478,525,525);
    check(3,1080,448,525,1050);
    check(2,626,478,625,625);
    check(2,1250,448,625,1250);
    check(0,626,448,525,525);
    profile_mode=1;
    config.OriginalSize={256,224,{256,224}};
    config.SourceSize={2048,626,{2048,626}};
    render_vertex();
    if (OriginalFrameHeight!=262 || OutputFrameHeight!=524 || IsInterlaced!=0)
        throw std::runtime_error("progressive presentation changed");
}
'''
        functions = '\n'.join((
            shader_function(profiles, 'float timing_profile_v_mode('),
            shader_function(profiles, 'float timing_profile_v_freq('),
            shader_function(profiles, 'float timing_profile_full_frame_height('),
            shader_function(vertex, 'vec2 active_center_offset('),
            main,
        ))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'beam.cpp'
            executable = Path(temp) / 'beam-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_sd_outputs_fit_canonical_pal_at_16_mhz(self):
        width = canonical_pal_width(16.0e6)
        for pipeline, stage in (
                ('crt-rgb-sd.json', 'input'),
                ('crt-yc-sd.json', 'filter'),
                ('crt-cv-sd.json', 'filter')):
            with self.subTest(pipeline=pipeline):
                settings = load_json('presetdata', 'pipelines', 'disp', pipeline)['options'][stage]
                self.assertEqual(settings['scale_type'], ['absolute', 'absolute'])
                self.assertEqual(settings['scale'][1], 512)
                self.assertGreaterEqual(settings['scale'][0], width)

    def test_rgb_working_output_fits_canonical_pal_at_32_mhz(self):
        settings = load_json('presetdata', 'pipelines', 'sys', 'rgb.json')['options']['bandlimit']
        samples = canonical_pal_width(32.0e6) * 313
        stride = 2 ** ((samples - 1).bit_length() // 2 + (samples - 1).bit_length() % 2)
        self.assertEqual(settings['scale_type'], ['absolute', 'absolute'])
        self.assertGreaterEqual(settings['scale'][0], stride)
        self.assertGreaterEqual(settings['scale'][1], (samples + stride - 1) // stride)


if __name__ == '__main__':
    unittest.main()
