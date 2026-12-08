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

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function, timing_profile_source


class DacNoiseFunctionTests(unittest.TestCase):
    def test_blue_noise_switch_power_and_independent_channels(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        shader = (ROOT / 'shaders' / 'noise-dac.slang').read_text(encoding='utf-8')
        functions = '\n'.join(
            [shader_function(random, signature) for signature in (
                'uint hash_u32(', 'float hash_float(', 'vec2 box_muller(',
                'vec4 gaussian_noise4(', 'float tpdf_blue_noise_1x(')]
            + [shader_function(shader, 'vec4 compute_dac_noise(')]
        )
        fragment = shader.split('#pragma stage fragment', 1)[1]
        render = shader_function(fragment, 'void main(').replace('void main(', 'void render(', 1)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::cos; using std::floor; using std::log; using std::max; using std::sin; using std::sqrt;
struct ivec2;
struct uvec2 { uint x,y; uvec2(uint a,uint b): x(a),y(b) {} uvec2(ivec2); };
struct vec2 {
    float x,y;
    vec2(float a): x(a),y(a) {}
    vec2(float a,float b): x(a),y(b) {}
    vec2(uvec2 v): x(float(v.x)),y(float(v.y)) {}
};
vec2 floor(vec2 v) { return {floor(v.x),floor(v.y)}; }
vec2 max(vec2 a,vec2 b) { return {max(a.x,b.x),max(a.y,b.y)}; }
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct ivec2 { int x,y; ivec2(vec2 v): x(int(v.x)),y(int(v.y)) {} };
uvec2::uvec2(ivec2 v): x(uint(v.x)),y(uint(v.y)) {}
struct vec4 {
    float x,y,z,w;
    vec4(float a): x(a),y(a),z(a),w(a) {}
    vec4(float a,float b,float c,float d): x(a),y(b),z(c),w(d) {}
};
vec4 operator*(float s, vec4 v) { return {s*v.x,s*v.y,s*v.z,s*v.w}; }
vec4 operator+(vec4 a, vec4 b) { return {a.x+b.x,a.y+b.y,a.z+b.z,a.w+b.w}; }
struct Size { vec2 xy; };
struct {
    float DAC_NOISE_BLUE=0, DAC_NOISE_BYPASS=0, DAC_NOISE_AWGN_DB=0, DAC_NOISE_JITTER_UI=0;
    uint FrameCount=0, CurrentSubFrame=0, TotalSubFrames=1;
    Size OutputSize{{16,16}}, SourceSize{{16,16}};
} config;
#define DAC_NOISE_BYPASS config.DAC_NOISE_BYPASS
#define DAC_NOISE_AWGN_DB config.DAC_NOISE_AWGN_DB
#define DAC_NOISE_JITTER_UI config.DAC_NOISE_JITTER_UI
#define CURRENT_SUBFRAME config.CurrentSubFrame
#define TOTAL_SUBFRAMES config.TotalSubFrames
struct NoiseDACState { float packed_width=16, texture_fits=1, data_length=256, frame_width=16; } vNoiseState;
vec2 vTexCoord{3.5f/16,2.5f/16};
vec4 FragColor(0), jittered(0.1f,0.2f,0.3f,0.4f), raw(0.5f,0.6f,0.7f,0.8f);
int Source=0, vRasterPattern=0, vRasterExceptions=0;
vec2 raster_position(int,int,float index,float) { return {float(int(index)%16),floor(index/16)}; }
vec4 fetch_input_sample(int,vec2,float,float,float) { return raw; }
uint temporal_frame_index(uint frame,uint,uint) { return frame; }
float compute_jitter_samples(float,int,uint,float) { return 0.25f; }
vec4 sample_signal_linear(float index,NoiseDACState) {
    if (index!=35.25f) throw std::runtime_error("jittered index changed");
    return jittered;
}
float db_to_linear(float value) { return value; }
'''
        checks = r'''
int main() {
    double sum[4]={}, sq[4]={}, cross[4][4]={}, adjacent[4]={};
    double gaussian_sum[4]={}, gaussian_sq[4]={};
    int count=0;
    for (uint frame=0;frame<64;++frame) for (uint y=0;y<16;++y)
        for (uint x=0;x<256;++x) {
            uvec2 p(x,y);
            config.DAC_NOISE_BLUE=0;
            vec4 normal=compute_dac_noise(p,frame);
            vec4 original=gaussian_noise4(p,frame,0xD3ADB33Fu);
            if (normal.x!=original.x || normal.y!=original.y || normal.z!=original.z || normal.w!=original.w)
                throw std::runtime_error("default Gaussian noise changed");
            config.DAC_NOISE_BLUE=1;
            vec4 v=compute_dac_noise(p,frame);
#ifndef OPTION_DEBUG
            if (v.x!=normal.x || v.y!=normal.y || v.z!=normal.z || v.w!=normal.w)
                throw std::runtime_error("non-debug build changed Gaussian noise");
#else
            vec4 left=compute_dac_noise(uvec2(x-1u,y),frame);
            double a[4]={v.x,v.y,v.z,v.w}, l[4]={left.x,left.y,left.z,left.w};
            double g[4]={normal.x,normal.y,normal.z,normal.w};
            for (int c=0;c<4;++c) {
                sum[c]+=a[c]; sq[c]+=a[c]*a[c];
                gaussian_sum[c]+=g[c]; gaussian_sq[c]+=g[c]*g[c];
                for (int d=c+1;d<4;++d) cross[c][d]+=a[c]*a[d];
                adjacent[c]+=a[c]*l[c];
            }
            ++count;
#endif
        }
#ifdef OPTION_DEBUG
    for (int c=0;c<4;++c) {
        double mean=sum[c]/count, variance=sq[c]/count-mean*mean;
        double gaussian_mean=gaussian_sum[c]/count;
        double gaussian_variance=gaussian_sq[c]/count-gaussian_mean*gaussian_mean;
        if (std::abs(mean)>0.01 || std::abs(variance-1.0)>0.03 ||
            std::abs(variance/gaussian_variance-1.0)>0.04 ||
            std::abs(adjacent[c]/count/variance+0.5)>0.03)
            throw std::runtime_error("blue DAC noise power or correlations are incorrect");
        for (int d=c+1;d<4;++d)
            if (std::abs(cross[c][d]/count)>0.03)
                throw std::runtime_error("DAC noise channels are correlated");
    }
#endif
    config.FrameCount=7;
    for (float blue : {0.0f,1.0f}) {
        config.DAC_NOISE_BLUE=blue;
        DAC_NOISE_AWGN_DB=0.25f;
        render();
        vec4 expected=jittered+0.25f*compute_dac_noise(uvec2(3,2),7);
        if (FragColor.x!=expected.x || FragColor.y!=expected.y ||
            FragColor.z!=expected.z || FragColor.w!=expected.w ||
            FragColor.w==jittered.w)
            throw std::runtime_error("DAC noise did not affect all four signal channels");
    }
#ifdef OPTION_DEBUG
    DAC_NOISE_BYPASS=1;
    render();
    if (FragColor.x!=raw.x || FragColor.y!=raw.y || FragColor.z!=raw.z || FragColor.w!=raw.w)
        throw std::runtime_error("DAC noise bypass changed the input");
#endif
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dac-noise.cpp'
            executable = Path(temp) / 'dac-noise'
            source.write_text(harness + functions + render + checks, encoding='utf-8')
            for debug in (False, True):
                options = ['-DOPTION_DEBUG'] if debug else []
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source),
                                '-o', str(executable)], check=True)
                subprocess.run([str(executable)], check=True)

    def test_dac_shader_compiles_with_and_without_debug(self):
        compiler = shutil.which('glslangValidator')
        if compiler is None:
            self.skipTest('glslangValidator is required to compile shader stages')

        def expand(path):
            if path.name == 'timing-profiles.inc':
                return timing_profile_source()
            return re.sub(r'(?m)^#include "([^"]+)"\s*$',
                          lambda match: expand(path.parent / match.group(1)),
                          path.read_text(encoding='utf-8'))

        source = expand(ROOT / 'shaders' / 'noise-dac.slang')
        common, stages = source.split('#pragma stage vertex', 1)
        vertex, fragment = stages.split('#pragma stage fragment', 1)
        common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / f'noise-dac.{stage}' for stage in ('vert', 'frag')]
            for path, body in zip(paths, (vertex, fragment)):
                path.write_text(common + body, encoding='utf-8')
            for debug in (False, True):
                options = ['-DOPTION_DEBUG=1'] if debug else []
                subprocess.run([compiler, '-V', *options, '-l', '-o', str(Path(temp) / 'shader.spv'),
                                *(str(path) for path in paths)], check=True)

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

