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

import copy
import json
import math
import re
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from timing import test_contract_timings as contract_timings
from scripts.generate_timing_profiles import generate_source, generate_source_parts, generate_timing_profiles
from timing.test_contract_timings import (
    CPP_HEADER, CPP_MAIN, FIELD_COUNTS, ROOT,
    cpp_profile_source, cpp_shader_source, phase_distance,
)
from shader_test_support import shader_function


class TimingProfileGenerationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))

    def test_shader_is_generated_in_output_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'out' / 'shaders'
            generate_timing_profiles(ROOT, output)
            _, parts = generate_source_parts(self.data)
            for name, content in parts.items():
                self.assertEqual((output / name).read_text(encoding='utf-8'), content)

    def test_ide_prototypes_match_generated_api(self):
        prototype = '\n'.join((ROOT / 'shaders' / 'include' / name).read_text(encoding='utf-8')
                              for name in ('timing-profiles.inc', 'timing-raster-position.inc',
                                           'timing-presentation.inc'))
        generated = generate_source(self.data)
        signature = r'(?m)^(\w+\s+\w+\s*\([^;{}]*\))\s*(?=%s)'
        normalize = lambda matches: {' '.join(match.split()) for match in matches}
        self.assertEqual(normalize(re.findall(signature % ';', prototype)),
                         normalize(re.findall(signature % r'\{', generated)))
        constant = r'(?m)^const\s+(\w+)\s+(\w+)(?:\[[^]]*\])?\s*='
        self.assertEqual(set(re.findall(constant, prototype)), set(re.findall(constant, generated)))

    def test_expensive_raster_helpers_are_only_in_their_generated_parts(self):
        complete, parts = generate_source_parts(self.data)
        signatures = {
            'timing-raster-position.inc': ('vec2 timing_profile_raster_position(',),
            'timing-presentation.inc': ('vec2 timing_profile_line_range(',
                                        'bool timing_profile_presentation_fits('),
        }
        for owner, functions in signatures.items():
            for signature in functions:
                self.assertEqual(shader_function(parts[owner], signature),
                                 shader_function(complete, signature))
                for other in parts:
                    if other != owner:
                        self.assertNotIn(signature, parts[other])

    def test_invalid_profiles_are_rejected(self):
        mutations = (
            lambda data: data['profiles'].append(copy.deepcopy(data['profiles'][0])),
            *(lambda data, value=value: data['profiles'][0]['modes'][0].update(pixel_clock_multiplier=value)
              for value in ([0, 1], [1, 0], [-1, 1], [True, 1], [1, 1.0], [1], [1, 2, 3],
                            [501, 1], [2**24 + 1, 65537], [1, 2**24 + 1])),
            lambda data: data['profiles'][4]['modes'][0].update(pixel_clock_hz=0),
            lambda data: data['profiles'][4]['modes'][0].update(pixel_clock_hz=500000001),
            lambda data: data['profiles'][4]['modes'][0].update(pixel_clock_hz=24000000.0),
            lambda data: data['profiles'][4]['modes'][0].update(pixel_clock_multiplier=[6, 1]),
            lambda data: data['profiles'][4]['modes'][0].pop('pixel_clock_hz'),
            lambda data: data['profiles'][4]['modes'][0].update(subcarrier_hz=3579545),
            lambda data: data['profiles'][0]['rules'][0].update(mode='missing'),
            lambda data: data['profiles'][0]['rules'].append(
                {'priority': 1, 'mode': 'ntsc', 'min_fps': 60}),
            lambda data: data['profiles'][0]['remaps'][0].update(to='missing'),
            lambda data: data['profiles'][0]['modes'][0].update(initial_phase_degrees=1),
            lambda data: data['profiles'][0]['output_modes'][0].update(timing_modes=['missing']),
            lambda data: data['profiles'][0]['modes'][0]['field_clocks']['progressive'].update(even=[1, 0]),
            lambda data: data['profiles'][0]['modes'][0]['field_clocks']['progressive'].update(even=1.5),
            lambda data: data['profiles'][0]['modes'][0]['field_clocks']['interlaced'].update(odd=[1, 1048577]),
            lambda data: data['profiles'][0]['modes'][0]['field_clocks']['interlaced'].update(odd=2**52),
            lambda data: data['profiles'][0]['modes'][0].update(first_field='unknown'),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(interlace_height_threshold=0),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(vertical_sync_lines=-1),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(vertical_back_porch_lines=259),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(horizontal_back_porch_cycles=1264),
            *(lambda data, value=value: data['profiles'][3]['modes'][0]['raster'].update(
                horizontal_clamp_back_porch_cycles=value)
              for value in (None, True, -1, 1.5, 3420)),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(
                horizontal_clamp_back_porch_cycles=1264),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(horizontal_sync_cycles=1.5),
            lambda data: data['profiles'][0]['modes'][0]['field_lines']['interlaced'].update(even=0),
            lambda data: data['profiles'][0]['modes'][0]['field_lines']['progressive'].update(odd=True),
            lambda data: data['profiles'][0]['modes'][0]['line_overrides'][0].update(line=263),
            lambda data: data['profiles'][0]['modes'][0]['line_overrides'][0].update(clocks=0),
            lambda data: data['profiles'][0]['modes'][0]['line_overrides'][0].update(clocks=252),
            lambda data: data['profiles'][0]['modes'][0]['line_overrides'][0].update(clocks=1361),
            lambda data: data['profiles'][0]['modes'][0]['line_overrides'].append(
                copy.deepcopy(data['profiles'][0]['modes'][0]['line_overrides'][0])),
            lambda data: data['profiles'][1]['modes'][0].update(line_clocks={'odd': 3412}),
            lambda data: data['profiles'][1]['modes'][0]['line_clocks'].update(odd=0),
            lambda data: data['profiles'][1]['modes'][0]['line_clocks'].update(even=3414),
            lambda data: data['profiles'][1]['modes'][0]['field_clocks']['progressive'].update(even=897488),
            lambda data: data['profiles'][1]['modes'][0]['raster'].update(horizontal_back_porch_cycles=100),
            lambda data: data['profiles'][1]['modes'][0]['raster']['horizontal_modes'][0].update(clock_factor=20),
            lambda data: data['profiles'][5]['modes'][0]['raster'].update(horizontal_modes_fit='true'),
            lambda data: data['profiles'][0]['modes'][0]['raster'].update(horizontal_modes_fit='true'),
            lambda data: data['profiles'][0]['modes'][0]['raster']['horizontal_modes'][0].update(clock_factor=5),
        )
        for mutate in mutations:
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.subTest(mutation=mutate):
                with self.assertRaises(ValueError):
                    generate_source(data)

    def test_profile_cannot_exceed_timing_mode_menu(self):
        data = copy.deepcopy(self.data)
        modes = data['profiles'][3]['modes']
        modes.append(copy.deepcopy(modes[0]))
        with self.assertRaisesRegex(ValueError, 'TIMING_MODE menu limit'):
            generate_source(data)


    def test_build_rejects_invalid_region_remap(self):
        self.data['profiles'][0]['remaps'][0]['value'] = 3
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'presetdata').mkdir()
            (root / 'config').mkdir()
            (root / 'presetdata' / 'timing-profiles.json').write_text(json.dumps(self.data), encoding='utf-8')
            shutil.copy2(ROOT / 'config' / 'options.skel.cfg', root / 'config')
            with self.assertRaisesRegex(ValueError, 'Invalid region remap'):
                generate_timing_profiles(root)


class TimingProfileRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        data['profiles'][0]['modes'][2]['initial_phase_degrees'] = 37
        rules_data = copy.deepcopy(data)
        rules_data['profiles'][0]['rules'] = [
            {'priority': 1, 'mode': 'pal', 'min_width': 500, 'max_area': 300000},
            {'priority': 2, 'mode': 'palm', 'min_height': 200},
        ]
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.executables = {}
        for custom_rules in (False, True):
            source = re.sub(r'(?<=\d)lf\b', '', cpp_profile_source(generate_source(rules_data if custom_rules else data)))
            cpp = Path(temporary.name) / f'profile-{custom_rules}.cpp'
            executable = Path(temporary.name) / f'profile-{custom_rules}'
            cpp.write_text(CPP_HEADER + source + r'''
int main() {
    float profile, width, height, fps, region_525, region_625, timing_mode;
    while (std::cin >> profile >> width >> height >> fps >> region_525 >> region_625 >> timing_mode) {
        int mode = timing_profile_select(profile, vec2{width, height}, fps, region_525, region_625, timing_mode);
        std::cout << mode << ' ' << timing_profile_initial_phase(mode, 12.0f)
                  << ' ' << timing_profile_pal(mode, 0.25f) << '\n';
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(cpp), '-o', str(executable)], check=True)
            cls.executables[custom_rules] = executable

    def run_selection(self, profile, width, height, fps, region_525=0, custom_rules=False, region_625=0,
                      timing_mode=0):
        result = subprocess.run(
            [str(self.executables[custom_rules])],
            input=f'{profile} {width} {height} {fps} {region_525} {region_625} {timing_mode}\n',
            text=True, capture_output=True, check=True,
        )
        return tuple(float(value) for value in result.stdout.split())

    def test_override_and_relative_initial_phase(self):
        self.assertEqual(self.run_selection(1, 256, 224, 60), (1, 0, 0))
        self.assertEqual(self.run_selection(1, 256, 224, 60, region_525=3), (3, 37, 1))
        self.assertEqual(self.run_selection(1, 512, 478, 50, region_525=3), (2, 0, 1))

    def test_explicit_timing_mode_overrides_selection_and_region(self):
        self.assertEqual(self.run_selection(1, 256, 224, 60, region_525=3, timing_mode=1), (1, 0, 0))
        self.assertEqual(self.run_selection(1, 256, 224, 60, timing_mode=3), (3, 37, 1))
        self.assertEqual(self.run_selection(4, 320, 224, 60, timing_mode=1)[0], 11)
        self.assertEqual(self.run_selection(4, 256, 224, 60, timing_mode=8)[0], 18)
        self.assertEqual(self.run_selection(5, 320, 224, 60, timing_mode=1)[0], 19)
        self.assertEqual(self.run_selection(5, 320, 224, 60, timing_mode=3)[0], 21)
        for profile, mode in ((0, 1), (1, 5), (5, 4), (5, 5), (1, -1), (1, 1.5), (1, 9)):
            with self.subTest(profile=profile, timing_mode=mode):
                self.assertEqual(self.run_selection(profile, 256, 224, 60, timing_mode=mode)[0], -1)

    def test_neogeo_pal_selection(self):
        self.assertEqual(self.run_selection(5, 320, 224, 50)[0], 21)
        self.assertEqual(self.run_selection(5, 320, 224, 59.185)[0], 19)
        self.assertEqual(self.run_selection(5, 320, 224, 59.6)[0], 20)
        self.assertEqual(self.run_selection(5, 320, 224, 59.6, region_525=3)[0], 20)

    def test_neogeo_aes_regional_timing_data(self):
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        modes = {mode['name']: mode for mode in data['profiles'][4]['modes']}
        aes, pal = modes['aes'], modes['aes_pal']

        self.assertEqual((pal['subcarrier_hz'], pal['pixel_clock_hz']), (4433618.75, 24167829))
        self.assertEqual(pal['field_lines']['progressive'], {'even': 312, 'odd': 312})
        self.assertEqual(pal['field_clocks']['progressive'], {'even': 479232, 'odd': 479232})
        self.assertEqual(
            312 - pal['raster']['vertical_sync_lines'] - pal['raster']['vertical_back_porch_lines']
            - pal['raster']['active_field_lines'],
            64,
        )
        self.assertEqual(len(modes), 3)

    def test_configured_default_drives_auto_selection(self):
        source = re.sub(
            r'(?<=\d)lf\b',
            '',
            cpp_profile_source(generate_source(json.loads(
                (ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8')
            ))),
        )
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'default-region.cpp'
            executable = Path(temp) / 'default-region'
            cpp.write_text(CPP_HEADER + '#define OPTION_DEFAULT_REGION_525 2\n'
                           + '#define OPTION_DEFAULT_REGION_625 4\n' + source + r'''
int main() {
    std::cout << timing_profile_select(1.0f, vec2{256, 224}, 60.0f, 0.0f, 0.0f, 0.0f) << ' '
              << timing_profile_select(1.0f, vec2{256, 224}, 50.0f, 0.0f, 0.0f, 0.0f) << ' '
              << timing_profile_select(1.0f, vec2{256, 224}, 50.0f, 0.0f, 1.0f, 0.0f) << '\n';
}
''', encoding='utf-8')
            subprocess.run([shutil.which('g++'), '-std=c++17', '-O0', str(cpp), '-o', str(executable)], check=True)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), '3 4 2')

    def test_legacy_and_invalid_inputs(self):
        self.assertEqual(self.run_selection(0, 0, 0, 0), (0, 12, 0.25))
        for profile, width, height, fps in ((99, 256, 224, 60), (1, 0, 224, 60), (1, 256, 224, 0)):
            mode, phase, pal = self.run_selection(profile, width, height, fps)
            with self.subTest(profile=profile, width=width, fps=fps):
                self.assertEqual(mode, -1)
                self.assertNotEqual(phase, phase)
                self.assertNotEqual(pal, pal)

    def test_size_area_rules_and_explicit_priority(self):
        for width, height, expected in ((512, 224, 2), (256, 224, 3), (640, 480, 3), (256, 100, 1)):
            with self.subTest(width=width, height=height):
                mode, _, _ = self.run_selection(1, width, height, 60, custom_rules=True)
                self.assertEqual(mode, expected)











    def test_psx_periodic_lines_and_overrides(self):
        compiler = shutil.which('g++')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][1]['modes'][0]
        mode['line_overrides'] = [
            {'scan': 'interlaced', 'field': 'odd', 'line': 10, 'clocks': 3409},
            {'scan': 'interlaced', 'field': 'odd', 'line': 13, 'clocks': 3415},
        ]
        mode['field_clocks']['interlaced']['odd'] -= 1
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'psx-raster.cpp'
            executable = Path(temp) / 'psx-raster'
            source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + r'''
#include <stdexcept>
int main() {
    for (int mode : {5, 6}) {
        int widths[] = {200, 256, 319, 320, 367, 368, 511, 512, 639, 640, 700};
        int nominal[] = {256, 256, 256, 320, 320, 368, 368, 512, 512, 640, 640};
        int factors[] = {10, 10, 10, 8, 8, 7, 7, 5, 5, 4, 4};
        for (int i=0; i<11; ++i) {
            if (timing_profile_nominal_width(mode, widths[i], 0) != nominal[i] ||
                timing_profile_clock_factor(mode, widths[i]) != factors[i])
                throw std::runtime_error("PSX horizontal mode inference mismatch");
            float first = timing_profile_active_left(mode, mode == 5 ? 3412 : 3405, widths[i], factors[i], 0);
            float second = timing_profile_active_left(mode, mode == 5 ? 3413 : 3405, widths[i], factors[i], 0);
            if (first != second)
                throw std::runtime_error("PSX active placement changes with line length");
        }
        if (timing_profile_vertical_sync_lines(mode, 0) != 1 ||
            timing_profile_horizontal_sync_cycles(mode, 0) != 100 ||
            timing_profile_active_top(mode, mode == 5 ? 240 : 288, 0) != 12)
            throw std::runtime_error("PSX sync or picture origin mismatch");
    }
    float picture_start = timing_profile_active_left(5, 3412, 640, 4, 0);
    if (picture_start != 752 || timing_profile_active_left(5, 3412.5f, 640, 4, 0) != 752 ||
        3412 - (picture_start + 640*4) != 100 ||
        3413 - (picture_start + 640*4) != 101)
        throw std::runtime_error("PSX picture or front porch timing mismatch");
    for (int mode : {5, 6}) for (int interlaced : {0, 1})
    for (int frame : {0, 1}) for (int reverse : {0, 1})
    for (int width : {2047, 3405, 3413, 4096}) {
        int odd = (frame + reverse + (mode == 6)) % 2;
        int height = interlaced ? (mode == 5 ? 480 : 576) : (mode == 5 ? 240 : 288);
        int lines = mode == 5 ? (interlaced && odd ? 262 : 263)
                              : (interlaced ? (odd ? 312 : 313) : 314);
        int scale = mode == 5 ? 3413 : 3405;
        auto boundary = [=](int line) {
            long long clocks = mode == 5 ? (line / 2) * 6825LL + (line % 2) * 3412LL
                                         : line * 3405LL;
            if (mode == 5 && interlaced && odd) {
                if (line >= 10) clocks -= 4;
                if (line >= 13) clocks += 3;
            }
            return int((clocks * width + scale - 1) / scale);
        };
        int length = boundary(lines);
        if (timing_profile_storage_length(mode, height, frame, reverse, width, width * lines) != length)
            throw std::runtime_error("PSX field length mismatch");
        for (int line = 0; line < lines; ++line) {
            int start = boundary(line), end = boundary(line + 1);
            vec2 range = timing_profile_line_range(mode, height, frame, reverse, line, width);
            if (range.x != start || range.y != end - start)
                throw std::runtime_error("PSX line range mismatch");
            for (int index : {start, end - 1}) {
                vec2 pos = timing_profile_raster_position(mode, height, frame, reverse, index, width);
                if (pos.x != index - start || pos.y != line)
                    throw std::runtime_error("PSX line boundary mismatch");
            }
        }
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_selected_raster_mapping_matches_existing_boundaries(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][1]['modes'][0]
        mode['line_overrides'] = [
            {'scan': 'interlaced', 'field': 'odd', 'line': 10, 'clocks': 3409},
            {'scan': 'interlaced', 'field': 'odd', 'line': 13, 'clocks': 3415},
        ]
        mode['field_clocks']['interlaced']['odd'] -= 1
        mapping = (ROOT / 'shaders' / 'include' / 'raster-mapping.inc').read_text(encoding='utf-8')
        mapping = re.sub(r'(?<=\d)lf\b', '', mapping)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'selected-raster.cpp'
            executable = Path(temp) / 'selected-raster'
            source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + mapping + r'''
#include <stdexcept>
int main() {
    const double clocks[] = {1, 21477270, 21281370, 21453666, 21492337.5, 53693175, 53203425};
    for (int mode : {0, 1, 2, 3, 5, 6}) for (int interlaced : {0, 1})
    for (uint frame : {0u, 1u}) for (float reverse : {0.0f, 1.0f}) {
        float height = interlaced ? 576 : 240;
        float scale = mode == 5 ? 3413 : mode == 6 ? 3405 : 1364;
        float lines = mode == 0 ? 262 : timing_profile_v_freq(mode, height, frame, reverse, 262);
        vec4 pattern(0); ivec2 span(0, 0);
        timing_profile_raster_descriptor(mode, height, frame, reverse, pattern, span);
        double widths[] = {double(scale), 2047.125,
                           mode == 0 ? 1025.498 : double(scale) * 16000000.0 / clocks[mode],
                           mode == 0 ? 2050.996 : double(scale) * 32000000.0 / clocks[mode], 1.125};
        for (int rate = 0; rate < 5; ++rate) {
            double width = widths[rate];
            float length = timing_profile_storage_length(mode, height, frame, reverse, width, width * lines);
            for (int line = 0; line < int(ceil(lines)); ++line) {
                vec2 expected = timing_profile_line_range(mode, height, frame, reverse, line, width);
                vec2 actual = raster_line_range(pattern, span, line, width);
                if (actual.x != expected.x || actual.y != expected.y)
                    throw std::runtime_error("selected line range differs");
                if (mode > 0) {
                    bool odd = (frame + int(reverse) + (mode == 2 || mode == 6)) % 2;
                    auto boundary = [&](int n) {
                        long long c = mode == 5 ? (n / 2) * 6825LL + (n % 2) * 3412LL
                                                : n * static_cast<long long>(scale);
                        if ((mode == 1 || mode == 3) && !interlaced && odd && n >= 259) c -= 4;
                        if (mode == 2 && interlaced && odd && n >= 18) c += 4;
                        if (mode == 5 && interlaced && odd) {
                            if (n >= 10) c -= 4;
                            if (n >= 13) c += 3;
                        }
                        long long numerator = rate == 0 ? 1 : rate == 1 ? 16377
                                                     : rate == 2 ? 16000000 : rate == 3 ? 32000000 : 9;
                        long long denominator = rate == 0 ? 1 : (rate == 1 || rate == 4) ? 8 * static_cast<long long>(scale)
                                                                                       : static_cast<long long>(clocks[mode]);
                        return (c * numerator + denominator - 1) / denominator;
                    };
                    long long start = boundary(line), end = boundary(line + 1);
                    if (actual.x != start || actual.y != end - start)
                        throw std::runtime_error("selected line range differs from rational reference");
                }
                for (float index : {expected.x - 1, expected.x, expected.x + expected.y - 1,
                                    expected.x + expected.y}) {
                    if (index < 0 || index >= length) continue;
                    vec2 reference = timing_profile_raster_position(mode, height, frame, reverse, index, width);
                    vec2 position = raster_position(pattern, span, index, width);
                    if (position.x != reference.x || position.y != reference.y)
                        throw std::runtime_error("selected sample position differs");
                }
            }
        }
    }
    vec4 pattern(0); ivec2 span(0, 0);
    timing_profile_raster_descriptor(-1, 240, 0, 0, pattern, span);
    vec2 invalid = raster_position(pattern, span, 0, 1364);
    if (!std::isnan(invalid.x) || !std::isnan(invalid.y))
        throw std::runtime_error("invalid profile did not propagate");
    timing_profile_raster_descriptor(5, 480, 1, 0, pattern, span);
    pattern.w = 262.5f;
    vec2 partial = raster_line_range(pattern, span, 262, 3413);
    vec2 position = raster_position(pattern, span, partial.x, 3413);
    if (position.x != 0 || position.y != 262)
        throw std::runtime_error("fractional field mapping differs");
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


    def test_multiple_line_overrides_accumulate_at_resampled_rate(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][0]['modes'][0]
        mode['line_overrides'].append({'scan': 'progressive', 'field': 'odd', 'line': 260, 'clocks': 1367})
        mode['field_clocks']['progressive']['odd'] += 3
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'multiple-lines.cpp'
            executable = Path(temp) / 'multiple-lines'
            source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + r'''
#include <stdexcept>
int main() {
    float width = 2047;
    vec2 first = timing_profile_line_range(1, 239, 1, 0, 258, width);
    vec2 second = timing_profile_line_range(1, 239, 1, 0, 259, width);
    vec2 third = timing_profile_line_range(1, 239, 1, 0, 260, width);
    if (first.x != 258*width || first.y != width-6 ||
        second.x != 259*width-6 || second.y != width+5 ||
        third.x != 260*width-1 || third.y != width)
        throw std::runtime_error("multiple line adjustments are not cumulative");
    vec2 at_second = timing_profile_raster_position(1, 239, 1, 0, second.x, width);
    vec2 at_third = timing_profile_raster_position(1, 239, 1, 0, third.x, width);
    if (at_second.x != 0 || at_second.y != 259 || at_third.x != 0 || at_third.y != 260 ||
        timing_profile_storage_length(1, 239, 1, 0, width, 262*width) != 262*width-1)
        throw std::runtime_error("multiple line positions or field length are incorrect");
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_presentation_capacity_includes_exceptional_lines(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'presentation.cpp'
            executable = Path(temp) / 'presentation'
            source.write_text(CPP_HEADER + cpp_shader_source() + r'''
#include <stdexcept>
int main() {
    auto fits = [](int mode, float height, uint frame, float width, float lines, float x, float y) {
        return timing_profile_presentation_fits(mode, height, frame, 0, width,
                                                mode == 5 ? 3413 : 1364, lines, vec2{x,y});
    };
    if (!fits(2, 478, 0, 1364, 312, 1368, 312) ||
        fits(2, 478, 0, 1364, 312, 1367, 312) ||
        fits(2, 478, 0, 1364, 312, 1368, 311) ||
        !fits(1, 239, 1, 1364, 262, 1364, 262) ||
        !fits(5, 480, 1, 3413, 262, 3413, 262) ||
        fits(0, 224, 0, 1025.5, 262, 1025, 512) ||
        !fits(0, 224, 0, 1025.5, 262, 1026, 512) ||
        fits(-1, 224, 0, 1024, 262, 2048, 512))
        throw std::runtime_error("presentation capacity check mismatch");
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_presentation_capacity_matches_all_line_ranges(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'presentation-all-lines.cpp'
            executable = Path(temp) / 'presentation-all-lines'
            source.write_text(CPP_HEADER + cpp_shader_source() + r'''
#include <stdexcept>
int main() {
    for (int mode : {0, 1, 2, 3, 5, 6}) for (int interlaced : {0, 1})
    for (uint frame : {0u, 1u}) for (int reverse : {0, 1}) {
        float height = interlaced ? 576 : 240;
        float base = mode == 5 ? 3413 : mode == 6 ? 3405 : 1364;
        float lines = mode == 0 ? 262 : timing_profile_v_freq(mode, height, frame, reverse, 262);
        for (double width : {double(base), 1025.498, 2047.125}) {
            double maximum = 0;
            for (int line = 0; line < int(ceil(lines)); ++line) {
                vec2 range = timing_profile_line_range(mode, height, frame, reverse, line, base);
                maximum = std::max(maximum, double(range.y) * width / double(base));
            }
            float required = float(ceil(maximum));
            for (float capacity : {required-1, required, required+1}) {
                bool actual = timing_profile_presentation_fits(mode, height, frame, reverse,
                    width, base, lines, vec2{capacity, ceil(lines)});
                if (actual != (capacity >= required))
                    throw std::runtime_error("presentation capacity differs from line scan");
            }
        }
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_presentation_capacity_accounts_for_all_overridden_long_lines(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][1]['modes'][0]
        mode['line_overrides'] = [
            {'scan': 'interlaced', 'field': 'odd', 'line': line, 'clocks': 3410}
            for line in range(2, 263, 2)
        ]
        mode['field_clocks']['interlaced']['odd'] -= 3 * len(mode['line_overrides'])
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'presentation-overrides.cpp'
            executable = Path(temp) / 'presentation-overrides'
            source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + r'''
#include <stdexcept>
int main() {
    if (!timing_profile_presentation_fits(5, 480, 1, 0, 3413, 3413, 262, vec2{3412,262}) ||
        timing_profile_presentation_fits(5, 480, 1, 0, 3413, 3413, 262, vec2{3411,262}) ||
        !timing_profile_presentation_fits(2, 478, 0, 0, 1364, 1364, 10, vec2{1364,10}))
        throw std::runtime_error("incorrect maximum or partial-field fallback");
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


    def test_fixed_rates_follow_exact_profile_clocks(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
        functions = '\n'.join(shader_function(contract, signature) for signature in (
            'double contract_working_frame_width(', 'double contract_output_frame_width(',
            'float contract_working_sample_rate(', 'float contract_output_sample_rate(',
        ))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                           lambda m: m.group(1) + ('' if m.group(2) else 'f'), functions)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'fixed-rates.cpp'
            executable = Path(temp) / 'fixed-rates'
            source.write_text(CPP_HEADER + cpp_shader_source() + functions + r'''
#include <stdexcept>
int main() {
    const double clocks[] = {0, 21477270, 21281370, 21453666, 21492337.5, 53693175, 53203425};
    for (int mode = 1; mode <= 6; ++mode) {
        float base = contract_frame_width(mode);
        if (contract_working_sample_rate(mode, 32) != 32000000 ||
            contract_output_sample_rate(mode, 32, 16) != 16000000)
            throw std::runtime_error("sample rate changed");
        for (int rate : {16, 32}) {
            double width = rate == 32
                ? contract_working_frame_width(mode, 32)
                : contract_output_frame_width(mode, 32, 16);
            if (mode == 2 && rate == 16 &&
                (!timing_profile_presentation_fits(mode, 478, 0, 0, width, 1364, 312, vec2{1029,512}) ||
                  timing_profile_presentation_fits(mode, 478, 0, 0, width, 1364, 312, vec2{1028,512})))
                throw std::runtime_error("PAL extended line requires 1029 presentation pixels");
            for (int line = 0; line < 260; ++line) {
                double line_clock = mode == 5 ? (line / 2) * 6825.0 + (line % 2) * 3412.0
                                               : line * double(base);
                double expected = std::ceil(line_clock * (rate * 1000000.0) / clocks[mode]);
                vec2 range = timing_profile_line_range(mode, 239, 0, 0, line, width);
                if (range.x != expected) {
                    std::cerr << "mode " << mode << " rate " << rate << " line " << line
                              << " got " << range.x << " expected " << expected << '\n';
                    throw std::runtime_error("incorrect physical sample boundary");
                }
            }
        }
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


class ExplicitFieldTimingTests(unittest.TestCase):
    def test_shader_rejects_invalid_profile_clock_ratios(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'invalid-ratio.cpp'
            executable = Path(temp) / 'invalid-ratio'
            source.write_text(CPP_HEADER + cpp_shader_source() + r'''
int main() {
    double numerator, denominator;
    while (std::cin >> numerator >> denominator) {
        float phase = timing_initial_subcarrier_phase_frac(
            1, false, 0, false, dvec2(numerator, denominator), 0,
            dvec4(357368, 357364, 358732, 357368), dvec4(1), 0, 357954500000.0, vec3(-1));
        std::cout << std::setprecision(17) << phase << '\n';
    }
}
''', encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            ratios = ((7, 3), (0, 1), (1, 0), (-1, 1), (1.5, 1),
                      (1, 1.5), (2**24 + 1, 65537), (1, 2**24 + 1), (501, 1))
            result = subprocess.run(
                [str(executable)], input=''.join(f'{a} {b}\n' for a, b in ratios),
                text=True, capture_output=True, check=True,
            )
            phases = [float(value) for value in result.stdout.split()]
            self.assertEqual(len(phases), len(ratios))
            self.assertLessEqual(phase_distance(phases[0], float((357368 * Fraction(3, 7)) % 1)), 1 / 360)
            for ratio, phase in zip(ratios[1:], phases[1:]):
                with self.subTest(ratio=ratio):
                    self.assertTrue(math.isnan(phase))

    def test_nonterminating_clock_ratio_with_fractional_fields(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][0]['modes'][0]
        mode['line_overrides'] = []
        mode['field_clocks']['progressive'] = {'even': [1072105, 3], 'odd': [1072097, 3]}
        mode['field_clocks']['interlaced'] = {'even': [1074151, 3], 'odd': [1790251, 5]}
        with tempfile.TemporaryDirectory() as temp:
            for multiplier in ((7, 3), (2**24, 65537), (1, 2**24)):
                mode['pixel_clock_multiplier'] = list(multiplier)
                source = Path(temp) / 'rational.cpp'
                executable = Path(temp) / 'rational'
                source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + CPP_MAIN, encoding='utf-8')
                subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
                for interlaced, size in ((False, (256, 224)), (True, (256, 478))):
                    clocks = mode['field_clocks']['interlaced' if interlaced else 'progressive']
                    even, odd = (Fraction(*clocks[key]) for key in ('even', 'odd'))
                    for reverse in (False, True):
                        values = contract_timings.SfcContractTimingTests.run_case(
                            'ntsc', size, reverse=reverse, fps=60, executable=executable,
                            parameters=contract_timings.load_timing_parameters('sfc'))
                        clock = 3_579_545 * Fraction(*multiplier)
                        self.assertAlmostEqual(values[1], float(clock), delta=max(2, float(clock) * 1e-6))
                        first = odd if reverse else even
                        for index, field in enumerate(FIELD_COUNTS):
                            with self.subTest(multiplier=multiplier, interlaced=interlaced,
                                              reverse=reverse, field=field):
                                elapsed = (field // 2) * (even + odd) + (field % 2) * first
                                expected = float((elapsed / Fraction(*multiplier)) % 1)
                                self.assertLessEqual(phase_distance(values[9 + 2 * index], expected), 1 / 360)

    def test_field_clocks_and_order_are_independent_of_raster(self):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode = data['profiles'][0]['modes'][0]
        mode['line_overrides'] = []
        mode['first_field'] = 'odd'
        mode['field_lines']['progressive'] = {'even': 270, 'odd': 270}
        mode['field_lines']['interlaced'] = {'even': 262.5, 'odd': 262.5}
        mode['field_clocks']['progressive'] = {'even': [1072105, 3], 'odd': [1072097, 3]}

        with tempfile.TemporaryDirectory() as temp:
            for interlaced_clocks in (
                {'even': 358050, 'odd': 358050},
                {'even': [1074151, 3], 'odd': [1790251, 5]},
            ):
                mode['field_clocks']['interlaced'] = interlaced_clocks
                source = Path(temp) / 'explicit.cpp'
                executable = Path(temp) / 'explicit'
                source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + CPP_MAIN, encoding='utf-8')
                subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
                for interlaced, size in ((False, (256, 224)), (True, (256, 478))):
                    clocks = mode['field_clocks']['interlaced' if interlaced else 'progressive']
                    even, odd = (Fraction(*clocks[key]) if isinstance(clocks[key], list)
                                 else Fraction(clocks[key]) for key in ('even', 'odd'))
                    for reverse in (False, True):
                        values = contract_timings.SfcContractTimingTests.run_case(
                            'ntsc', size, reverse=reverse, fps=60, executable=executable,
                            parameters=contract_timings.load_timing_parameters('sfc'))
                        self.assertEqual(values[6], 262.5 if interlaced else 270)
                        self.assertEqual(values[8], float(interlaced))
                        first = even if reverse else odd
                        for index, field in enumerate(FIELD_COUNTS):
                            with self.subTest(clocks=clocks, reverse=reverse, field=field):
                                elapsed = (field // 2) * (even + odd) + (field % 2) * first
                                expected = float((elapsed * Fraction(1, 6)) % 1)
                                self.assertLessEqual(phase_distance(values[9 + 2 * index], expected), 1 / 360)
                                self.assertEqual(values[10 + 2 * index], (field + 1 + reverse) % 2)






if __name__ == '__main__':
    unittest.main()
