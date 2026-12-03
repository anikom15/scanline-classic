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
    def test_trace_mean_delta_v_span_distribution_mean(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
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
        near(trace_mean_delta_v_span(lod), span);
        if (lod == 0) continue;

        TXRX_NOISE_SAMPLING = 1.0f;
        near(trace_mean_delta_v_span(lod), (3.0 * half_span + 1.0) / 2.0);

        TXRX_NOISE_SAMPLING = 2.0f;
        double expected = 0.0;
        for (int j=0; j<half_span; ++j) {
            double probability = (2.0 * half_span - 1.0 - 2.0 * j) /
                (double(half_span) * half_span);
            expected += (half_span + 1 + j) * probability;
        }
        near(trace_mean_delta_v_span(lod), expected);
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
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(random, 'uint hash_u32('),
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
        float polarity = txrx_noise_polarity(i);
        if (polarity != -1.0f && polarity != 1.0f)
            throw std::runtime_error("noise polarity is not signed unit magnitude");
        sum += polarity;
        if (polarity != txrx_noise_polarity(i))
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

