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

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from shader_test_support import ROOT, shader_function
from timing.test_contract_timings import CPP_HEADER, cpp_shader_source, phase_distance
from timing.test_timing_catalog import clock_boundary, fraction


HARNESS = r'''
int main() {
    float width, height, fps, reverse, line, x, offset;
    int selection;
    uint field;
    std::cout << std::setprecision(17);
    while (std::cin >> width >> height >> fps >> selection >> field >> reverse >> line >> x >> offset) {
        vec2 size(width, height);
        int mode = timing_profile_select(1, size, fps, 0, 0, selection);
        FamicomRaster state = famicom_raster_state(mode, size, vec2(2048), vec2(2048), field, reverse);
        vec2 range = raster_line_range(state.pattern, state.exceptions, line, state.frame_width);
        float sample = range.x + x;
        vec2 raster = raster_position(state.pattern, state.exceptions, sample, state.frame_width);
        dvec2 ratio = timing_profile_pixel_ratio(mode);
        float initial = contract_initial_subcarrier_phase_frac(
            mode, height, field, reverse, offset + timing_profile_initial_phase(mode, 0), vec3(-1));
        float pal = timing_profile_pal(mode, 0);
        float phase = famicom_phase_cycles(sample, ratio.y / ratio.x, initial, raster.y, pal);
        bool active = famicom_raster_active(raster, width, state.frame_width, state.clock_factor,
                                           state.active_placement, mode, state.pattern, state.exceptions);
        std::cout << state.texture_fits << ' ' << state.clock_factor << ' ' << sample << ' '
                  << raster.x << ' ' << raster.y << ' ' << active << ' ' << phase << '\n';
    }
}
'''


class FamicomTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('g++')
        if compiler is None:
            raise RuntimeError('g++ is required for the timing contract suite')
        cls.catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
        storage = (ROOT / 'shaders' / 'include' / 'contract-storage.inc').read_text(encoding='utf-8')
        mapping = (ROOT / 'shaders' / 'include' / 'raster-mapping.inc').read_text(encoding='utf-8')
        famicom = (ROOT / 'shaders' / 'include' / 'famicom-raster.inc').read_text(encoding='utf-8')
        waveform = (ROOT / 'shaders' / 'famicom-special.slang').read_text(encoding='utf-8')
        raster_struct = re.search(r'struct FamicomRaster\s*\{[^}]+\};', famicom)
        if raster_struct is None:
            raise ValueError('Famicom raster state not found')
        functions = '\n'.join(shader_function(contract, signature) for signature in (
            'float contract_data_length(',
            'float contract_pixel_packed_width(',
        ))
        functions += '\n' + shader_function(storage, 'bool contract_pixel_texture_fits(')
        functions += '\n' + mapping + '\n' + raster_struct.group()
        functions += '\n' + shader_function(famicom, 'FamicomRaster famicom_raster_state(')
        functions += '\n' + shader_function(famicom, 'bool famicom_raster_active(')
        functions += '\n' + shader_function(waveform, 'float famicom_phase_cycles(')
        functions = re.sub(r'\bout (float|int|bool|vec4|ivec2)\s+(\w+)', r'\1& \2', functions)
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                           lambda m: m.group(1) + ('' if m.group(2) else 'f'), functions)
        support = r'''
float mod(float a, float b) { return a - b * floor(a / b); }
float mix(float a, float b, float t) { return a * (1 - t) + b * t; }
const float FAMICOM_PHASE_OFFSET_CYCLES_NTSC = -60.0f / 360.0f;
const float FAMICOM_PHASE_OFFSET_CYCLES_PAL = -75.0f / 360.0f;
'''
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        source = Path(temporary.name) / 'famicom.cpp'
        cls.executable = Path(temporary.name) / 'famicom'
        source.write_text(CPP_HEADER + cpp_shader_source() + support + functions + HARNESS, encoding='utf-8')
        subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(cls.executable)], check=True)

    def test_sfc_estimate_field_phase_and_packed_active_boundaries(self):
        profile = next(p for p in self.catalog['profiles'] if p['name'] == 'sfc')
        cases = []
        expected = []
        for selection, mode in enumerate(profile['modes'], 1):
            pal = mode['standard'] != 'ntsc'
            fps = 50 if mode['standard'] in ('pal', 'paln') else 60
            ratio = 1 / fraction(mode['pixel_clock_multiplier'])
            top = mode['raster']['vertical_sync_lines'] + mode['raster']['vertical_back_porch_lines']
            left = mode['raster']['horizontal_sync_cycles'] + mode['raster']['horizontal_back_porch_cycles']
            factor = next(output['clock_factor'] for output in mode['raster']['horizontal_modes']
                          if 256 <= output['width'])
            for height, scan in ((224, 'progressive'), (448, 'interlaced')):
                for field in (0, 1, 2, 16_777_217, 4_294_967_295):
                    for reverse in (0, 1):
                        parity = (field + (mode['first_field'] == 'odd') + reverse) % 2
                        first = 'odd' if (mode['first_field'] == 'odd') != bool(reverse) else 'even'
                        clocks = mode['field_clocks'][scan]
                        elapsed = ((field // 2) * (fraction(clocks['even']) + fraction(clocks['odd']))
                                   + (field % 2) * fraction(clocks[first]))
                        lines = mode['field_lines'][scan]['odd' if parity else 'even']
                        sample_lines = {0, top, top + 1, top + 223, top + 224, lines - 1}
                        for exception in mode.get('line_overrides', []):
                            if exception['scan'] == scan and exception['field'] == ('odd' if parity else 'even'):
                                sample_lines.update((exception['line'] - 1, exception['line']))
                        for line in sorted(sample_lines):
                            for x in (left - 1, left, left + 256 * factor - 1, left + 256 * factor):
                                sample = clock_boundary(mode, scan, 'odd' if parity else 'even', line) + x
                                phase = (elapsed * ratio + Fraction(23, 360) + sample * ratio
                                         + (Fraction(-75, 360) if pal else Fraction(-60, 360))) % 1
                                if pal and line % 2:
                                    phase = (-phase) % 1
                                active = top <= line < top + 224 and left <= x < left + 256 * factor
                                cases.append(f'256 {height} {fps} {selection} {field} {reverse} {line} {x} 23\n')
                                expected.append((mode['name'], scan, field, reverse, line, x, sample, active, float(phase), factor))
        result = subprocess.run([str(self.executable)], input=''.join(cases), text=True, capture_output=True, check=True)
        rows = [tuple(map(float, row.split())) for row in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(expected))
        for row, item in zip(rows, expected):
            with self.subTest(case=item[:6]):
                self.assertEqual(row[:6], (1, item[9], item[6], item[5], item[4], item[7]))
                self.assertLess(phase_distance(row[6], item[8]), 2e-6)
