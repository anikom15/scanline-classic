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
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from scripts.generate_timing_profiles import generate_source
from shader_test_support import shader_function
from timing.test_contract_timings import CPP_HEADER, ROOT, cpp_shader_source, phase_distance


FIELDS = (0, 1, 2, 3, 7, 100, 10_000, 16_777_216, 16_777_217, 4_294_967_295)

HARNESS = r'''
int main() {
    char kind;
    float profile, w, h, fps, r525, r625, explicit_mode, reverse;
    uint field;
    std::cout << std::setprecision(17);
    while (std::cin >> kind >> profile >> w >> h >> fps >> r525 >> r625 >> explicit_mode >> field >> reverse) {
        if (kind == 'I') {
            int mode = int(profile);
            std::cout << contract_working_sample_rate(mode, 32) << ' '
                      << contract_output_sample_rate(mode, 32, 16) << ' '
                      << contract_working_frame_width(mode, 32) << ' '
                      << contract_output_frame_width(mode, 32, 16) << '\n';
            continue;
        }
        vec2 size(w, h);
        int mode = timing_profile_select(profile, size, fps, r525, r625, explicit_mode);
        if (kind == 'S') {
            std::cout << mode << '\n';
            continue;
        }
        float v_mode = timing_profile_v_mode(mode, h, 0);
        float vertical = timing_profile_v_freq(mode, h, field, reverse, 59.94);
        if (kind == 'H') {
            float factor = timing_profile_clock_factor(mode, w);
            float frame_width = contract_frame_width(mode);
            float source_height = v_mode > 5.5 ? h * 0.5f : h;
            std::cout << timing_profile_nominal_width(mode, w, w) << ' ' << factor << ' '
                      << timing_profile_active_top(mode, source_height, -1) << ' '
                      << timing_profile_active_left(mode, frame_width, w, factor, -1) << '\n';
        } else if (kind == 'T') {
            float offset, receiver_override;
            std::cin >> offset >> receiver_override;
            float phase = timing_profile_initial_phase(mode, 0) + offset;
            float height = contract_frame_height(mode, h, field, reverse);
            float full = contract_full_frame_height(mode, h, field, reverse);
            std::cout << mode << ' '
                      << contract_subcarrier_freq_hz(mode) << ' '
                      << contract_pixel_clock(mode) << ' '
                      << contract_h_frequency(mode) << ' '
                      << contract_frame_width(mode) << ' '
                      << height << ' ' << full << ' '
                      << contract_is_interlaced(mode, h) << ' '
                      << contract_field_parity(mode, field, reverse) << ' '
                      << contract_initial_subcarrier_phase_frac(
                             mode, h, field, reverse, phase,
                             receiver_override > 0.5 ? vec3(3, 575611, 0) : vec3(-1)) << ' '
                      << timing_profile_vertical_sync_lines(mode, -1) << ' '
                      << timing_profile_horizontal_sync_cycles(mode, -1) << ' '
                      << timing_profile_top_blank_lines(mode, -1) << ' '
                      << contract_fs_original(mode) << ' '
                      << contract_clocks_per_line(mode) << ' '
                      << contract_working_sample_rate(mode, 32) << ' '
                      << contract_output_sample_rate(mode, 32, 16) << ' '
                      << contract_working_frame_width(mode, 32) << ' '
                      << contract_output_frame_width(mode, 32, 16) << '\n';
        } else if (kind == 'Q') {
            std::cout << contract_working_sample_rate(mode, 0) << ' '
                      << contract_output_sample_rate(mode, 0, 0) << ' '
                      << contract_output_sample_rate(mode, 32, 0) << ' '
                      << contract_output_frame_width(mode, 0, 0) << ' '
                      << contract_output_sample_rate(mode, 0, 25.175) << ' '
                      << contract_output_frame_width(mode, 0, 25.175) << '\n';
        } else if (kind == 'P') {
            double width;
            float x, y;
            std::cin >> width >> x >> y;
            std::cout << timing_profile_presentation_fits(mode, h, field, reverse, width,
                                                          contract_frame_width(mode),
                                                          vertical, vec2(x, y)) << '\n';
        } else if (kind == 'R') {
            double width;
            float line, sample;
            std::cin >> width >> line >> sample;
            vec2 range = timing_profile_line_range(mode, h, field, reverse, line, width);
            vec2 pos = timing_profile_raster_position(mode, h, field, reverse, sample, width);
            vec4 pattern(0); ivec2 span(0, 0);
            timing_profile_raster_descriptor(mode, h, field, reverse, pattern, span);
            vec2 selected = raster_line_range(pattern, span, line, width);
            vec2 selected_pos = raster_position(pattern, span, sample, width);
            std::cout << timing_profile_storage_length(mode, h, field, reverse, width, 0) << ' '
                      << range.x << ' ' << range.y << ' ' << pos.x << ' ' << pos.y << ' '
                      << selected.x << ' ' << selected.y << ' '
                      << selected_pos.x << ' ' << selected_pos.y << '\n';
        }
    }
}
'''


