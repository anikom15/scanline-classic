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

import cmath
import contextlib
import io
import math
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.generate_filter_taps import SYSTEM_DSP_HZ, _constant, generate_filter_taps
from scripts.rf_taps import (
    MAX_TRACKING,
    RF_REGION_SETS,
    chebyshev_tables,
    hamming_kernel,
    hamming_radius,
    response,
    stopband_peak,
)
from shader_test_support import ROOT, shader_function

FS_MHZ = SYSTEM_DSP_HZ / 2.0e6
SAMPLE_RATE = SYSTEM_DSP_HZ / 2.0
WIDTH = 16
DELTA = (0, 0, 0, 1, 0, 0, 0, 0)

HARNESS = r'''
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>
using std::cos; using std::sin; using std::floor;
float atan(float y, float x) { return std::atan2(y, x); }
const float PI = 3.14159265359f;
const float EPS = 1.19209289551e-7f;
struct vec2 {
    float x, y;
    vec2(float a = 0) : x(a), y(a) {}
    vec2(float a, float b) : x(a), y(b) {}
    vec2& operator+=(vec2 o) { x += o.x; y += o.y; return *this; }
};
vec2 operator+(vec2 a, vec2 b) { return vec2(a.x + b.x, a.y + b.y); }
vec2 operator*(vec2 a, float s) { return vec2(a.x * s, a.y * s); }
vec2 operator*(float s, vec2 a) { return vec2(a.x * s, a.y * s); }
float dot(vec2 a, vec2 b) { return a.x * b.x + a.y * b.y; }
struct vec4 {
    float x, y, z, w;
    vec4(float a = 0) : x(a), y(a), z(a), w(a) {}
    vec4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
    vec4(vec2 a, float c, float d) : x(a.x), y(a.y), z(c), w(d) {}
    vec2 xy() const { return vec2(x, y); }
    vec2 zw() const { return vec2(z, w); }
};
using sampler2D = int;
std::vector<vec4> data(1, vec4(0, 0, 0, 1));
int fetches = 0;
float last_fetch = -1;
vec4 fetch_input_sample(sampler2D, vec2, float index, float, float limit) {
    ++fetches;
    last_fetch = std::max(last_fetch, index);
    int i = int(floor(std::min(std::max(index, 0.0f), limit)));
    return data[std::min(std::max(i, 0), int(data.size()) - 1)];
}
'''

MAIN = r'''
float F() { std::string s; std::cin >> s; return std::strtof(s.c_str(), nullptr); }
int I() { int v; std::cin >> v; return v; }
void emit(vec4 v) { std::printf("%.9g %.9g %.9g %.9g\n", v.x, v.y, v.z, v.w); }
struct Cheb { int set; float tracking, whole; vec4 low, high; };
Cheb read_cheb() {
    Cheb c;
    c.set = I(); c.tracking = F(); c.whole = F();
    float w[8];
    for (float& value : w) value = F();
    c.low = vec4(w[0], w[1], w[2], w[3]); c.high = vec4(w[4], w[5], w[6], w[7]);
    return c;
}
vec4 sample(const std::string& kind, vec4 design, const Cheb& c, vec2 pixel,
            float width, float length, float fits) {
    vec2 size(width, std::ceil(length / width) + 1);
    if (kind == "tx")
        return rf_filter_transmit_sample(0, size, pixel, width, length, fits, design);
    if (kind == "rx")
        return rf_filter_receive_sample(0, size, pixel, width, length, fits, design);
    return rf_cheb_consumer_sample(0, size, pixel, width, length, fits,
                                   c.set, c.tracking, c.whole, c.low, c.high);
}
int main() {
    std::string cmd;
    while (std::cin >> cmd) {
        if (cmd == "data") {
            data.assign(I(), vec4(0, 0, 0, 1));
            for (vec4& v : data) { v.x = F(); v.y = F(); }
        } else if (cmd == "design") {
            int set = I(); float pct = F(); int tx = I(); float filter = F();
            vec4 d;
            std::printf("%d ", int(rf_filter_design(set, pct, tx, filter, d)));
            emit(d);
        } else if (cmd == "align") {
            int set = I(); float tracking = F(), color = F(), rate = F();
            float whole; vec4 low, high;
            bool ok = rf_cheb_alignment(set, tracking, color, rate, whole, low, high);
            std::printf("%d %.9g ", int(ok), whole);
            emit(low); emit(high);
        } else {
            // kind mode args, then either "run width" or "at width length fits x y".
            std::string kind = cmd;
            vec4 design;
            Cheb c{};
            if (kind == "cheb") {
                c = read_cheb();
            } else {
                int set = I(); float pct = F(); float filter = F();
                rf_filter_design(set, pct, kind == "tx", filter, design);
            }
            std::string mode; std::cin >> mode;
            if (mode == "run") {
                float width = F();
                for (size_t n = 0; n < data.size(); ++n)
                    emit(sample(kind, design, c, vec2(float(n % int(width)), float(n / int(width))),
                                width, float(data.size()), 1));
            } else {
                float width = F(), length = F(), fits = F(), x = F(), y = F();
                fetches = 0; last_fetch = -1;
                vec4 v = sample(kind, design, c, vec2(x, y), width, length, fits);
                std::printf("%d %.9g ", fetches, last_fetch);
                emit(v);
            }
        }
    }
}
'''


