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
from fractions import Fraction
from pathlib import Path

from shader_test_support import ROOT, shader_function, timing_profile_source


TIMING_PARAMETERS = (
    'TIMING_PROFILE',
    'SC_FREQ_MODE', 'SC_FREQ_WHOLE', 'SC_FREQ_FRAC6', 'SC_FREQ_FRAC11',
    'PIXEL_CLOCK_MODE', 'PIXEL_CLOCK_WHOLE', 'PIXEL_CLOCK_FRAC6', 'PIXEL_CLOCK_FRAC11',
    'H_FREQ_MODE', 'H_FREQ', 'V_FREQ_MODE', 'V_FREQ',
    'SHORTEN_ODD_FIELD_TIME', 'FIELD_ODD', 'PHASE_ZERO',
)

# https://www.scanlineclassic.com/theory/timings.html, SFC/SNES.
# Field lengths are ordered by the reference's first field: NTSC/PAL-M even, PAL odd.
REFERENCES = {
    'ntsc': {
        'subcarrier_hz': Fraction(3_579_545),
        'clock_hz': 21_477_270,
        'carrier_per_clock': Fraction(1, 6),
        'field_clocks': {False: (357_368, 357_364), True: (358_732, 357_368)},
        'lines': {False: (262, 262), True: (263, 262)},
    },
    'pal': {
        'subcarrier_hz': Fraction(17_734_475, 4),
        'clock_hz': 21_281_370,
        'carrier_per_clock': Fraction(5, 24),
        'field_clocks': {False: (425_568, 425_568), True: (425_572, 426_932)},
        'lines': {False: (312, 312), True: (312, 313)},
    },
    'palm': {
        'subcarrier_hz': Fraction(3_575_611),
        # The reference's 21.45367 MHz clock is rounded; use its stated 6x ratio.
        'clock_hz': 21_453_666,
        'carrier_per_clock': Fraction(1, 6),
        'field_clocks': {False: (357_368, 357_364), True: (358_732, 357_368)},
        'lines': {False: (262, 262), True: (263, 262)},
    },
}
NORMAL_LINE_CLOCKS = 1364
FIELD_COUNTS = (0, 1, 2, 3, 7, 100, 10_000, 16_777_216, 16_777_217, 4_294_967_295)
def load_timing_parameters(profile_name):
    defaults = (ROOT / 'shaders' / 'menus' / 'parameters' / 'sys-timing.inc').read_text(encoding='utf-8')
    parameters = {}
    for name in TIMING_PARAMETERS:
        match = re.search(r'^#pragma parameter ' + name + r' "[^"]*" (\S+)', defaults, re.MULTILINE)
        if match is None:
            raise ValueError(f'Missing shader default for {name}')
        parameters[name] = float(match.group(1))
    catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
    parameters['TIMING_PROFILE'] = next(
        profile['id'] for profile in catalog['profiles'] if profile['name'] == profile_name)
    return parameters


def cpp_profile_source(source):
    source = re.sub(r'const ivec2 TIMING_RASTER_EXCEPTIONS\[\] = ivec2\[\]\((.*?)\n\);',
                    r'const ivec2 TIMING_RASTER_EXCEPTIONS[] = {\1\n};', source, flags=re.DOTALL)
    return re.sub(r'\bout (float|int|bool|vec4|ivec2)\s+(\w+)', r'\1& \2', source)