def fraction(value):
    return Fraction(*value) if isinstance(value, list) else Fraction(str(value))


def f32(value):
    return struct.unpack('f', struct.pack('f', value))[0]


def auto_mode(profile, width, height, fps, region_525, region_625):
    values = {'width': f32(width), 'height': f32(height), 'fps': f32(fps)}
    values['area'] = f32(values['width'] * values['height'])
    selected = profile['default']
    for rule in sorted(profile['rules'], key=lambda item: item['priority']):
        if all((values[key[4:]] >= f32(value) if key.startswith('min_')
                else values[key[4:]] <= f32(value))
               for key, value in rule.items() if key.startswith(('min_', 'max_'))):
            selected = rule['mode']
            break
    for remap in profile['remaps']:
        region = region_525 if remap['region_select'] == '525' else region_625
        applicable = values['fps'] > 55 if remap['region_select'] == '525' else values['fps'] <= 55
        if applicable and max(region - 1, 0) == remap['value'] and selected == remap['from']:
            selected = remap['to']
    return selected


def clock_boundary(mode, scan, parity, line):
    pair = mode.get('line_clocks')
    if pair:
        pairs = line // 2
        clocks = pairs * (pair['odd'] + pair['even']) + (line - 2 * pairs) * pair['odd']
    else:
        clocks = line * mode['clocks_per_line']
    for override in mode.get('line_overrides', []):
        if override['scan'] == scan and override['field'] == parity and override['line'] <= line:
            original = pair['odd' if override['line'] % 2 else 'even'] if pair else mode['clocks_per_line']
            clocks += override['clocks'] - original
    return clocks


class TimingCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = shutil.which('g++')
        if cls.compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        cls.data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.executable = cls.compile_catalog(cls.data, 'catalog')

    @classmethod
    def compile_catalog(cls, data, name):
        source = Path(cls.temp.name) / f'{name}.cpp'
        executable = Path(cls.temp.name) / name
        mapping = (ROOT / 'shaders' / 'include' / 'raster-mapping.inc').read_text(encoding='utf-8')
        mapping = re.sub(r'(?<=\d)lf\b', '', mapping)
        contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
        functions = '\n'.join(shader_function(contract, signature) for signature in (
            'double contract_working_frame_width(', 'double contract_output_frame_width(',
            'float contract_working_sample_rate(', 'float contract_output_sample_rate('))
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                           lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions)
        source.write_text(CPP_HEADER + cpp_shader_source(generate_source(data)) + functions + mapping + HARNESS,
                          encoding='utf-8')
        subprocess.run([cls.compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
        return executable

    def run_cases(self, cases, executable=None):
        result = subprocess.run([str(executable or self.executable)], input=''.join(cases),
                                capture_output=True, text=True, check=True)
        rows = [tuple(map(float, line.split())) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(cases))
        return rows

    def test_auto_selection_follows_catalog_rules_and_remaps(self):
        cases, expected = [], []
        base = 1
        for profile in self.data['profiles']:
            indices = {mode['name']: base + i for i, mode in enumerate(profile['modes'])}
            sizes = {tuple(output['size']) for output in profile['output_modes']}
            for rule in profile['rules']:
                for key, value in rule.items():
                    if key.endswith('_width'):
                        sizes.update((max(1, value + delta), 224) for delta in (-1, 0, 1))
                    if key.endswith('_height'):
                        sizes.update((320, max(1, value + delta)) for delta in (-1, 0, 1))
            rates = {49.8, 50, 50.01, 59.94, 60, 60.1}
            for rule in profile['rules']:
                for key, value in rule.items():
                    if key.endswith('_fps'):
                        rates.update((f32(value), f32(value) - 0.01, f32(value) + 0.01))
            regions = {(0, 0)}
            for remap in profile['remaps']:
                override = remap['value'] + 1
                regions.add((override, 0) if remap['region_select'] == '525' else (0, override))
            for width, height in sorted(sizes):
                for fps in sorted(rates):
                    for r525, r625 in sorted(regions):
                        cases.append(f'S {profile["id"]} {width} {height} {fps} {r525} {r625} 0 0 0\n')
                        expected.append((profile['name'], width, height, fps, r525, r625,
                                         indices[auto_mode(profile, width, height, fps, r525, r625)]))
            base += len(profile['modes'])
        for row, case in zip(self.run_cases(cases), expected):
            with self.subTest(case=case[:-1]):
                self.assertEqual(row, (case[-1],))

    def check_contract(self, data, executable):
        cases, expected = [], []
        base = 1
        for profile in data['profiles']:
            for local_index, mode in enumerate(profile['modes'], 1):
                outputs = [output for output in profile['output_modes'] if mode['name'] in output['timing_modes']]
                self.assertTrue(outputs, f'{profile["name"]}/{mode["name"]} has no output mode')
                threshold = mode['raster'].get('interlace_height_threshold')
                if threshold is not None and 'interlaced' in mode['field_lines']:
                    width = outputs[0]['size'][0]
                    outputs += [{'size': [width, height], 'interlaced': height > threshold}
                                for height in (threshold - 1, threshold, threshold + 1)]
                for output in outputs:
                    width, height = output['size']
                    scan = 'interlaced' if output.get('interlaced', False) else 'progressive'
                    lines = mode['field_lines'][scan]
                    clocks = mode['field_clocks'][scan]
                    pixel_clock = (fraction(mode['pixel_clock_hz']) if 'pixel_clock_hz' in mode
                                   else fraction(mode['subcarrier_hz']) * fraction(mode['pixel_clock_multiplier']))
                    carrier = fraction(mode.get('subcarrier_hz', 0))
                    first_odd = mode['first_field'] == 'odd'
                    selections = [(60, 0, 0, local_index)]
                    regions = {(0, 0)}
                    for remap in profile['remaps']:
                        override = remap['value'] + 1
                        regions.add((override, 0) if remap['region_select'] == '525' else (0, override))
                    rates = {49.8, 50, 50.01, 59.94, 60, 60.1}
                    for rule in profile['rules']:
                        for key, value in rule.items():
                            if key.endswith('_fps'):
                                rates.update((f32(value) - 0.01, f32(value) + 0.01))
                    selections.extend((fps, r525, r625, 0) for fps in sorted(rates)
                                      for r525, r625 in sorted(regions)
                                      if auto_mode(profile, width, height, fps, r525, r625) == mode['name'])
                    for fps, r525, r625, selection in selections:
                        fields = FIELDS if selection else (0, 1, 16_777_217, 4_294_967_295)
                        offsets = (0, 90, 359) if selection else (0,)
                        for reverse in (0, 1):
                            for field in fields:
                                for offset in offsets:
                                    receiver_options = (0, 1) if selection and 'pixel_clock_hz' in mode else (0,)
                                    for receiver_override in receiver_options:
                                        parity = (field + first_odd + reverse) % 2
                                        first = 'odd' if first_odd != bool(reverse) else 'even'
                                        elapsed = ((field // 2) * (fraction(clocks['even']) + fraction(clocks['odd']))
                                                   + (field % 2) * fraction(clocks[first]))
                                        phase_carrier = Fraction(3575611) if receiver_override else carrier
                                        phase = float((elapsed * phase_carrier / pixel_clock
                                                       + fraction(mode['initial_phase_degrees'] + offset) / 360) % 1)
                                        cases.append(f'T {profile["id"]} {width} {height} {fps} {r525} {r625} '
                                                     f'{selection} {field} {reverse} {offset} {receiver_override}\n')
                                        pair = mode.get('line_clocks')
                                        average = (Fraction(pair['odd'] + pair['even'], 2)
                                                   if pair else mode['clocks_per_line'])
                                        raster = mode['raster']
                                        expected.append((
                                            (profile['name'], mode['name'], width, height, fps, r525, r625,
                                             selection, field, reverse, offset, receiver_override),
                                            (base + local_index - 1, float(carrier), float(pixel_clock),
                                             float(pixel_clock / average), mode['clocks_per_line'],
                                             lines['odd' if parity else 'even'],
                                             sum(lines.values()) if scan == 'interlaced'
                                             else lines['odd' if parity else 'even'],
                                             int(scan == 'interlaced'), parity, phase,
                                             raster['vertical_sync_lines'],
                                             raster['horizontal_sync_cycles'],
                                             raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
                                             float(pixel_clock), mode['clocks_per_line'], 32_000_000, 16_000_000,
                                             float(mode['clocks_per_line'] * 32_000_000 / pixel_clock),
                                             float(mode['clocks_per_line'] * 16_000_000 / pixel_clock))))
            base += len(profile['modes'])
        for actual, (case, wanted) in zip(self.run_cases(cases, executable), expected):
            with self.subTest(case=case):
                self.assertEqual(len(actual), len(wanted))
                for index, (got, value) in enumerate(zip(actual, wanted)):
                    if index == 9:
                        tolerance = 1e-5 if case[0] == 'sfc' else 1 / 360
                        self.assertLessEqual(phase_distance(got, value), tolerance)
                    elif index in (1, 2, 3, 13):
                        self.assertAlmostEqual(got, value, delta=max(0.01, abs(value) * 2e-6))
                    elif index in (17, 18):
                        self.assertAlmostEqual(got, value, delta=1e-6)
                    else:
                        self.assertEqual(got, value, f'property {index}')

    def test_contract_matches_every_catalog_mode_and_output(self):
        self.check_contract(self.data, self.executable)

    def test_profile_zero_contract_values_are_finite(self):
        cases = [
            f'T 0 256 {height} {fps} 0 0 0 {field} {reverse} 0 0\n'
            for height, fps in ((224, 60), (480, 60), (288, 50))
            for field in (0, 1, 4_294_967_295)
            for reverse in (0, 1)
        ]
        for row in self.run_cases(cases):
            self.assertTrue(all(math.isfinite(value) for value in row), row)
            self.assertGreater(row[2], 0)
            self.assertGreater(row[4], 0)
            self.assertGreater(row[5], 0)
            self.assertGreaterEqual(row[9], 0)
            self.assertLess(row[9], 1)

    def test_automatic_sample_rates_use_profile_clock(self):
        cases = []
        expected = []
        for profile in self.data['profiles']:
            for index, mode in enumerate(profile['modes'], 1):
                output = next(item for item in profile['output_modes'] if mode['name'] in item['timing_modes'])
                width, height = output['size']
                cases.append(f'Q {profile["id"]} {width} {height} 60 0 0 {index} 0 0\n')
                clock = (fraction(mode['pixel_clock_hz']) if 'pixel_clock_hz' in mode
                         else fraction(mode['subcarrier_hz']) * fraction(mode['pixel_clock_multiplier']))
                line_width = max(mode['line_clocks'].values()) if 'line_clocks' in mode else mode['clocks_per_line']
                expected.append((float(clock), line_width))
        for row, (clock, line_width) in zip(self.run_cases(cases), expected):
            self.assertAlmostEqual(row[0], clock, delta=max(0.01, clock * 2e-6))
            self.assertAlmostEqual(row[1], clock, delta=max(0.01, clock * 2e-6))
            self.assertEqual(row[2], 32_000_000)
            self.assertEqual(row[3], line_width)
            self.assertAlmostEqual(row[4], 25_175_000, delta=2)
            self.assertAlmostEqual(row[5], line_width * 25_175_000 / clock, delta=0.001)

    def test_invalid_modes_propagate_with_explicit_sample_rates(self):
        cases = [f'I {mode} 256 224 60 0 0 0 0 0\n' for mode in (-1, 999)]
        for row in self.run_cases(cases):
            self.assertTrue(all(math.isnan(value) for value in row), row)

    def test_valid_catalog_changes_reach_contract(self):
        data = copy.deepcopy(self.data)
        mode = data['profiles'][0]['modes'][0]
        mode['first_field'] = 'odd'
        mode['field_clocks']['progressive'] = {'even': [1072105, 3], 'odd': [1072097, 3]}
        mode['line_overrides'] = []
        mode['pixel_clock_multiplier'] = [7, 3]
        mode['raster']['vertical_back_porch_lines'] += 1
        self.check_contract(data, self.compile_catalog(data, 'mutated'))

    def test_progressive_mode_without_optional_metadata(self):
        profile = copy.deepcopy(self.data['profiles'][0])
        mode = profile['modes'][0]
        output = next(o for o in profile['output_modes']
                      if mode['name'] in o['timing_modes'] and not o.get('interlaced', False))
        mode.pop('standard')
        mode.pop('subcarrier_hz')
        mode.pop('pixel_clock_multiplier')
        mode['pixel_clock_hz'] = 21477270
        mode['raster'].pop('interlace_height_threshold', None)
        mode['field_lines'].pop('interlaced', None)
        mode['field_clocks'].pop('interlaced', None)
        mode['line_overrides'] = []
        output['timing_modes'] = [mode['name']]
        profile.update(modes=[mode], primary=mode['name'], default=mode['name'],
                       rules=[], remaps=[], output_modes=[output])
        data = {'profiles': [profile]}
        self.check_contract(data, self.compile_catalog(data, 'progressive'))

    def test_horizontal_geometry_follows_catalog(self):
        cases, expected = [], []
        for profile in self.data['profiles']:
            for index, mode in enumerate(profile['modes'], 1):
                raster = mode['raster']
                outputs = [o for o in profile['output_modes'] if mode['name'] in o['timing_modes']]
                widths = {o['size'][0] for o in outputs}
                for horizontal in raster.get('horizontal_modes', []):
                    widths.update(max(1, horizontal['width'] + delta) for delta in (-1, 0, 1))
                if widths:
                    widths.add(max(widths) * 2)
                for width in sorted(widths):
                    height = outputs[0]['size'][1]
                    source_height = height / 2 if outputs[0].get('interlaced', False) else height
                    choices = raster.get('horizontal_modes', [])
                    if choices:
                        if raster.get('horizontal_modes_fit', False):
                            choice = next((o for o in choices if width <= o['width']), choices[-1])
                        else:
                            choice = next((o for o in reversed(choices) if width >= o['width']), choices[0])
                        nominal, factor = choice['width'], choice['clock_factor']
                    else:
                        pair = mode.get('line_clocks')
                        line = sum(pair.values()) / 2 if pair else mode['clocks_per_line']
                        minimum_line = min(pair.values()) if pair else mode['clocks_per_line']
                        available = (minimum_line - raster['horizontal_sync_cycles']
                                     - raster['horizontal_back_porch_cycles'])
                        nominal = width
                        factor = max(1, min(math.floor(line * 0.828 / max(width, 1) + 0.5),
                                            math.floor(available / max(width, 1))))
                    top = (raster['vertical_sync_lines'] + raster['vertical_back_porch_lines']
                           + math.floor((raster['active_field_lines'] - source_height) / 2)
                           if 'active_field_lines' in raster else -1)
                    if 'horizontal_front_porch_cycles' in raster:
                        line_width = mode.get('line_clocks', {}).get('odd', mode['clocks_per_line'])
                        centered = nominal + (width - nominal) / 2 if width <= nominal else nominal
                        left = line_width - raster['horizontal_front_porch_cycles'] - centered * factor
                    else:
                        left = -1
                    cases.append(f'H {profile["id"]} {width} {height} 60 0 0 {index} 0 0\n')
                    expected.append(((profile['name'], mode['name'], width), (nominal, factor, top, left)))
        for actual, (case, wanted) in zip(self.run_cases(cases), expected):
            with self.subTest(case=case):
                self.assertEqual(actual, wanted)

    def test_sfc_and_generic_clock_factors_fit_active_raster(self):
        cases, expected = [], []
        for profile in self.data['profiles']:
            if profile['name'] not in ('sfc', 'canonical'):
                continue
            widths = (254, 256, 508, 512) if profile['name'] == 'sfc' else (256, 320, 640, 720)
            for index, mode in enumerate(profile['modes'], 1):
                raster = mode['raster']
                available = (mode['clocks_per_line'] - raster['horizontal_sync_cycles']
                             - raster['horizontal_back_porch_cycles'])
                for width in widths:
                    cases.append(f'H {profile["id"]} {width} 224 60 0 0 {index} 0 0\n')
                    expected.append((profile['name'], mode['name'], width, available))
        for actual, (profile, mode, width, available) in zip(self.run_cases(cases), expected):
            with self.subTest(profile=profile, mode=mode, width=width):
                factor = actual[1]
                self.assertGreaterEqual(factor, 1)
                self.assertLessEqual(width * factor, available)
                if profile == 'sfc':
                    self.assertEqual(factor, 4 if width <= 256 else 2)

    def test_raster_boundaries_follow_catalog(self):
        cases, expected = [], []
        for profile in self.data['profiles']:
            for local_index, mode in enumerate(profile['modes'], 1):
                for scan in mode['field_lines']:
                    output = next((o for o in profile['output_modes']
                                   if mode['name'] in o['timing_modes']
                                   and bool(o.get('interlaced', False)) == (scan == 'interlaced')), None)
                    if output is None:
                        threshold = mode['raster']['interlace_height_threshold']
                        source = next(o for o in profile['output_modes'] if mode['name'] in o['timing_modes'])
                        output = {'size': [source['size'][0], threshold + 1]}
                    width, height = output['size']
                    for field in (0, 1):
                        parity = 'odd' if (field + (mode['first_field'] == 'odd')) % 2 else 'even'
                        count = fraction(mode['field_lines'][scan][parity])
                        for sample_width in (Fraction(mode['clocks_per_line']), Fraction(16377, 8),
                                             Fraction.from_float(f32(1025.498))):
                            scale = mode['clocks_per_line']
                            boundary = lambda n: math.ceil(clock_boundary(mode, scan, parity, n) * sample_width / scale)
                            length = boundary(count)
                            for line in range(math.ceil(count)):
                                start, end = boundary(line), boundary(line + 1)
                                for sample in {start, min(end, length) - 1}:
                                    if sample < start or sample >= length:
                                        continue
                                    cases.append(f'R {profile["id"]} {width} {height} 60 0 0 {local_index} '
                                                 f'{field} 0 {float(sample_width)} {line} {sample}\n')
                                    expected.append(((profile['name'], mode['name'], scan, parity, sample_width, line,
                                                      sample),
                                                     (length, start, end - start, sample - start, line,
                                                      start, end - start, sample - start, line)))
        for actual, (case, wanted) in zip(self.run_cases(cases), expected):
            with self.subTest(case=case):
                self.assertEqual(actual, wanted)

    def test_presentation_capacity_follows_catalog(self):
        cases, expected = [], []
        for profile in self.data['profiles']:
            for index, mode in enumerate(profile['modes'], 1):
                for scan, fields in mode['field_lines'].items():
                    output = next((o for o in profile['output_modes'] if mode['name'] in o['timing_modes']
                                   and bool(o.get('interlaced', False)) == (scan == 'interlaced')), None)
                    if output is None:
                        source = next(o for o in profile['output_modes'] if mode['name'] in o['timing_modes'])
                        output = {'size': [source['size'][0], mode['raster']['interlace_height_threshold'] + 1]}
                    width, height = output['size']
                    for field in (0, 1):
                        parity = 'odd' if (field + (mode['first_field'] == 'odd')) % 2 else 'even'
                        count = fields[parity]
                        maximum = max(clock_boundary(mode, scan, parity, line + 1)
                                      - clock_boundary(mode, scan, parity, line)
                                      for line in range(math.ceil(count)))
                        for sample_width in (Fraction(mode['clocks_per_line']), Fraction(16377, 8)):
                            required = math.ceil(maximum * sample_width / mode['clocks_per_line'])
                            for x, y in ((required - 1, math.ceil(count)), (required, math.ceil(count)),
                                         (required + 1, math.ceil(count)), (required, math.ceil(count) - 1)):
                                cases.append(f'P {profile["id"]} {width} {height} 60 0 0 {index} {field} 0 '
                                             f'{float(sample_width)} {x} {y}\n')
                                expected.append(((profile['name'], mode['name'], scan, parity, sample_width, x, y),
                                                 (int(x >= required and y >= math.ceil(count)),)))
        for actual, (case, wanted) in zip(self.run_cases(cases), expected):
            with self.subTest(case=case):
                self.assertEqual(actual, wanted)


if __name__ == '__main__':
    unittest.main()
