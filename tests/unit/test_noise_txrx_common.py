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


class NoiseFunctionTests(unittest.TestCase):
    def test_trace_sampling_interpolation_and_causal_differences(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        trace = (include / 'noise-trace.inc').read_text(encoding='utf-8')
        noise = (include / 'noise-sampling.inc').read_text(encoding='utf-8')
        structure = ('struct NoiseTraceSampling' +
                     trace.split('struct NoiseTraceSampling', 1)[1].split('};', 1)[0] + '};')
        functions = '\n'.join((
            shader_function(noise, 'float trace_mean_delta_v_span('),
            shader_function(trace, 'float trace_subcarrier('),
            shader_function(trace, 'vec4 sample_trace_noise_signal(sampler2D source, int '),
            shader_function(trace, 'vec4 sample_trace_noise_signal(sampler2D source, float '),
            shader_function(trace, 'vec4 sample_trace_delta_v_level('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::floor; using std::max; using std::min;
float min(double a, float b) { return std::min(float(a), b); }
float clamp(float x, float a, float b) { return std::clamp(x, a, b); }
float mod(float x, float y) { return x - y * std::floor(x / y); }
struct vec2 { float x, y; };
struct vec3 { float r, g, b; };
struct vec4 { vec3 rgb; float a; };
vec4 operator-(vec4 a, vec4 b) {
    return {{a.rgb.r-b.rgb.r, a.rgb.g-b.rgb.g, a.rgb.b-b.rgb.b}, a.a-b.a};
}
vec4 mix(vec4 a, vec4 b, float t) {
    return {{a.rgb.r+(b.rgb.r-a.rgb.r)*t, a.rgb.g+(b.rgb.g-a.rgb.g)*t,
             a.rgb.b+(b.rgb.b-a.rgb.b)*t}, a.a+(b.a-a.a)*t};
}
using sampler2D = int;
int latest_sample = 0;
vec4 sample_noise_input(sampler2D, vec2, int index, float, float) {
    if (index > latest_sample) throw std::runtime_error("future sample read");
    float x = float(index);
    return {{x, 2*x, 3*x}, 9};
}
vec3 rgb_to_luma_chroma(vec3 rgb) { return {rgb.r + 2*rgb.g, 0, 0}; }
const float PI = 3.14159265359f;
float carrier_phase(float index, float f, float fs, float phase) {
    float cycles = index*f/fs + phase;
    return cycles - floor(cycles);
}
'''
        checks = r'''
void near(float actual, float expected) {
    if (std::abs(actual - expected) > 1e-4f)
        throw std::runtime_error("trace sample differs");
}
int main() {
    NoiseTraceSampling state = {{16, 1}, 16, 10, 0, 8, 1, 0.1f};
    latest_sample = 9;
    vec4 signal = sample_trace_noise_signal(0, 1.5f, state);
    near(signal.rgb.r, 1.5f); near(signal.a, 0);
    state.trace_layout = 1;
    signal = sample_trace_noise_signal(0, 1.5f, state);
    near(signal.a, 7.5f);
    state.trace_layout = 2;
    signal = sample_trace_noise_signal(0, 1.5f, state);
    near(signal.a, trace_subcarrier(1.5f, state.fsc, state.fs, state.initial_subcarrier_phase_frac));
    signal = sample_trace_noise_signal(0, -2.0f, state);
    near(signal.rgb.r, 0);
    near(signal.a, trace_subcarrier(0, state.fsc, state.fs, state.initial_subcarrier_phase_frac));
    signal = sample_trace_noise_signal(0, 20.0f, state);
    near(signal.rgb.r, 9);
    state.trace_layout = 1;
    latest_sample = 8;
    vec4 delta = sample_trace_delta_v_level(0, 8, 2, 1, 2, state);
    near(delta.rgb.r, 3.25f); near(delta.a, 16.25f);
    // Fractional sampling fetches the next neighbor even when its weight is zero.
    latest_sample = 1;
    delta = sample_trace_delta_v_level(0, 0, 2, 0, 0, state);
    near(delta.rgb.r, 0); near(delta.a, 0);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'trace-sampling.cpp'
            executable = Path(temp) / 'trace-sampling-test'
            source.write_text(harness + structure + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_noise_frame_domains_and_capacity(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        frame = (include / 'noise-frame.inc').read_text(encoding='utf-8')
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        dsp = (include / 'dsp.inc').read_text(encoding='utf-8')
        structure = 'struct NoiseFrame' + frame.split('struct NoiseFrame', 1)[1].split('};', 1)[0] + '};'
        functions = '\n'.join((
            shader_function(contract, 'float contract_data_length('),
            shader_function(contract, 'float contract_pixel_packed_width('),
            shader_function(contract, 'bool contract_pixel_texture_fits('),
            shader_function(dsp, 'int dyadic_max_lod('),
            shader_function(frame, 'NoiseFrame noise_frame('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::exp2; using std::log2; using std::sqrt;
using std::min;
using uint = unsigned int;
template <typename A, typename B> double max(A a, B b) { return std::max(double(a), double(b)); }
struct vec2 {
    float x, y;
    vec2(float a, float b) : x(a), y(b) {}
};
const float DSP_SD_WORKING_FS = 32.0e6f;
const float DSP_SD_IQ_WORKING_FS = DSP_SD_WORKING_FS / 2.0f;
double contract_frame_width(int mode) {
    if (mode != 3) throw std::runtime_error("incorrect mode");
    return 10.0;
}
double contract_working_frame_width(int mode, float rate) {
    if (mode != 3 || rate != 32.0f) throw std::runtime_error("incorrect mode or rate");
    return 20.0;
}
float timing_profile_v_freq(int mode, float height, uint frame, float odd, float fallback) {
    if (mode != 3 || height != 240 || frame != 7 || odd != 1 || fallback != 59.94f)
        throw std::runtime_error("incorrect timing inputs");
    return 10.0f;
}
float timing_profile_storage_length(int mode, float height, uint frame, float odd,
                                    double width, float nominal) {
    if (mode != 3 || height != 240 || frame != 7 || odd != 1 || nominal != width * 10)
        throw std::runtime_error("incorrect storage inputs");
    return nominal + 1.0f;
}
'''
        checks = r'''
int main() {
    for (int domain = 0; domain < 3; ++domain) {
        bool pixel = domain == 0, iq = domain == 2;
        float length = domain == 1 ? 201 : 101;
        float width = domain == 1 ? 20 : 10;
        float height = domain == 1 ? 13 : 7;
        NoiseFrame result = noise_frame(3, vec2(320, 240), vec2(16, height),
            vec2(16, height), 7, 1, pixel, iq, 21);
        if (result.frame_width != width || result.data_length != length ||
            result.storage_width != 16 || result.texture_fits != 1 ||
            result.max_lod != (domain == 1 ? 8 : 7))
            throw std::runtime_error("incorrect noise frame");
        result = noise_frame(3, vec2(320, 240), vec2(15, height),
            vec2(16, height), 7, 1, pixel, iq, 3);
        if (result.texture_fits != 0 || result.max_lod != 2)
            throw std::runtime_error("source capacity or LOD cap ignored");
        result = noise_frame(3, vec2(320, 240), vec2(16, height),
            vec2(16, height - 1), 7, 1, pixel, iq, 21);
        if (result.texture_fits != 0) throw std::runtime_error("undersized output accepted");
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'noise-frame.cpp'
            executable = Path(temp) / 'noise-frame-test'
            source.write_text(harness + structure + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_trace_mean_delta_v_span_distribution_mean(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        noise = (ROOT / 'shaders' / 'include' / 'noise-sampling.inc').read_text(encoding='utf-8')
        function = shader_function(noise, 'float trace_mean_delta_v_span(')
        harness = r'''
#include <cmath>
#include <stdexcept>
float TXRX_NOISE_SAMPLING;
'''
        checks = r'''
void near(float actual, double expected) {
    if (std::abs(double(actual) - expected) > 0.1)
        throw std::runtime_error("trace span is not the selected distribution mean");
}
int main() {
    for (int lod=0; lod<=20; ++lod) {
        int span = 1 << lod;
        int half_span = span >> 1;
        TXRX_NOISE_SAMPLING = 0.0f;
        near(trace_mean_delta_v_span(lod, TXRX_NOISE_SAMPLING), span);
        if (lod == 0) continue;

        TXRX_NOISE_SAMPLING = 1.0f;
        near(trace_mean_delta_v_span(lod, TXRX_NOISE_SAMPLING), (3.0 * half_span + 1.0) / 2.0);

        TXRX_NOISE_SAMPLING = 2.0f;
        double expected = 0.0;
        for (int j=0; j<half_span; ++j) {
            double probability = (2.0 * half_span - 1.0 - 2.0 * j) /
                (double(half_span) * half_span);
            expected += (half_span + 1 + j) * probability;
        }
        near(trace_mean_delta_v_span(lod, TXRX_NOISE_SAMPLING), expected);
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'trace-span-mean.cpp'
            executable = Path(temp) / 'trace-span-mean-test'
            source.write_text(harness + function + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_txrx_noise_polarity_signed_and_unbiased(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        noise = (ROOT / 'shaders' / 'include' / 'noise-sampling.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(random, 'uint hash_u32('),
            shader_function(noise, 'uint noise_frame_tick('),
            shader_function(noise, 'float txrx_noise_polarity('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
uint max(uint a, uint b) { return std::max(a,b); }
uint clamp(uint x, uint a, uint b) { return std::clamp(x,a,b); }
struct { uint FrameCount, CurrentSubFrame, TotalSubFrames; } global;
'''
        checks = r'''
int main() {
    global = {1234u, 1u, 1u};
    double sum = 0.0;
    constexpr int sample_count = 131072;
    for (int i=0; i<sample_count; ++i) {
        float polarity = txrx_noise_polarity(i, global.FrameCount, global.CurrentSubFrame, global.TotalSubFrames);
        if (polarity != -1.0f && polarity != 1.0f)
            throw std::runtime_error("noise polarity is not signed unit magnitude");
        sum += polarity;
        if (polarity != txrx_noise_polarity(i, global.FrameCount, global.CurrentSubFrame, global.TotalSubFrames))
            throw std::runtime_error("noise polarity is not reproducible");
    }
    if (std::abs(sum / sample_count) > 0.01)
        throw std::runtime_error("rectified noise retains a DC offset");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'noise-polarity.cpp'
            executable = Path(temp) / 'noise-polarity-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