def cpp_shader_source(profile_source=None):
    common = (ROOT / 'shaders' / 'include' / 'common.inc').read_text(encoding='utf-8')
    modulation = (ROOT / 'shaders' / 'include' / 'modulation.inc').read_text(encoding='utf-8')
    contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
    declarations = []
    for source, name in (
        (common, 'EPS'), (modulation, 'NTSC_FSC'), (modulation, 'PAL_FSC'),
        (modulation, 'PAL_M_FSC'), (modulation, 'PAL_N_FSC'), (modulation, 'NTSC_H_FREQ'),
        (modulation, 'PAL_H_FREQ'), (modulation, 'PAL_M_H_FREQ'),
        (modulation, 'PAL_M_FSC_PARTS'), (modulation, 'PAL_N_FSC_PARTS'),
    ):
        match = re.search(r'^(?:const (?:float|vec3) |#define )' + name + r'\b[^\n]*', source, re.MULTILINE)
        if match is None:
            raise ValueError(f'Missing shader declaration for {name}')
        declarations.append(match.group())

    functions = [
        shader_function(modulation, signature)
        for signature in (
            'void compute_subcarrier_freq(', 'float compute_receiver_subcarrier_freq(', 'float compute_pixel_clock(',
            'float compute_h_freq(', 'float compute_stored_line_width(', 'void compute_v_lines_per_field(',
        )
    ]
    functions.extend(
        shader_function(contract, signature)
        for signature in (
            'bool timing_valid_parts(', 'double timing_decimal_ticks(', 'double timing_add_mod(',
            'double timing_remainder(', 'double timing_gcd(', 'double timing_multiply_mod(',
            'double timing_rational_clock_phase(', 'double timing_fractional_clock_phase(',
            'float contract_subcarrier_freq_hz(', 'float contract_pixel_clock(',
            'float contract_fs_original(', 'float contract_h_frequency(',
            'float contract_clocks_per_line(', 'float contract_frame_width(',
            'float contract_frame_height(', 'float contract_full_frame_height(',
            'float contract_is_interlaced(', 'float contract_field_parity(',
            'float contract_initial_field_phase_frac(',
            'float contract_initial_subcarrier_phase_frac(',
        )
    )
    profiles = cpp_profile_source(profile_source if profile_source is not None else timing_profile_source())
    source = '\n'.join(declarations + [profiles] + functions)
    source = re.sub(r'\bout (float|int|bool)\s+(\w+)', r'\1& \2', source)
    # GLSL decimal literals are float unless explicitly suffixed with lf.
    return re.sub(
        r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
        lambda match: match.group(1) + ('' if match.group(2) else 'f'),
        source,
    )


CPP_HEADER = r'''
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
using std::max;
using std::round;
using std::ceil;
using std::floor;
using std::isinf;
using uint = unsigned int;
struct vec2 {
    float x, y;
    explicit vec2(float value) : x(value), y(value) {}
    vec2(float x, float y) : x(x), y(y) {}
};
struct vec3 {
    float x, y, z;
    vec3() = default;
    vec3(float x, float y, float z) : x(x), y(y), z(z) {}
    explicit vec3(float value) : x(value), y(value), z(value) {}
};
struct vec4 {
    float x, y, z, w;
    explicit vec4(float value) : x(value), y(value), z(value), w(value) {}
    vec4(float x, float y, float z, float w) : x(x), y(y), z(z), w(w) {}
};
struct ivec2 {
    int x, y;
    ivec2(int x, int y) : x(x), y(y) {}
};
struct dvec2 {
    double x, y;
    explicit dvec2(double value) : x(value), y(value) {}
    dvec2(double x, double y) : x(x), y(y) {}
};
struct dvec4 {
    double x, y, z, w;
    explicit dvec4(double value) : x(value), y(value), z(value), w(value) {}
    dvec4(double x, double y, double z, double w) : x(x), y(y), z(z), w(w) {}
};
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
float fract(float x) { return x - std::floor(x); }
double fract(double x) { return x - std::floor(x); }
'''