def glsl_to_cpp(text):
    """Translate the GLSL subset used by the RF includes into C++."""
    while (match := re.search(r'= (\w+)\[\]\(', text)):
        depth, end = 1, match.end()
        while depth:
            depth += (text[end] == '(') - (text[end] == ')')
            end += 1
        text = text[:match.start()] + '= {' + text[match.end():end - 1] + '}' + text[end:]
    text = re.sub(r'\bout (\w+) ', r'\1& ', text)
    text = re.sub(r'\bis(nan|inf)\(', r'std::is\1(', text)
    text = re.sub(r'\.(xy|zw)\b', r'.\1()', text)
    text = re.sub(r'\.rg\b', '.xy()', text)
    return re.sub(r'\.r\b', '.x', text)


def full_hamming(region, vsb, tracking):
    """Centered complex taps ``{offset: tap}`` normalized to unit carrier gain."""
    radius = hamming_radius(FS_MHZ)
    taps = {k: hamming_kernel(k, region, FS_MHZ, vsb) for k in range(-radius, radius + 1)}
    gain = sum(b.real + tracking * s.real for b, s in taps.values())
    return {k: (b + tracking * s) / gain for k, (b, s) in taps.items()}


def convolve(taps, signal):
    """Shader edge convention: the input is clamped to the frame."""
    last = len(signal) - 1
    return [sum(h * signal[min(max(n - k, 0), last)] for k, h in taps.items())
            for n in range(len(signal))]


def step_midpoint(real_response, origin):
    total = sum(real_response)
    step = 0.0
    for n, value in enumerate(real_response):
        before, step = step, step + value
        if before < 0.5 * total <= step:
            return n - origin - 1.0 + (0.5 * total - before) / (step - before)
    raise AssertionError('step midpoint not found')


class RfFilterIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('g++')
        if compiler is None:
            raise unittest.SkipTest('g++ is required to exercise shader functions')
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        temp = Path(temporary.name)
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(ROOT, temp)
        include = ROOT / 'shaders' / 'include'
        rf_filter = (include / 'rf-filter.inc').read_text(encoding='utf-8')
        transmit = (include / 'rf-filter-transmit.inc').read_text(encoding='utf-8')
        receive = (include / 'rf-filter-receive.inc').read_text(encoding='utf-8')
        cheb_filter = (include / 'rf-cheb-filter.inc').read_text(encoding='utf-8')
        functions = '\n'.join(
            re.findall(r'(?m)^const (?:int IQ_RF_KIND|float IQ_TX_FILTER)_\w+ = [\d.]+;$', rf_filter) +
            [shader_function(rf_filter, signature) for signature in (
                'bool rf_filter_design(', 'vec2 rf_filter_tap(')] +
            [shader_function(transmit, 'vec4 rf_filter_transmit_sample('),
             shader_function(receive, 'vec4 rf_filter_receive_sample(')] +
            [shader_function(cheb_filter, signature) for signature in (
                'vec2 rf_cheb_tap(', 'vec2 rf_cheb_response(', 'float rf_cheb_interpolation_weight(',
                'bool rf_cheb_alignment(', 'vec4 rf_cheb_consumer_sample(')])
        taps = '\n'.join((temp / name).read_text(encoding='utf-8')
                         for name in ('rf-taps.inc', 'rf-cheb-taps.inc'))
        source = temp / 'rf-filter.cpp'
        cls.executable = temp / 'rf-filter-test'
        source.write_text(HARNESS + glsl_to_cpp(taps) +
                          glsl_to_cpp(functions) + MAIN, encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(cls.executable)],
                       check=True)
        cls.cheb_length, cls.cheb = chebyshev_tables(
            FS_MHZ, _constant(include / 'common.inc', 'FILTER_THRESHOLD_ANALOG'))

    def run_harness(self, commands):
        result = subprocess.run([str(self.executable)], input='\n'.join(commands) + '\n',
                                capture_output=True, text=True, check=True)
        return [[float(value) for value in line.split()] for line in result.stdout.splitlines()]

    @staticmethod
    def data(signal):
        return 'data {} {}'.format(len(signal), ' '.join(
            f'{complex(v).real!r} {complex(v).imag!r}' for v in signal))

    @staticmethod
    def cheb_args(set_index, tracking, whole, weights):
        return f'cheb {set_index} {tracking!r} {whole!r} ' + ' '.join(repr(float(w)) for w in weights)

    def cheb_taps(self, set_index, tracking):
        return [b + tracking * s for b, s in self.cheb[set_index]]

    def align(self, set_index, tracking, color_hz, rate=SAMPLE_RATE):
        row = self.run_harness([f'align {set_index} {tracking!r} {color_hz!r} {rate!r}'])
        return bool(row[0][0]), row[0][1], row[0][2:] + row[1]

    def test_hamming_stages_match_centered_reference(self):
        rng = random.Random(1)
        length = 300
        real_input = [rng.uniform(-1.0, 1.0) for _ in range(length)]
        iq_input = [complex(rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0)) for _ in range(length)]
        for index, region in enumerate(RF_REGION_SETS):
            for percent, vsb in ((0, 0), (37, 0), (100, 0), (100, 1)):
                with self.subTest(set=region.name, tracking=percent, vsb=vsb):
                    taps = full_hamming(region, bool(vsb), 0.0 if vsb else percent * MAX_TRACKING / 100)
                    mode = 1 if vsb else 2
                    rows = self.run_harness([self.data(real_input), f'tx {index} {percent} {mode} run {WIDTH}'])
                    for row, wanted in zip(rows, convolve(taps, real_input)):
                        self.assertAlmostEqual(row[0], wanted.real, delta=2e-5)
                        self.assertAlmostEqual(row[1], wanted.imag, delta=2e-5)
                        self.assertEqual(row[2:], [0, 1])
            with self.subTest(set=region.name, receiver=True):
                taps = full_hamming(region, False, 0.0)
                rows = self.run_harness([self.data(iq_input), f'rx {index} 100 0 run {WIDTH}'])
                for row, wanted in zip(rows, convolve(taps, iq_input)):
                    self.assertAlmostEqual(row[0], wanted.real, delta=2e-5)
                    self.assertEqual(row[1:], [0, 0, 1])

    def test_hamming_channels_reject_40_db_with_unit_carrier_gain(self):
        for region in RF_REGION_SETS:
            for vsb, tracking in ((False, 0.0), (False, 0.5 * MAX_TRACKING),
                                  (False, MAX_TRACKING), (True, 0.0)):
                with self.subTest(set=region.name, vsb=vsb, tracking=tracking):
                    taps = full_hamming(region, vsb, tracking)
                    ordered = [taps[k] for k in sorted(taps)]
                    self.assertAlmostEqual(abs(response(ordered, 0.0)), 1.0, places=9)
                    self.assertLessEqual(stopband_peak(ordered, region, FS_MHZ), 0.01)

    def test_design_and_sample_guards(self):
        nan = 'nan'
        # Transmitter filter modes: 0 consumer (Chebyshev), 1 broadcast (VSB), 2 legacy.
        cases = [(0, 50, 1, 2, 1), (4, 100, 1, 2, 1), (0, 0, 1, 1, 1), (0, 101, 0, 0, 1),
                 (0, 101, 1, 1, 1), (-1, 50, 1, 2, 0), (5, 50, 0, 0, 0), (0, 101, 1, 2, 0),
                 (0, -1, 1, 2, 0), (0, nan, 1, 2, 0), (3, 50, 1, 0, 1), (0, 101, 1, 0, 0),
                 (0, 50, 1, 3, 0), (0, 50, 1, 0.5, 0), (0, 50, 1, -1, 0), (0, 50, 1, nan, 0),
                 (0, 50, 0, 7, 1)]
        rows = self.run_harness([f'design {s} {p} {tx} {mode}' for s, p, tx, mode, _ in cases])
        for row, (set_index, percent, tx, mode, ok) in zip(rows, cases):
            with self.subTest(set=set_index, tracking=percent, tx=tx, mode=mode):
                self.assertEqual(row[0], ok)
                if not ok:
                    self.assertEqual(row[1:], [0, 0, 0, 0])
                elif not (tx and mode == 0):
                    self.assertEqual(row[4], -1)
        self.assertEqual(rows[0][2], 50 * MAX_TRACKING / 100)
        self.assertEqual(rows[3][2:4], [0, 1])
        self.assertEqual(rows[10][2], 50 * MAX_TRACKING / 100)
        self.assertEqual(rows[10][4], 3)
        for prefix in ('tx 0 50 2', 'rx 0 0 0', self.cheb_args(0, 1.0, 0.0, DELTA)):
            with self.subTest(stage=prefix.split()[0]):
                rows = self.run_harness([self.data([1.0] * 64), f'{prefix} at 16 64 0 0 0',
                                         f'{prefix} at 16 64 1 0 4', f'{prefix} at 16 64 1 16 0'])
                self.assertEqual(rows[0], [0, -1, 1, 0, 1, 1])
                self.assertEqual(rows[1], [0, -1, 0, 0, 0, 0])
                self.assertEqual(rows[2], [0, -1, 0, 0, 0, 0])

    def test_chebyshev_is_causal_tap_form_of_interpolated_output(self):
        origin = 40
        impulse = [0.0] * (origin + self.cheb_length + 20)
        impulse[origin] = 1.0
        tracking = 1.3
        rows = self.run_harness([self.data(impulse), self.cheb_args(0, tracking, 0.0, DELTA) + f' run {WIDTH}'])
        taps = self.cheb_taps(0, tracking)
        for n, row in enumerate(rows):
            wanted = taps[n - origin] if 0 <= n - origin < len(taps) else 0j
            if n < origin:
                self.assertEqual(row[:2], [0, 0])
            self.assertAlmostEqual(row[0], wanted.real, delta=1e-6)
            self.assertAlmostEqual(row[1], wanted.imag, delta=1e-6)

        # Output is sum_j w_j y[n + whole - 3 + j] for the zero-extended causal response y.
        rng = random.Random(2)
        signal = [rng.uniform(-1.0, 1.0) for _ in range(260)]
        ok, whole, weights = self.align(0, tracking, 3579545.0)
        self.assertTrue(ok)
        causal = [sum(taps[k] * signal[m - k] for k in range(len(taps)) if 0 <= m - k < len(signal))
                  for m in range(len(signal) + int(whole) + 8)]
        rows = self.run_harness([self.data(signal), self.cheb_args(0, tracking, whole, weights) + f' run {WIDTH}'])
        for n, row in enumerate(rows):
            wanted = sum(w * causal[p] for j, w in enumerate(weights)
                         if 0 <= (p := n + int(whole) - 3 + j))
            self.assertAlmostEqual(row[0], wanted.real, delta=2e-5)
            self.assertAlmostEqual(row[1], wanted.imag, delta=2e-5)

        rows = self.run_harness([self.data(signal), self.cheb_args(0, tracking, whole, weights) +
                                 f' at {WIDTH} {len(signal)} 1 {(len(signal) - 1) % WIDTH} {(len(signal) - 1) // WIDTH}'])
        self.assertGreater(rows[0][0], 0)
        self.assertEqual(rows[0][1], len(signal) - 1)

    def test_chebyshev_channels_reject_40_db_and_track_upper_sideband(self):
        for index, region in enumerate(RF_REGION_SETS):
            for tracking in (0.0, 0.5 * MAX_TRACKING, MAX_TRACKING):
                with self.subTest(set=region.name, tracking=tracking):
                    taps = self.cheb_taps(index, tracking)
                    self.assertAlmostEqual(abs(response(taps, 0.0)), 1.0, delta=0.005)
                    self.assertLessEqual(stopband_peak(taps, region, FS_MHZ), 0.01)
        omega = lambda mhz: 2.0 * math.pi * mhz / FS_MHZ
        flat, boosted = self.cheb_taps(0, 0.0), self.cheb_taps(0, MAX_TRACKING)
        self.assertGreater(abs(response(boosted, omega(3.58))), 2.5 * abs(response(flat, omega(3.58))))
        self.assertLess(abs(response(boosted, omega(-0.5))), 1.2 * abs(response(flat, omega(-0.5))))

    def test_chebyshev_alignment_restores_hue_near_luma_delay(self):
        origin = 128
        for index, region in enumerate(RF_REGION_SETS):
            color = 3579545.0 if region.name == 'M_N' else 4433619.0
            w = 2.0 * math.pi * color / SAMPLE_RATE
            receiver = full_hamming(region, False, 0.0)
            rx = lambda f: sum(h * cmath.exp(-1j * f * k) for k, h in receiver.items())
            for tracking in (0.0, 0.5 * MAX_TRACKING, MAX_TRACKING):
                with self.subTest(set=region.name, tracking=tracking):
                    ok, whole, weights = self.align(index, tracking, color)
                    self.assertTrue(ok)
                    impulse = [0.0] * (origin + self.cheb_length + 32)
                    impulse[origin] = 1.0
                    rows = self.run_harness([self.data(impulse),
                                             self.cheb_args(index, tracking, whole, weights) + ' run 1024'])
                    aligned = [complex(row[0], row[1]) for row in rows]
                    shift = lambda f: response(aligned, f) * cmath.exp(1j * f * origin)
                    chroma = 0.5 * (rx(w) * shift(w) + (rx(-w) * shift(-w)).conjugate())
                    # Phase is meaningless once the channel suppresses the subcarrier.
                    if abs(chroma) > 0.01:
                        self.assertLess(abs(cmath.phase(chroma)), 0.02)
                    real = [value.real for value in aligned]
                    moment = sum((n - origin) * v for n, v in enumerate(real)) / sum(real)
                    self.assertLessEqual(abs(moment), math.pi / w + 0.1)
                    self.assertLessEqual(stopband_peak(aligned, region, FS_MHZ), 0.01)
                    if region.name == 'M_N':
                        causal = [tap.real for tap in self.cheb_taps(index, tracking)]
                        self.assertLess(abs(step_midpoint(real, origin)), abs(step_midpoint(causal, 0)))

    def test_chebyshev_alignment_rejects_invalid_inputs(self):
        ok, whole, weights = self.align(0, 1.0, 0.0)
        self.assertTrue(ok)
        delay = sum(n * tap.real for n, tap in enumerate(self.cheb_taps(0, 1.0)))
        self.assertEqual(whole, math.floor(delay))
        self.assertAlmostEqual(sum(weights), 1.0, places=5)
        for set_index, color, rate in ((-1, 3579545.0, SAMPLE_RATE), (5, 3579545.0, SAMPLE_RATE),
                                       (0, 'inf', SAMPLE_RATE), (0, 'nan', SAMPLE_RATE),
                                       (0, -1.0, SAMPLE_RATE), (0, 0.5 * SAMPLE_RATE, SAMPLE_RATE),
                                       (0, 3579545.0, 'inf'), (0, 3579545.0, 0.0)):
            with self.subTest(set=set_index, color=color, rate=rate):
                row = self.run_harness([f'align {set_index} 1.0 {color} {rate}'])
                self.assertEqual(row[0][:2], [0, 0])
                self.assertEqual(row[0][2:] + row[1], list(DELTA))


if __name__ == '__main__':
    unittest.main()
