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

import contextlib
import cmath
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build
from test_dyadic_pyramid import shader_function
from scripts.generate_filter_taps import (
    _butterworth_taps,
    _gaussian_taps,
    _kaiser_taps,
    _iq_coefficients,
    _sigma,
    calculate_filter_taps,
    generate_filter_taps,
)


class FilterTapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'shaders', self.root / 'shaders')

    def results(self):
        return {name: designs for name, _, designs in calculate_filter_taps(self.root)}

    def test_reference_designs(self):
        sigma = _sigma(0.6e6, 30.0)
        self.assertEqual(_gaussian_taps(sigma, 32.0e6, 0.01), 137)
        self.assertEqual(_butterworth_taps(
            0.6e6, 30.0, 32.0e6, 0.01, 1.19209289551e-7,
            guarded_sigma=True, clamp_cutoff=False), 124)
        self.assertEqual(_kaiser_taps(32.0e6, 0.5e6, 40.0), 143)

    def test_sd_display_filter_rejects_output_nyquist(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        window = (ROOT / 'shaders' / 'window.inc').read_text(encoding='utf-8')
        shader = (ROOT / 'shaders' / 'display-rgb-filter.inc').read_text(encoding='utf-8')
        self.assertIn('kfilt.fc_norm = cutoff / WorkingSampleRate;', shader)
        self.assertIn('cutoff, stopband, WorkingSampleRate, KAISER_ATTEN_DB', shader)
        functions = '\n'.join(shader_function(window, signature) for signature in (
            'float sinc(', 'float kaiser_i0(', 'float kaiser(', 'float kaiser_beta_from_atten(',
            'float display_transition_width_hz(', 'float display_kaiser_taps(', 'float kaiser_sinc_gain(',
        ))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)\b', r'\1f', functions)
        source = self.root / 'response.cpp'
        executable = self.root / 'response'
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::abs; using std::ceil; using std::cos; using std::exp;
using std::max; using std::min; using std::pow; using std::sin; using std::sqrt;
const float PI = 3.14159265358979323846f;
const float EPS = 1.19209289551e-7f;
const float DISPLAY_MIN_TRANSITION_WIDTH_HZ = 0.5e6f;
''' + functions + r'''
int main() {
    float fs = 32.0e6f, cutoff = 6.5e6f, stop = 8.0e6f;
    float beta = kaiser_beta_from_atten(40), norm = cutoff / fs;
    int taps = int(display_kaiser_taps(cutoff, stop, fs, 40, 143));
    int center = (taps - 1) / 2;
    double response = 0;
    for (int n = -center; n <= center; ++n)
        response += sinc(float(n), norm) * kaiser(float(n), float(taps), beta)
                    * std::cos(2 * double(PI) * 8.0e6 / fs * n);
    response /= kaiser_sinc_gain(norm, float(taps), beta);
    if (20 * std::log10(std::abs(response)) > -40)
        throw std::runtime_error("insufficient output-Nyquist attenuation");
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_generated_include_is_written_to_output(self):
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(self.root)
        generated = (self.root / 'out' / 'shaders' / 'filter-taps.inc').read_text(encoding='utf-8')
        for _, symbol, designs in calculate_filter_taps(self.root):
            self.assertIn(f'const int {symbol} = {max(designs.values())};', generated)
        self.assertFalse((self.root / 'shaders' / 'filter-taps.inc').exists())

    def test_iq_round_trip_response_and_quadrature(self):
        h, c = _iq_coefficients(0.01)
        for khz in range(0, 6001, 10):
            omega = math.pi * khz / 16000
            hilbert = sum(v * cmath.exp(-1j * omega * k) for k, v in h.items())
            residual = sum(v * cmath.exp(-1j * omega * k) for k, v in c.items())
            # At odd samples the two polyphase branches reconstruct C - H^2.
            self.assertLess(abs(residual - hilbert * hilbert - 1), 0.01, khz)
        omega = math.pi * 4 / 16
        hilbert = sum(v * cmath.exp(-1j * omega * k) for k, v in h.items())
        self.assertLess(abs(hilbert + 1j), 0.01)
        self.assertAlmostEqual(sum(h.values()), 0.0, places=12)

    def test_iq_generated_coefficients_and_packing(self):
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(self.root)
        include = (self.root / 'out' / 'shaders' / 'filter-taps.inc').read_text(encoding='utf-8')
        h, c = _iq_coefficients(0.01)
        for name, coeffs in (('CV_IQ_H', h), ('IQ_CV_I', c)):
            match = re.search(rf'const float {name}\[(\d+)\] = float\[\]\(([^;]+)\);', include)
            self.assertIsNotNone(match)
            values = [float(value) for value in match.group(2).split(',')]
            self.assertEqual(int(match.group(1)), len(coeffs))
            for value, offset in zip(values, sorted(coeffs)):
                self.assertAlmostEqual(value, coeffs[offset], places=11)
        shader = (ROOT / 'shaders' / 'cv-iq-vertex.inc').read_text(encoding='utf-8')
        self.assertIn('IQLength = ceil(CVLength * (DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS));', shader)
        self.assertIn('IQWidth = contract_pixel_packed_width(IQLength);', shader)

    def test_iq_shader_round_trip_on_packed_stream(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        h, c = _iq_coefficients(0.01)
        arrays = '\n'.join(
            f'const int {count} = {len(coeffs)}; const float {name}[] = {{'
            + ','.join(f'{coeffs[k]:.12e}f' for k in sorted(coeffs)) + '};'
            for count, name, coeffs in (
                ('CV_IQ_MAX_TAPS', 'CV_IQ_H', h), ('IQ_CV_MAX_TAPS', 'IQ_CV_I', c)))
        analysis = shader_function((ROOT / 'shaders' / 'cv-iq.slang').read_text(encoding='utf-8'),
                                   'void main(').replace('void main(', 'void analyse(')
        synthesis = shader_function((ROOT / 'shaders' / 'iq-cv.slang').read_text(encoding='utf-8'),
                                    'void main(').replace('void main(', 'void synthesise(')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
using std::floor;
struct vec2 {
    float x,y;
    vec2(float x, float y): x(x), y(y) {}
};
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 floor(vec2 a) { return {floor(a.x),floor(a.y)}; }
struct vec4 {
    float r,g,b,a;
    vec4(): r(0),g(0),b(0),a(0) {}
    vec4(float v): r(v),g(v),b(v),a(v) {}
    vec4(float r,float g,float b,float a): r(r),g(g),b(b),a(a) {}
};
struct Size { vec2 xy{64,64}; };
struct Config { Size OutputSize,SourceSize; } config;
vec2 vTexCoord(0,0);
float CVLength=2001,IQLength=1001,CVWidth=64,IQWidth=32,TextureFits=1;
vec4 FragColor;
int Source;
std::vector<vec4> input;
int source_width=64;
float mod(float a,float b) { return a-b*floor(a/b); }
vec4 fetch_input_sample(int,vec2,float index,float width,float limit) {
    if (int(width)!=source_width) throw std::runtime_error("incorrect packed stride");
    return input[std::clamp(int(floor(index)),0,int(limit))];
}
'''
        checks = r'''
int main() {
    const double pi=3.14159265358979323846;
    for (double mhz : {0.0,0.1,2.0,4.0,6.0}) {
        std::vector<vec4> original(2001), iq(1001);
        for (int n=0;n<2001;++n)
            original[n]=vec4(float(std::cos(2*pi*mhz*n/32+0.37)),0,0,1);
        input=original;
        source_width=64;
        for (int n=0;n<1001;++n) {
            vTexCoord=vec2((n%32+0.5f)/64,(n/32+0.5f)/64);
            analyse();
            iq[n]=FragColor;
        }
        input=iq;
        source_width=32;
        for (int n=200;n<1800;++n) {
            vTexCoord=vec2((n%64+0.5f)/64,(n/64+0.5f)/64);
            synthesise();
            if (std::abs(FragColor.r-original[n].r)>0.01)
                throw std::runtime_error("IQ round trip exceeds 1% error");
        }
        if (mhz==4.0) {
            int n=501;
            vTexCoord=vec2((n%64+0.5f)/64,(n/64+0.5f)/64);
            synthesise();
            float with_q=FragColor.r;
            for (auto& sample: input) sample.g=0;
            synthesise();
            if (std::abs(with_q-FragColor.r)<0.1)
                throw std::runtime_error("quadrature channel does not contribute");
        }
        if (mhz==0.0) {
            for (int n : {0,1,1999,2000}) {
                vTexCoord=vec2((n%64+0.5f)/64,(n/64+0.5f)/64);
                synthesise();
                if (std::abs(FragColor.r-original[n].r)>0.01)
                    throw std::runtime_error("DC field edge reconstruction failed");
            }
            vTexCoord=vec2((2001%64+0.5f)/64,(2001/64+0.5f)/64);
            synthesise();
            if (FragColor.r!=0) throw std::runtime_error("padding is not cleared");
            TextureFits=0;
            synthesise();
            if (FragColor.r!=1) throw std::runtime_error("undersized texture not flagged");
            TextureFits=1;
        }
    }
}
'''
        source = self.root / 'iq-round-trip.cpp'
        executable = self.root / 'iq-round-trip'
        source.write_text(harness + arrays + analysis + synthesis + checks, encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_rf_filter_sideband_responses(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        window = (ROOT / 'shaders' / 'window.inc').read_text(encoding='utf-8')
        rf = (ROOT / 'shaders' / 'iq-rf-filter-common.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            re.search(r'^const float IQ_RF_CONSUMER_SHELF_OFFSET_MHZ = [^;]+;', rf, re.MULTILINE).group(),
            shader_function(window, 'float hamming('),
            shader_function(rf, 'float iq_rf_taps('),
            shader_function(rf, 'vec2 iq_rf_kernel('),
        ))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)\b', r'\1f', functions)
        source = self.root / 'rf-response.cpp'
        executable = self.root / 'rf-response'
        cap = self.results()['iq-rf-filter-common.inc']['Hamming']
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <complex>
#include <stdexcept>
using std::abs; using std::ceil; using std::cos; using std::max; using std::sin;
const float PI = 3.14159265358979323846f;
const float DSP_SD_IQ_WORKING_FS = 16.0e6f;
const float IQ_RF_HAMMING_TRANSITION = 3.3f;
struct vec2 {
    float x,y;
    vec2(float a,float b): x(a),y(b) {}
};
''' + f'const int IQ_RF_FILTER_MAX_TAPS={cap};\n' + functions + r'''
std::complex<double> response(double mhz, bool vsb, float ur, float vr,
                              float tracking=0.0f, float upper=4.2f, float vestige=0.75f) {
    float ut=iq_rf_taps(ur), vt=iq_rf_taps(vr);
    int radius=int((max(ut,vt)-1)/2);
    std::complex<double> value(0,0);
    double gain=0;
    for (int n=-radius; n<=radius; ++n) {
        vec2 tap=iq_rf_kernel(float(n),upper/16,vestige/16,ut,vt,vsb,tracking);
        gain+=tap.x;
        value+=std::complex<double>(tap.x,tap.y) *
            std::exp(std::complex<double>(0,-2*double(PI)*mhz*n/16));
    }
    return value/gain;
}
double consumer_impulse(int offset) {
    float ut=iq_rf_taps(0.55f), vt=iq_rf_taps(0.5f);
    int radius=int((max(ut,vt)-1)/2);
    std::complex<double> value(0,0);
    double tx_gain=0, rx_gain=0;
    for (int n=-radius; n<=radius; ++n) {
        vec2 tx=iq_rf_kernel(float(n),4.2f/16,0.75f/16,ut,vt,false,1.0f);
        vec2 rx=iq_rf_kernel(float(n),4.2f/16,0.75f/16,ut,vt,false,0.0f);
        tx_gain+=tx.x;
        rx_gain+=rx.x;
        int shifted=offset-n;
        if (std::abs(shifted)<=radius) {
            vec2 shifted_rx=iq_rf_kernel(float(shifted),4.2f/16,0.75f/16,ut,vt,false,0.0f);
            value+=std::complex<double>(tx.x,tx.y)*std::complex<double>(shifted_rx.x,shifted_rx.y);
        }
    }
    return value.real()/(tx_gain*rx_gain);
}
int main() {
    if (iq_rf_taps(0.25f)>IQ_RF_FILTER_MAX_TAPS) throw std::runtime_error("RF tap cap too small");
    for (bool vsb : {false,true}) {
        double upper_edge=std::abs(response(4.2,vsb,0.55f,0.5f));
        double lower_edge=std::abs(response(-0.75,vsb,0.55f,0.5f));
        if (std::abs(upper_edge-(vsb ? 1.0 : 0.5))>0.02 ||
            std::abs(lower_edge-0.5)>0.02)
            throw std::runtime_error("incorrect sideband edge response");
        for (auto rolloff : {0.25f,0.5f,1.0f}) {
            double upper=std::abs(response(2.0,vsb,rolloff,rolloff));
            double lower=std::abs(response(-2.0,vsb,rolloff,rolloff));
            if (std::abs(upper-(vsb ? 2.0 : 1.0))>0.02 || lower>0.01)
                throw std::runtime_error("incorrect asymmetric sideband response");
            if (std::abs(response(0,vsb,rolloff,rolloff)-std::complex<double>(1,0))>1e-5)
                throw std::runtime_error("carrier gain is not unity");
            if (std::abs(response(5.5,vsb,rolloff,rolloff))>0.01)
                throw std::runtime_error("insufficient upper stopband rejection");
        }
    }
    for (double f : {0.1,0.5,0.75,1.0,2.0,3.0,3.8}) {
        auto sum=response(f,true,0.55f,0.5f)+response(-f,true,0.55f,0.5f);
        if (std::abs(sum-std::complex<double>(2,0))>0.02)
            throw std::runtime_error("VSB sidebands are not complementary");
    }
    struct RegionalResponse { double chroma; float upper, rolloff; };
    for (auto region : {RegionalResponse{3.579545,4.2f,0.55f},
                        RegionalResponse{4.433619,5.0f,1.75f},
                        RegionalResponse{4.433619,5.5f,1.25f}}) {
        auto tx = [&](double f, bool vsb) {
            return response(f,vsb,region.rolloff,0.5f,vsb ? 0.0f : 1.0f,region.upper);
        };
        auto rx = [&](double f) {
            return response(f,false,region.rolloff,0.5f,0.0f,region.upper);
        };
        if (std::abs(tx(0,false)-std::complex<double>(1,0))>1e-5)
            throw std::runtime_error("consumer TX carrier gain is not unity");
        if (std::abs(tx(0.1,false)-std::complex<double>(1,0))>0.01)
            throw std::runtime_error("consumer TX response is unstable near DC");
        for (double f : {region.chroma-0.1,region.chroma,region.chroma+0.1}) {
            auto consumer=(tx(f,false)*rx(f)+std::conj(tx(-f,false)*rx(-f)))/2.0;
            auto vsb=(tx(f,true)*rx(f)+std::conj(tx(-f,true)*rx(-f)))/2.0;
            double tolerance=f==region.chroma ? 0.01 : 0.03;
            if (std::abs(consumer/vsb-std::complex<double>(1,0))>tolerance)
                throw std::runtime_error("consumer chroma gain does not match VSB");
        }
        for (double f : {-0.75,-1.0,-2.0}) {
            if (std::abs(tx(f,false)-rx(f))>0.01)
                throw std::runtime_error("consumer TX shelf changes the lower sideband");
        }
        double f=region.chroma;
        auto vsb=(tx(f,true)*rx(f)+std::conj(tx(-f,true)*rx(-f)))/2.0;
        for (float tracking : {0.0f,0.5f,1.0f,2.0f}) {
            auto tracked_tx = [&](double frequency) {
                return response(frequency,false,region.rolloff,0.5f,tracking,region.upper);
            };
            if (std::abs(tracked_tx(0)-std::complex<double>(1,0))>1e-5)
                throw std::runtime_error("tracking changes DC gain");
            auto consumer=(tracked_tx(f)*rx(f)+std::conj(tracked_tx(-f)*rx(-f)))/2.0;
            if (std::abs(consumer/vsb-std::complex<double>(0.5+0.5*tracking,0))>0.01)
                throw std::runtime_error("tracking does not adjust consumer chroma gain");
            if (tracking==0.0f && std::abs(tracked_tx(f)-rx(f))>1e-7)
                throw std::runtime_error("zero tracking is not the pure bandpass");
        }
    }
    if (std::abs(response(0.75,false,0.55f,0.5f,1.0f)-
                 response(0.75,true,0.55f,0.5f))<0.2)
        throw std::runtime_error("consumer TX no longer differs from VSB near the vestige");
    if (std::abs(response(1.65,false,0.55f,0.5f,1.0f,4.2f,1.5f)-
                 response(1.65,true,0.55f,0.5f,0.0f,4.2f,1.5f))<0.2)
        throw std::runtime_error("consumer shelf does not follow the vestigial edge");
    if (std::abs(consumer_impulse(8))>0.027)
        throw std::runtime_error("consumer TX/RX ringing exceeds the 0.5 us target");
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_rf_envelope_conversion_rejects_aliasing_and_reconstructs(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        h, _ = _iq_coefficients(0.01)
        coefficients = ','.join(f'{h[k]:.12e}f' for k in sorted(h))
        common = (ROOT / 'shaders' / 'cv-iq-common.inc').read_text(encoding='utf-8')
        analyse = shader_function((ROOT / 'shaders' / 'cv-rf-iq.slang').read_text(encoding='utf-8'),
                                  'void main(').replace('void main(', 'void analyse(')
        synthesise = shader_function((ROOT / 'shaders' / 'iq-rf-cv.slang').read_text(encoding='utf-8'),
                                     'void main(').replace('void main(', 'void synthesise(')
        interpolation = shader_function(common, 'float rf_iq_interpolation_tap(')
        source = self.root / 'rf-conversion.cpp'
        executable = self.root / 'rf-conversion'
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
using std::floor; using std::sin;
const float PI=3.14159265358979323846f;
''' + f'const int CV_IQ_MAX_TAPS={len(h)}; const float CV_IQ_H[] = {{{coefficients}}};\n' + r'''
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 floor(vec2 a) { return {floor(a.x),floor(a.y)}; }
struct vec4 {
    float r,g,b,a;
    vec4(float v=0): r(v),g(v),b(v),a(v) {}
    vec4(float a,float b,float c,float d): r(a),g(b),b(c),a(d) {}
};
struct Size { vec2 xy{64,64}; };
struct { Size OutputSize,SourceSize; } config;
vec2 vTexCoord; vec4 FragColor; int Source;
float CVLength=2001,IQLength=1001,CVWidth=64,IQWidth=32,TextureFits=1,InterpGain=0;
std::vector<vec4> input;
int source_width=64;
float mod(float a,float b) { return a-b*floor(a/b); }
vec4 fetch_input_sample(int,vec2,float index,float width,float limit) {
    if (int(width)!=source_width) throw std::runtime_error("incorrect packed stride");
    return input[std::clamp(int(floor(index)),0,int(limit))];
}
''' + interpolation + '\n' + analyse + '\n' + synthesise + r'''
int main() {
    for (int k=0;k<CV_IQ_MAX_TAPS;++k) InterpGain+=rf_iq_interpolation_tap(k);
    for (double frequency : {0.0,4.2,6.0,10.0,12.0}) {
        std::vector<vec4> original(2001), envelope(1001);
        for (int n=0;n<2001;++n)
            original[n]=vec4(float(std::cos(2*double(PI)*frequency*n/32+0.37)),0,0,1);
        input=original; source_width=64;
        for (int n=0;n<1001;++n) {
            vTexCoord=vec2((n%32+0.5f)/64,(n/32+0.5f)/64);
            analyse();
            envelope[n]=FragColor;
            if (FragColor.g!=0) throw std::runtime_error("RF envelope is not real");
        }
        input=envelope; source_width=32;
        for (int n=200;n<1800;++n) {
            vTexCoord=vec2((n%64+0.5f)/64,(n/64+0.5f)/64);
            synthesise();
            float expected=frequency<=6.0 ? original[n].r : 0.0f;
            if (std::abs(FragColor.r-expected)>0.01)
                throw std::runtime_error("RF conversion response differs");
        }
        vTexCoord=vec2((2001%64+0.5f)/64,(2001/64+0.5f)/64);
        synthesise();
        if (FragColor.r!=0) throw std::runtime_error("padding not cleared");
        TextureFits=0; synthesise();
        if (FragColor.r!=1 || FragColor.b!=1) throw std::runtime_error("undersized output not flagged");
        TextureFits=1;
    }
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_rf_filter_processes_complex_packed_samples(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        menu = (ROOT / 'shaders' / 'menus' / 'parameters' / 'iq-rf-filter.inc').read_text(encoding='utf-8')
        self.assertRegex(menu, r'(?m)^#pragma parameter IQ_RF_TRACKING "Tracking \(%\)" 50\.0 0\.0 100\.0 1\.0$')
        rf = (ROOT / 'shaders' / 'iq-rf-filter-common.inc').read_text(encoding='utf-8')
        region = (ROOT / 'shaders' / 'region-select.inc').read_text(encoding='utf-8')
        rf_region = (ROOT / 'shaders' / 'rf-region.inc').read_text(encoding='utf-8')
        window = (ROOT / 'shaders' / 'window.inc').read_text(encoding='utf-8')
        fragment = (ROOT / 'shaders' / 'iq-rf-filter-fragment.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            re.search(r'^const float IQ_RF_CONSUMER_SHELF_OFFSET_MHZ = [^;]+;', rf, re.MULTILINE).group(),
            shader_function(window, 'float hamming('),
            shader_function(rf, 'float iq_rf_taps('),
            shader_function(rf, 'float iq_rf_tracking('),
            shader_function(rf, 'vec2 iq_rf_kernel('),
            shader_function(region, 'float region_resolve_625('),
            shader_function(rf_region, 'vec2 rf_region_upper_parameters('),
            shader_function(rf_region, 'vec2 iq_rf_upper_parameters('),
            shader_function(fragment, 'void main()').replace('void main()', 'void filter_sample()', 1),
        ))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)\b', r'\1f', functions)
        source = self.root / 'rf-filter.cpp'
        executable = self.root / 'rf-filter'
        cap = self.results()['iq-rf-filter-common.inc']['Hamming']
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>
using std::abs; using std::ceil; using std::cos; using std::floor; using std::max; using std::sin;
bool isinf(float value) { return std::isinf(value); }
float uintBitsToFloat(unsigned int bits) {
    union { unsigned int integer; float floating; } value;
    value.integer = bits;
    return value.floating;
}
const float PI=3.14159265358979323846f;
const float IQ_RF_HAMMING_TRANSITION=3.3f;
const float DSP_SD_IQ_WORKING_FS=16.0e6f;
bool IQ_RF_TRANSMITTER=false;
''' + f'const int IQ_RF_FILTER_MAX_TAPS={cap};\n' + r'''
struct vec2 {
    float x,y;
    vec2(float a=0): x(a),y(a) {}
    vec2(float a,float b): x(a),y(b) {}
    vec2& operator+=(vec2 v) { x+=v.x; y+=v.y; return *this; }
};
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
vec2 operator/(vec2 a,float b) { return {a.x/b,a.y/b}; }
vec2 floor(vec2 a) { return {floor(a.x),floor(a.y)}; }
struct vec4 {
    float x,y,z,w; vec2 rg;
    vec4(float a=0): x(a),y(a),z(a),w(a),rg(a) {}
    vec4(float a,float b,float c,float d): x(a),y(b),z(c),w(d),rg(a,b) {}
    vec4(vec2 a,float b,float c): x(a.x),y(a.y),z(b),w(c),rg(a) {}
};
struct Size { vec2 xy{64,64}; };
struct { Size OutputSize,SourceSize; float OriginalFPS=60.0f; } config;
struct { float IQ_RF_REGION_MODE=0.0f, REGION_SELECT_625=0.0f, IQ_RF_UPPER_BANDWIDTH=4.2f,
         IQ_RF_UPPER_ROLLOFF=0.55f, IQ_RF_VESTIGE_BANDWIDTH=0.75f, IQ_RF_TRACKING=50.0f; } global;
vec2 vTexCoord; vec4 FragColor,RFDesign;
float IQWidth=32,IQLength=1001,TextureFits=1; int Source;
std::vector<vec4> input;
vec4 fetch_input_sample(int,vec2,float index,float width,float limit) {
    if (width!=32) throw std::runtime_error("incorrect IQ stride");
    return input[std::clamp(int(floor(index)),0,int(limit))];
}
''' + functions + r'''
int main() {
    for (bool transmitter : {false,true}) {
    IQ_RF_TRANSMITTER=transmitter;
    for (bool vsb : {false,true}) {
    for (float percent : {0.0f,25.0f,50.0f,100.0f}) {
        global.IQ_RF_TRACKING=percent;
        float tracking=iq_rf_tracking(vsb,percent);
        float ut=iq_rf_taps(0.55f), vt=iq_rf_taps(0.5f), gain=0;
        int radius=int((max(ut,vt)-1)/2);
        for (int n=-radius;n<=radius;++n)
            gain+=iq_rf_kernel(float(n),4.2f/16,0.75f/16,ut,vt,vsb,tracking).x;
        RFDesign=vec4(ut,vt,gain,vsb ? 1 : 0);
        for (float frequency : {-2.0f,0.0f,2.0f}) {
            input.clear();
            for (int n=0;n<1001;++n) {
                float phase=2*PI*frequency*n/16;
                input.emplace_back(cos(phase),sin(phase),0,1);
            }
            for (int n : {0,250,255,256,257,400,700,1000}) {
                if (frequency!=0 && (n==0 || n==1000)) continue;
                vTexCoord=vec2((n%32+0.5f)/64,(n/32+0.5f)/64);
                filter_sample();
                float expected_tracking=transmitter && !vsb ? percent/50.0f : 0.0f;
                float amplitude=frequency<0 ? 0 : frequency==0 ? 1 : vsb ? 2 : 1+expected_tracking;
                float phase=2*PI*frequency*n/16;
                if (std::abs(FragColor.x-amplitude*cos(phase))>0.02 ||
                    std::abs(FragColor.y-amplitude*sin(phase))>0.02)
                    throw std::runtime_error("complex filter output differs");
            }
            }
        }
        }
    }
    vTexCoord=vec2((1001%32+0.5f)/64,(1001/32+0.5f)/64);
    filter_sample();
    if (FragColor.x!=0 || FragColor.y!=0) throw std::runtime_error("padding not cleared");
    TextureFits=0; filter_sample();
    if (FragColor.x!=1 || FragColor.z!=1) throw std::runtime_error("invalid texture not flagged");
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_sys_yc_filter_supports_svideo_output_mode(self):
        shader = (ROOT / 'shaders' / 'sys-yc-luma-filter.slang').read_text(encoding='utf-8')
        self.assertIn('#include "menus/parameters/sys-encode.inc"', shader)
        self.assertRegex(shader, r'float\s+SVIDEO\s*;')
        self.assertIn('vec2 cv = vec2(yc.r + yc.g, 0.0);', shader)
        self.assertIn('yc = mix(cv, yc, SVIDEO);', shader)

    def test_sys_yc_luma_filter_uses_fixed_3_db_shared_component_design(self):
        shader = (ROOT / 'shaders' / 'sys-yc-luma-filter.slang').read_text(encoding='utf-8')
        menu = (ROOT / 'shaders' / 'menus' / 'parameters' / 'sys-component.inc').read_text(encoding='utf-8')
        self.assertIn('#include "menus/parameters/sys-component.inc"', shader)
        self.assertNotIn('menus/parameters/sys-yc-luma-filter.inc', shader)
        self.assertIn('config.SYS_BANDWIDTH_Y', shader)
        self.assertIn('const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;', shader)
        self.assertNotIn('CUTOFF_ATTEN', shader)
        self.assertNotIn('CUTOFF_ATTEN', menu)
        self.assertIn('gaussian_sigma(bandwidth, attenuation)', shader)
        self.assertIn('butterworth_matched_cutoff(bandwidth, attenuation, sigma_seconds, EPS)', shader)
        self.assertIn('vec2 yc = vec2(accum / FilterGain, original.y);', shader)
        self.assertIn('yc = mix(cv, yc, SVIDEO);', shader)

    def test_sys_yc_pipelines_use_split_filters(self):
        for filename in ('rgb-yc.json', 'rgb-yc-composite.json', 'rgb-yc-composite-iq.json'):
            pipeline = json.loads(
                (ROOT / 'presetdata' / 'pipelines' / 'sys' / filename).read_text(encoding='utf-8'))
            shaders = pipeline['shaders']
            self.assertEqual(shaders['filter-c'], 'sys-yc-chroma-filter')
            self.assertEqual(shaders['filter-y'], 'sys-yc-luma-filter')
            self.assertLess(list(shaders).index('filter-c'), list(shaders).index('filter-y'))

    def test_display_composite_uses_carrier_amplitude_scale(self):
        shader = (ROOT / 'shaders' / 'display-composite.slang').read_text(encoding='utf-8')
        self.assertIn('composite - notch_component', shader)
        self.assertIn('gaussian_dc_orthogonal_notch(', shader)
        self.assertIn('#include "bandpass.inc"', shader)

    def test_sys_yc_filter_supports_notch_trap(self):
        shader = (ROOT / 'shaders' / 'sys-yc-chroma-filter.slang').read_text(encoding='utf-8')
        menu = (ROOT / 'shaders' / 'menus' / 'parameters' / 'sys-yc-chroma-filter.inc').read_text(encoding='utf-8')
        self.assertIn('#pragma parameter SYS_YC_TRAP', menu)
        self.assertRegex(shader, r'float\s+SYS_YC_TRAP\s*;')
        self.assertIn('config.SYS_YC_TRAP > 0.5', shader)
        self.assertIn('yc.x -= luma_band;', shader)
        self.assertIn('luma_band_accum += h * carrier * y;', shader)
        self.assertIn('luma_band_gain += h * carrier * carrier;', shader)
        self.assertIn('gaussian_dc_orthogonal_notch(', shader)
        self.assertIn('#include "bandpass.inc"', shader)
        self.assertIn('const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;', shader)
        self.assertNotIn('CUTOFF_ATTEN', shader)
        self.assertIn('gaussian_carrier_kernel(t, FilterParam, ChromaFrequency)', shader)
        self.assertIn('FilterGain = max(length(carrier_response) * 0.5, EPS);', shader)
        self.assertIn('flat out float ChromaDelay;', shader)
        self.assertIn('chroma = mix(c0, c1, fract(chroma_index));', shader)

    def test_sys_yc_trap_width_matches_bandpass_and_enforces_minimum(self):
        shader = (ROOT / 'shaders' / 'sys-yc-chroma-filter.slang').read_text(encoding='utf-8')
        menu = (ROOT / 'shaders' / 'menus' / 'parameters' / 'sys-yc-chroma-filter.inc').read_text(encoding='utf-8')
        self.assertIn(
            '#pragma parameter SYS_YC_TRAP_WIDTH "Y/C trap prototype width (MHz)" 0.0 0.0 3.4 0.1',
            menu)
        self.assertRegex(shader, r'float\s+SYS_YC_TRAP_WIDTH\s*;')
        self.assertRegex(
            shader,
            r'sys_yc_trap_prototype_bandwidth\(\s*config\.SYS_YC_TRAP_WIDTH,\s*config\.SYS_BANDWIDTH_C\)')
        self.assertIn('TrapFilterParam = trap_sigma_seconds * fs;', shader)
        self.assertIn('TrapTaps = sys_yc_filter_gaussian_taps(trap_sigma_seconds, fs);', shader)

        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        helper = shader_function(shader, 'float sys_yc_trap_prototype_bandwidth(')
        source = self.root / 'yc_trap_width.cpp'
        executable = self.root / 'yc_trap_width'
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::abs;
using std::max;
const float SYS_YC_TRAP_MIN_WIDTH_MHZ = 0.3f;
''' + helper + r'''
int main() {
    if (abs(sys_yc_trap_prototype_bandwidth(0.0f, 1.3f) - 1.3f) > 1e-6f)
        throw std::runtime_error("zero trap width must use the bandpass prototype width");
    if (abs(sys_yc_trap_prototype_bandwidth(0.1f, 1.3f) - 0.3f) > 1e-6f ||
        abs(sys_yc_trap_prototype_bandwidth(0.2f, 1.3f) - 0.3f) > 1e-6f)
        throw std::runtime_error("positive trap widths below 0.3 MHz must clamp to 0.3 MHz");
    if (abs(sys_yc_trap_prototype_bandwidth(1.3f, 1.3f) - 1.3f) > 1e-6f)
        throw std::runtime_error("matching prototype widths must remain equal");
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

        designs = self.results()['sys-yc-chroma-filter.slang']
        expected_gaussian = _gaussian_taps(_sigma(0.3e6, 3.0), 32.0e6, 0.01)
        expected_butterworth = _butterworth_taps(
            0.3e6, 3.0, 32.0e6, 0.01, 1.19209289551e-7,
            guarded_sigma=True, clamp_cutoff=True)
        self.assertGreaterEqual(designs['Gaussian'], expected_gaussian)
        self.assertGreaterEqual(designs['Butterworth'], expected_butterworth)

    def test_sys_yc_filter_uses_independent_signed_filter_errors(self):
        shader = (ROOT / 'shaders' / 'sys-yc-chroma-filter.slang').read_text(encoding='utf-8')
        menu = (ROOT / 'shaders' / 'menus' / 'parameters' / 'sys-yc-chroma-filter.inc').read_text(encoding='utf-8')
        self.assertIn('#pragma parameter SYS_YC_FILTER_TRACKING_E', menu)
        self.assertIn('#pragma parameter SYS_YC_TRAP_E', menu)
        self.assertIn('0.0 -100.0 100.0 1.0', menu)
        self.assertRegex(shader, r'float\s+SYS_YC_FILTER_TRACKING_E\s*;')
        self.assertRegex(shader, r'float\s+SYS_YC_TRAP_E\s*;')
        self.assertIn('carrier_hz, config.SYS_YC_FILTER_TRACKING_E, config.SYS_YC_TRAP_E)', shader)
        self.assertIn('ChromaFrequency = 2.0 * PI * carrier_frequencies.x', shader)
        self.assertIn('TrapFrequency = 2.0 * PI * carrier_frequencies.y', shader)
        self.assertIn('float carrier = cos(TrapFrequency * t);', shader)
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        helper = shader_function(shader, 'vec2 sys_yc_filter_carrier_frequencies(')
        source = self.root / 'yc_tracking.cpp'
        executable = self.root / 'yc_tracking'
        source.write_text(r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::abs;
using std::ceil;
struct vec2 {
    float x, y;
    vec2(float x_value, float y_value) : x(x_value), y(y_value) {}
};
float clamp(float value, float low, float high) {
    return std::max(low, std::min(value, high));
}
''' + helper + r'''
int main() {
    float carrier = 4.4e6f;
    vec2 zero = sys_yc_filter_carrier_frequencies(carrier, 0.0f, 0.0f);
    if (abs(zero.x - carrier) > 1.0f || abs(zero.y - carrier) > 1.0f)
        throw std::runtime_error("zero error must use the exact carrier for both filters");
    vec2 bandpass_only = sys_yc_filter_carrier_frequencies(carrier, 100.0f, 0.0f);
    if (abs(bandpass_only.x - 5.0e6f) > 1.0f || abs(bandpass_only.y - carrier) > 1.0f)
        throw std::runtime_error("bandpass error must not affect the trap");
    vec2 trap_only = sys_yc_filter_carrier_frequencies(carrier, 0.0f, 100.0f);
    if (abs(trap_only.x - carrier) > 1.0f || abs(trap_only.y - 5.0e6f) > 1.0f)
        throw std::runtime_error("trap error must not affect the bandpass");
    vec2 positive = sys_yc_filter_carrier_frequencies(carrier, 50.0f, 50.0f);
    if (abs(positive.x - 4.7e6f) > 1.0f || abs(positive.y - 4.7e6f) > 1.0f)
        throw std::runtime_error("positive errors must shift both centers positively");
    vec2 negative = sys_yc_filter_carrier_frequencies(carrier, -100.0f, 100.0f);
    if (abs(negative.x - 3.8e6f) > 1.0f || abs(negative.y - 5.0e6f) > 1.0f)
        throw std::runtime_error("each error sign must independently control its center");
    vec2 clamped = sys_yc_filter_carrier_frequencies(carrier, 150.0f, -150.0f);
    vec2 endpoints = sys_yc_filter_carrier_frequencies(carrier, 100.0f, -100.0f);
    if (abs(clamped.x - endpoints.x) > 1.0f || abs(clamped.y - endpoints.y) > 1.0f)
        throw std::runtime_error("filter errors must be clamped to their parameter ranges");
}
''', encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_individual_debug_bypass_controls_exist(self):
        sys_shader = (ROOT / 'shaders' / 'sys-yc-chroma-filter.slang').read_text(encoding='utf-8')
        display_shader = (ROOT / 'shaders' / 'display-composite.slang').read_text(encoding='utf-8')
        self.assertIn('SYS_YC_NOTCH_BYPASS "Bypass Y notch filter"', sys_shader)
        self.assertIn('SYS_YC_BANDPASS_BYPASS "Bypass Y/C bandpass filtering"', sys_shader)
        self.assertIn('config.SYS_YC_NOTCH_BYPASS < 0.5', sys_shader)
        self.assertIn('config.SYS_YC_BANDPASS_BYPASS > 0.5', sys_shader)
        self.assertIn('DISPLAY_NOTCH_BYPASS "Bypass display luma notch"', display_shader)
        self.assertIn('DISPLAY_BANDPASS_BYPASS "Bypass display chroma bandpass"', display_shader)
        self.assertIn('config.DISPLAY_NOTCH_BYPASS < 0.5', display_shader)
        self.assertIn('config.DISPLAY_BANDPASS_BYPASS > 0.5', display_shader)

    def test_threshold_and_transition_width_change_caps(self):
        original = self.results()
        common = self.root / 'shaders' / 'common.inc'
        text = common.read_text(encoding='utf-8')
        text, count = re.subn(r'(FILTER_THRESHOLD_ANALOG\s*=\s*)[^;]+;',
                              r'\g<1>0.000001;', text)
        self.assertEqual(count, 1)
        common.write_text(text, encoding='utf-8')
        changed = self.results()
        self.assertGreater(changed['sys-component.slang']['Gaussian'],
                           original['sys-component.slang']['Gaussian'])
        self.assertGreater(changed['sys-bandlimit.slang']['Butterworth'],
                           original['sys-bandlimit.slang']['Butterworth'])
        window = self.root / 'shaders' / 'window.inc'
        text = window.read_text(encoding='utf-8')
        text, count = re.subn(r'(DISPLAY_MIN_TRANSITION_WIDTH_HZ\s*=\s*)[^;]+;',
                              r'\g<1>10.0e6;', text)
        self.assertEqual(count, 1)
        window.write_text(text, encoding='utf-8')
        self.assertLess(self.results()['display-rgb-filter.slang']['Kaiser'],
                        original['display-rgb-filter.slang']['Kaiser'])

    def test_system_filter_uses_lower_input_or_output_nyquist(self):
        menu = self.root / 'shaders' / 'menus' / 'parameters' / 'sys-rgb.inc'
        shader = self.root / 'shaders' / 'sys-bandlimit.inc'
        self.assertNotIn('SYS_FILTER_DECIMATION', menu.read_text(encoding='utf-8'))
        shader_text = shader.read_text(encoding='utf-8')
        self.assertNotIn('SYS_FILTER_DECIMATION', shader_text)
        self.assertIn('float cutoff_freq = 0.5 * min(PixelClock, fs_out);', shader_text)
        self.assertEqual(_butterworth_taps(
            0.5 * 64.0e6, 3.0, 64.0e6, 0.01, 1.19209289551e-7,
            guarded_sigma=False, clamp_cutoff=False, bypass_zero=False), 1)
        self.assertIn('sys-bandlimit.slang', self.results())

    def test_shader_threshold_selection_and_invalid_threshold(self):
        common = self.root / 'shaders' / 'common.inc'
        common_text = common.read_text(encoding='utf-8')
        changed_common = common_text.replace(
            'FILTER_THRESHOLD_DIGITAL = 1.0 / 256.0',
            'FILTER_THRESHOLD_DIGITAL = 0.000001')
        self.assertNotEqual(changed_common, common_text)
        common.write_text(changed_common, encoding='utf-8')
        for filename in ('sys-yc-chroma-filter.slang', 'sys-yc-luma-filter.slang'):
            shader = self.root / 'shaders' / filename
            original = self.results()[filename]
            text = shader.read_text(encoding='utf-8')
            shader.write_text(text.replace('FILTER_THRESHOLD_ANALOG', 'FILTER_THRESHOLD_DIGITAL'),
                              encoding='utf-8')
            changed = self.results()[filename]
            self.assertGreater(changed['Gaussian'], original['Gaussian'])
            self.assertGreater(changed['Butterworth'], original['Butterworth'])
            shader.write_text(text, encoding='utf-8')
        common.write_text(common_text, encoding='utf-8')
        shader.write_text(text.replace('FILTER_THRESHOLD_ANALOG', '0.001'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Invalid truncation threshold'):
            self.results()

    def test_sharpener_caps_follow_each_design_and_threshold(self):
        shader = self.root / 'shaders' / 'sharpen.slang'
        original = self.results()['sharpen.slang']
        self.assertEqual(original, {'primary Gaussian': 33, 'secondary Gaussian': 49})
        text = shader.read_text(encoding='utf-8')
        shader.write_text(text.replace(
            'SHARPNESS_PRIMARY_BANDWIDTH_HZ = 3.0e6',
            'SHARPNESS_PRIMARY_BANDWIDTH_HZ = 1.5e6'), encoding='utf-8')
        changed = self.results()['sharpen.slang']
        self.assertGreater(changed['primary Gaussian'], original['primary Gaussian'])
        self.assertEqual(changed['secondary Gaussian'], original['secondary Gaussian'])
        switched = text.replace(
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_ANALOG)',
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_DIGITAL)')
        shader.write_text(switched, encoding='utf-8')
        changed = self.results()['sharpen.slang']
        self.assertEqual(changed['primary Gaussian'], original['primary Gaussian'])
        self.assertGreater(changed['secondary Gaussian'], original['secondary Gaussian'])
        first = 'gaussian_decay_time(emphasis_sigma, FILTER_THRESHOLD_ANALOG)'
        second = 'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_DIGITAL)'
        swapped = switched.replace(first, 'TEMPORARY_CALL').replace(second, first)
        shader.write_text(swapped.replace('TEMPORARY_CALL', second), encoding='utf-8')
        self.assertEqual(self.results()['sharpen.slang'], changed)
        shader.write_text(text.replace(
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_ANALOG)',
            'gaussian_decay_time(emphasis2_sigma, 0.001)'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Invalid truncation threshold'):
            self.results()

    def test_sharpener_cap_uses_working_not_display_reference(self):
        baseline = self.results()['sharpen.slang']
        with patch('scripts.generate_filter_taps.DISPLAY_DSP_HZ', 16.0e6):
            self.assertEqual(self.results()['sharpen.slang'], baseline)
        with patch('scripts.generate_filter_taps.SYSTEM_DSP_HZ', 16.0e6):
            changed = self.results()['sharpen.slang']
        self.assertLess(changed['primary Gaussian'], baseline['primary Gaussian'])
        self.assertLess(changed['secondary Gaussian'], baseline['secondary Gaussian'])

    def test_composite_cap_tracks_width_and_working_rate(self):
        baseline = self.results()['display-composite.slang']['Gaussian']
        menu = self.root / 'shaders' / 'menus' / 'parameters' / 'display-composite.inc'
        text = menu.read_text(encoding='utf-8')
        shader = (self.root / 'shaders' / 'display-composite.slang').read_text(encoding='utf-8')
        self.assertNotIn('DISPLAY_BANDPASS_ATTEN_DB', text)
        self.assertNotIn('DISPLAY_BANDPASS_ATTEN_DB', shader)
        self.assertIn('const float DISPLAY_COMPOSITE_FILTER_ATTENUATION_DB = 3.0;', shader)
        self.assertEqual(baseline, _gaussian_taps(_sigma(0.15e6, 3.0), 32.0e6, 0.01))
        menu.write_text(text.replace('1.3 0.3 3.0 0.01', '1.3 0.2 3.0 0.01'),
                        encoding='utf-8')
        self.assertGreater(self.results()['display-composite.slang']['Gaussian'], baseline)
        menu.write_text(text, encoding='utf-8')
        with patch('scripts.generate_filter_taps.SYSTEM_DSP_HZ', 16.0e6):
            self.assertLess(self.results()['display-composite.slang']['Gaussian'], baseline)

    def test_rejects_unstable_system_bandwidth_range(self):
        menu = self.root / 'shaders' / 'menus' / 'parameters' / 'sys-component.inc'
        text = menu.read_text(encoding='utf-8')
        text, count = re.subn(
            r'(#pragma parameter SYS_BANDWIDTH_Y\s+"[^"]+"\s+)[^\n]+',
            r'\g<1>5.4 3.0 32.0 0.1', text)
        self.assertEqual(count, 1)
        menu.write_text(text, encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'below Nyquist'):
            self.results()

    def test_build_generates_in_output_and_reports_caps(self):
        output = self.root / 'out'
        catalog = self.root / 'presetdata' / 'timing-profiles.json'
        catalog.parent.mkdir()
        shutil.copy2(ROOT / 'presetdata' / 'timing-profiles.json', catalog)
        (self.root / 'config').mkdir()
        shutil.copy2(ROOT / 'config' / 'options.skel.cfg', self.root / 'config')
        log = io.StringIO()
        with patch.object(build, 'ROOT', str(self.root)), \
                patch.object(build, 'OUT', str(output)), \
                patch.object(build, 'PRESETS_OUT', str(output / 'presets')), \
                patch.object(build, 'top_dirs', ['shaders']), \
                patch.object(build, 'top_files', []), \
                patch.object(build, 'run_presetgen'), \
                patch.object(build, 'normalize_flat_preset_paths'), \
                patch.object(sys, 'argv', ['build.py']), \
                contextlib.redirect_stdout(log):
            build.main()
        self.assertTrue((output / 'shaders' / 'filter-taps.inc').is_file())
        self.assertTrue((output / 'shaders' / 'timing-profiles.inc').is_file())
        self.assertFalse((self.root / 'shaders' / 'filter-taps.inc').exists())
        self.assertFalse((self.root / 'shaders' / 'timing-profiles.inc').exists())
        for shader, designs in self.results().items():
            self.assertIn(f'{shader}: {max(designs.values())}', log.getvalue())
        self.assertIn('display-component.slang and display-svideo-filter.slang', log.getvalue())
        self.assertIn('sharpen.slang: 49 (primary Gaussian 33, secondary Gaussian 49)',
                      log.getvalue())


if __name__ == '__main__':
    unittest.main()