CPP_MAIN = r'''
int main() {
    float width, height, fps, profile, region_525, sc_mode, pc_mode, h_mode, h, v_mode, v, shorten, field_odd, phase;
    uint geometry_field;
    vec3 sc_parts, pc_parts;
    if (!(std::cin >> width >> height >> fps >> profile >> region_525 >> sc_mode >> sc_parts.x >> sc_parts.y >> sc_parts.z
                   >> pc_mode >> pc_parts.x >> pc_parts.y >> pc_parts.z
                   >> h_mode >> h >> v_mode >> v >> shorten >> field_odd >> phase >> geometry_field)) return 1;
    vec2 size{width, height};
    int mode = timing_profile_select(profile, size, fps, region_525, 0, 0);
    sc_mode = timing_profile_sc_mode(mode, sc_mode, fps, region_525, 0.0f);
    pc_mode = timing_profile_pixel_mode(mode, pc_mode);
    h_mode = timing_profile_h_mode(mode, h_mode);
    h = timing_profile_h_freq(mode, h);
    v_mode = timing_profile_v_mode(mode, height, v_mode);
    v = timing_profile_v_freq(mode, height, geometry_field, field_odd, v);
    shorten = timing_profile_field_adjustment(mode, shorten);
    phase += timing_profile_initial_phase(mode, 0.0);
    float sc = sc_parts.x + sc_parts.y * 1.0e-6f + sc_parts.z * 1.0e-11f;
    float pc = timing_profile_pixel_value(mode, pc_parts.x + pc_parts.y * 1.0e-6f + pc_parts.z * 1.0e-11f);
    std::cout << std::setprecision(17)
        << contract_subcarrier_freq_hz(fps, sc_mode, sc) << ' '
        << contract_pixel_clock(pc_mode, pc, sc_mode, sc, fps) << ' '
        << contract_fs_original(fps, sc_mode, sc, pc_mode, pc) << ' '
        << contract_h_frequency(fps, sc_mode, sc, pc_mode, pc, h_mode, h) << ' '
        << contract_clocks_per_line(fps, sc_mode, sc, pc_mode, pc, h_mode, h) << ' '
        << contract_frame_width(fps, sc_mode, sc, pc_mode, pc, h_mode, h) << ' '
        << contract_frame_height(size, fps, v_mode, v, sc_mode, sc, pc_mode, pc, h_mode, h) << ' '
        << timing_profile_full_frame_height(mode, height,
            contract_full_frame_height(size, fps, v_mode, v, sc_mode, sc, pc_mode, pc, h_mode, h)) << ' '
        << contract_is_interlaced(size, fps, v_mode, v, sc_mode, sc, pc_mode, pc, h_mode, h);
    uint field;
    while (std::cin >> field) {
        std::cout << ' ' << contract_initial_subcarrier_phase_frac(
            size, fps, field, pc_mode, pc, sc_mode, sc, h_mode, h, v_mode, v, shorten, field_odd,
            pc_parts, sc_parts, timing_profile_pixel_ratio(mode), phase, timing_profile_field_clock_numerators(mode),
            timing_profile_field_clock_denominators(mode), timing_profile_first_field_odd(mode, -1.0), vec3(-1))
            << ' ' << contract_initial_field_phase_frac(
            size, fps, field, pc_mode, pc, sc_mode, sc, h_mode, h, v_mode, v, phase)
            << ' ' << contract_field_parity(field, field_odd, fps, sc_mode, sc,
                                             timing_profile_first_field_odd(mode, -1.0));
    }
    std::cout << '\n';
}
'''


def reference_phase(region, interlaced, field_count, phase_zero=0, reverse=False, shorten=True):
    reference = REFERENCES[region]
    first, second = reference['field_clocks'][interlaced]
    if not shorten:
        if region in ('ntsc', 'palm') and not interlaced:
            second += 4
        if region == 'pal' and interlaced:
            first -= 4
    if reverse:
        first, second = second, first
    clocks = (field_count // 2) * (first + second) + (field_count % 2) * first
    return (float((clocks * reference['carrier_per_clock']) % 1) + phase_zero / 360) % 1


def phase_distance(actual, expected):
    return abs((actual - expected + 0.5) % 1.0 - 0.5)


class SfcContractTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        cls.parameters = {
            region: load_timing_parameters('sfc')
            for region, reference in REFERENCES.items()
        }
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.executables = {}
        source = Path(temporary.name) / 'contract.cpp'
        executable = Path(temporary.name) / 'contract'
        source.write_text(CPP_HEADER + cpp_shader_source() + CPP_MAIN, encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        cls.executable = executable

    @classmethod
    def run_case(cls, region, mode, offset=0, reverse=False, parameters=None, fps=None,
                 executable=None, geometry_field=0):
        reference = REFERENCES[region]
        interlaced = mode[1] > 300
        if fps is None:
            fps = 2 * reference['clock_hz'] / sum(reference['field_clocks'][interlaced])
        settings = dict(cls.parameters[region] if parameters is None else parameters)
        settings['PHASE_ZERO'] = (settings['PHASE_ZERO'] + offset) % 360
        settings['FIELD_ODD'] = float(reverse)
        region_525 = 3 if region == 'palm' else 0
        inputs = [*mode, fps, settings['TIMING_PROFILE'], region_525]
        inputs.extend(settings[name] for name in TIMING_PARAMETERS if name != 'TIMING_PROFILE')
        inputs.append(geometry_field)
        inputs.extend(FIELD_COUNTS)
        output = subprocess.run(
            [str(executable or cls.executable)], input=' '.join(map(str, inputs)), text=True,
            capture_output=True, check=True,
        ).stdout
        values = [float(value) for value in output.split()]
        if len(values) != 9 + 3 * len(FIELD_COUNTS):
            raise ValueError(f'Unexpected contract output for {region} {mode}: {output!r}')
        return values









    def test_slightly_cropped_source_sizes_keep_field_timing(self):
        for region, mode, fps in (
            ('ntsc', (254, 220), 60.0),
            ('ntsc', (508, 444), 60.0),
            ('pal', (254, 220), 50.0),
            ('pal', (508, 468), 50.0),
            ('palm', (254, 220), 60.0),
            ('palm', (508, 444), 60.0),
        ):
            with self.subTest(region=region, mode=mode):
                values = self.run_case(region, mode, fps=fps)
                interlaced = mode[1] > 300
                self.assertEqual(values[8], float(interlaced))
                self.assertEqual(values[6], REFERENCES[region]['lines'][interlaced][0])
                for index, field in enumerate(FIELD_COUNTS):
                    expected = reference_phase(region, interlaced, field)
                    self.assertLessEqual(phase_distance(values[9 + 3 * index], expected), 1e-5)

    def test_mode_switch_uses_current_mode_virtual_history(self):
        for region, mode, fps in (
            ('ntsc', (256, 224), 60.0),
            ('pal', (256, 478), 50.0),
            ('palm', (256, 224), 60.0),
            ('ntsc', (256, 478), 60.0),
            ('ntsc', (256, 224), 60.0),
        ):
            values = self.run_case(region, mode, fps=fps)
            for index, field in enumerate(FIELD_COUNTS):
                with self.subTest(region=region, mode=mode, field=field):
                    expected = reference_phase(region, mode[1] > 300, field)
                    self.assertLessEqual(phase_distance(values[9 + 3 * index], expected), 1e-5)

    def test_fractional_clock_phase_with_large_carrier_ratio(self):
        source = self.executable.with_name('fractional-phase.cpp')
        executable = self.executable.with_name('fractional-phase')
        source.write_text(CPP_HEADER + cpp_shader_source() + r'''
int main() {
    double numerator, denominator, fraction;
    uint fields;
    while (std::cin >> numerator >> denominator >> fraction >> fields)
        std::cout << std::setprecision(17)
                  << fract(timing_fractional_clock_phase(fraction, numerator, denominator) * double(fields)) << '\n';
}
''', encoding='utf-8')
        subprocess.run([shutil.which('g++'), '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        cases = (
            (100000000000, 3, Fraction(1, 8), 4_294_967_295),
            (443361866667, 5320342400000, Fraction(32767, 32768), 4_294_967_295),
        )
        inputs = ''.join(f'{num} {den} {float(fraction)} {fields}\n' for num, den, fraction, fields in cases)
        result = subprocess.run([str(executable)], input=inputs, text=True, capture_output=True, check=True)
        for (num, den, fraction, fields), actual in zip(cases, result.stdout.split(), strict=True):
            expected = float((Fraction(num, den) * fraction * fields) % 1)
            self.assertLessEqual(phase_distance(float(actual), expected), 1 / 360)


class DisplayCarrierTimingTests(unittest.TestCase):
    def test_region_carrier_and_phase_follow_system_clock(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        region_source = (ROOT / 'shaders' / 'include' / 'region-select.inc').read_text(encoding='utf-8')
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-carrier.cpp'
            executable = Path(temp) / 'display-carrier'
            source.write_text(CPP_HEADER + '''
#define OPTION_DEFAULT_REGION_525 2
#define OPTION_DEFAULT_REGION_625 4
''' + cpp_shader_source() + region_source + r'''
int main() {
    float profile, fps, width, height, r525, r625, legacy_sc, legacy_pc_mode;
    uint field;
    while (std::cin >> profile >> fps >> width >> height >> r525 >> r625
                    >> legacy_sc >> legacy_pc_mode >> field) {
        vec2 size(width, height);
        int mode = timing_profile_select(profile, size, fps, r525, r625, 0);
        float sc_mode = timing_profile_sc_mode(mode, legacy_sc, fps, r525, r625);
        float pc_mode = timing_profile_pixel_mode(mode, legacy_pc_mode);
        float pc = timing_profile_pixel_value(mode, legacy_pc_mode >= 0.5 ? 6.0 : 13.5);
        float hm = timing_profile_h_mode(mode, 0), h = timing_profile_h_freq(mode, 0);
        float vm = timing_profile_v_mode(mode, height, 5);
        float v = timing_profile_v_freq(mode, height, field, 0, 262);
        float shorten = timing_profile_field_adjustment(mode, 0);
        float display_mode = region_display_carrier_mode(fps, r525, r625);
        float system_hz, display_hz;
        int standard;
        compute_subcarrier_freq(sc_mode, 0, fps, system_hz, standard);
        display_hz = compute_receiver_subcarrier_freq(display_mode, system_hz, fps);
        vec3 parts(-1);
        if (display_mode == 3) {
            parts = PAL_M_FSC_PARTS;
        } else if (display_mode == 6) {
            parts = PAL_N_FSC_PARTS;
        }
        float phase = contract_initial_subcarrier_phase_frac(
            size, fps, field, pc_mode, pc, sc_mode, 0, hm, h, vm, v, shorten, 0,
            legacy_pc_mode >= 0.5 ? vec3(6, 0, 0) : vec3(13, 500000, 0),
            vec3(0, 0, 0), timing_profile_pixel_ratio(mode), 0,
            timing_profile_field_clock_numerators(mode), timing_profile_field_clock_denominators(mode),
            timing_profile_first_field_odd(mode, -1), parts);
        std::cout << std::setprecision(17) << mode << ' ' << sc_mode << ' '
                  << system_hz << ' ' << display_hz << ' '
                  << region_display_pal(timing_profile_pal(mode, fps <= 55 ? 1 : 0), fps, r525)
                  << ' ' << phase << '\n';
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            cases = (
                # The receiver follows the source even if the region cannot lock.
                ((2, 60, 320, 240, 0, 0, 0, 0), (5, 1, 3579545, 3579545, 1),
                 (897487, 897487), Fraction(1, 15)),
                ((2, 60, 320, 480, 0, 0, 0, 0), (5, 1, 3579545, 3579545, 1),
                 (897487, 894075), Fraction(1, 15)),
                ((2, 50, 320, 288, 0, 0, 0, 0), (6, 2, 4433618.75, 4433618.75, 1),
                 (1069170, 1069170), Fraction(1, 12)),
                ((2, 50, 320, 576, 0, 0, 0, 0), (6, 2, 4433618.75, 4433618.75, 1),
                 (1062360, 1065765), Fraction(1, 12)),
                # SFC has a defined PAL-N profile and matched display carrier.
                ((1, 50, 256, 224, 0, 0, 0, 0), (4, 6, 3582056.25, 3582056.25, 1),
                 (425568, 425568), Fraction(1, 6)),
                # SFC actually has a PAL-M profile.
                ((1, 60, 256, 224, 3, 1, 0, 0), (3, 3, 3575611, 3575611, 1),
                 (357368, 357364), Fraction(1, 6)),
                # Explicit overrides replace the configured PAL defaults.
                ((2, 60, 320, 240, 1, 0, 0, 0), (5, 1, 3579545, 3579545, 0),
                 (897487, 897487), Fraction(1, 15)),
                ((2, 50, 320, 288, 0, 1, 0, 0), (6, 2, 4433618.75, 4433618.75, 1),
                 (1069170, 1069170), Fraction(1, 12)),
                # Legacy auto falls back; explicit PAL-M remains a system override.
                ((0, 60, 256, 224, 0, 0, 0, 0), (0, 1, 3579545, 3579545, 1),
                 (224796, 224796), Fraction(3579545, 13500000)),
                ((0, 60, 256, 224, 0, 0, 3, 1), (0, 3, 3575611, 3575611, 1),
                 (357368, 357368), Fraction(1, 6)),
                ((0, 50, 256, 224, 0, 5, 0, 0), (0, 2, 4433618.75, 4433618.75, 1),
                 (226368, 226368), Fraction(443361875, 100 * 13500000)),
                ((0, 50, 256, 224, 0, 5, 6, 1), (0, 6, 3582056.25, 3582056.25, 1),
                 (360512, 360512), Fraction(1, 6)),
            )
            fields = (0, 1, 2, 17, 16_777_217, 4_294_967_295)
            inputs = ''.join(' '.join(map(str, (*args, field))) + '\n'
                             for args, _, _, _ in cases for field in fields)
            result = subprocess.run([str(executable)], input=inputs, text=True, capture_output=True, check=True)
        rows = [tuple(map(float, line.split())) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(cases) * len(fields))
        for case_index, (args, expected, lengths, ratio) in enumerate(cases):
            for field_index, field in enumerate(fields):
                with self.subTest(args=args, field=field):
                    row = rows[case_index * len(fields) + field_index]
                    self.assertEqual(row[:2], expected[:2])
                    self.assertAlmostEqual(row[2], expected[2], delta=0.5)
                    self.assertAlmostEqual(row[3], expected[3], delta=0.5)
                    self.assertEqual(row[4], expected[4])
                    clocks = (field // 2) * sum(lengths) + (field % 2) * lengths[0]
                    self.assertLessEqual(phase_distance(row[5], float((clocks * ratio) % 1)), 1e-5)


if __name__ == '__main__':
    unittest.main()
