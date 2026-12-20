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
import io
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shader_test_support import ROOT

import build
from scripts.generate_filter_taps import (
    SYSTEM_DSP_HZ,
    _iq_hilbert_coefficients,
    calculate_filter_taps,
    generate_filter_taps,
)
from scripts.rf_taps import (
    RF_REGION_SETS,
    chebyshev_impulse,
    chebyshev_tables,
    equalizer_band,
    group_delay,
    render_rf_taps,
)
from scripts.generate_timing_profiles import generate_timing_profiles


class FilterGenerationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'shaders', self.root / 'shaders')

    def results(self):
        return {name: designs for name, _, designs in calculate_filter_taps(self.root)}

    def test_generated_include_is_written_to_output(self):
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(self.root)
        generated = (self.root / 'out' / 'shaders' / 'include' / 'filter-taps.inc').read_text(encoding='utf-8')
        for _, symbol, designs in calculate_filter_taps(self.root):
            self.assertIn(f'const int {symbol} = {max(designs.values())};', generated)
        prototype = (self.root / 'shaders' / 'include' / 'filter-taps.inc').read_text(encoding='utf-8')
        constant = r'(?m)^const\s+(\w+)\s+(\w+)(?:\[[^]]*\])?\s*='
        self.assertEqual(set(re.findall(constant, prototype)), set(re.findall(constant, generated)))
        self.assertNotEqual(prototype, generated)

    def test_generated_iq_coefficients_follow_generator(self):
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(self.root)
        include = (self.root / 'out' / 'shaders' / 'include' / 'filter-taps.inc').read_text(encoding='utf-8')
        h = _iq_hilbert_coefficients(0.01)
        match = re.search(r'const float CV_IQ_H\[(\d+)\] = float\[\]\(([^;]+)\);', include)
        self.assertIsNotNone(match)
        values = [float(value) for value in match.group(2).split(',')]
        self.assertEqual(int(match.group(1)), len(h))
        for value, offset in zip(values, sorted(h)):
            self.assertAlmostEqual(value, h[offset], places=11)

    def test_rf_tables_are_written_with_placeholder_declarations(self):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            generate_filter_taps(self.root)
        names = ('rf-taps.inc', 'rf-cheb-taps.inc')
        generated = '\n'.join((self.root / 'out' / 'shaders' / 'include' / name).read_text(encoding='utf-8')
                              for name in names)
        prototype = '\n'.join((self.root / 'shaders' / 'include' / name).read_text(encoding='utf-8')
                              for name in names)
        constant = r'(?m)^const\s+(\w+)\s+(\w+)(?:\[[^]]*\])?\s*='
        self.assertEqual(set(re.findall(constant, prototype)), set(re.findall(constant, generated)))
        _, summary = render_rf_taps(SYSTEM_DSP_HZ / 2.0, 0.01)
        half = re.search(r'const int IQ_RF_HALF_TAPS = (\d+);', generated)
        cheb = re.search(r'const int RF_CHEB_TAPS = (\d+);', generated)
        self.assertEqual(int(half.group(1)), summary['Hamming half taps'])
        self.assertEqual(int(cheb.group(1)), summary['Chebyshev causal taps'])
        self.assertIn(f"IQ_RF_TAPS[{len(RF_REGION_SETS) * 3 * int(half.group(1))}]", generated)
        self.assertIn(f"RF_CHEB_RESPONSE[{len(RF_REGION_SETS) * int(cheb.group(1))}]", generated)
        hamming = (self.root / 'out' / 'shaders' / 'include' / 'rf-taps.inc').read_text(encoding='utf-8')
        chebyshev = (self.root / 'out' / 'shaders' / 'include' / 'rf-cheb-taps.inc').read_text(encoding='utf-8')
        self.assertNotIn('RF_CHEB_RESPONSE', hamming)
        self.assertNotIn('IQ_RF_TAPS', chebyshev)
        self.assertNotIn('OPTION_DEBUG', generated)
        self.assertIn('rf-taps.inc: Hamming half taps', log.getvalue())

    def test_rf_chebyshev_length_follows_threshold_and_rejection(self):
        fs_mhz = SYSTEM_DSP_HZ / 2.0e6
        length, _ = chebyshev_tables(fs_mhz, 0.01)
        tighter, _ = chebyshev_tables(fs_mhz, 0.007)
        self.assertGreater(tighter, length)
        with self.assertRaisesRegex(ValueError, 'rejection below threshold'):
            chebyshev_tables(fs_mhz, 1.0e-5)

    def test_rf_chebyshev_equalizer_flattens_luma_delay(self):
        fs_mhz = SYSTEM_DSP_HZ / 2.0e6

        def pre_edge_dip(taps):
            real = [value.real for value in taps]
            total, step = sum(real), []
            for value in real:
                step.append((step[-1] if step else 0.0) + value / total)
            middle = next(n for n, value in enumerate(step) if value >= 0.5)
            return -min(step[:middle] + [0.0])

        _, tables = chebyshev_tables(fs_mhz, 0.01)
        for region, table in zip(RF_REGION_SETS, tables):
            with self.subTest(region=region.name):
                base, shelf = chebyshev_impulse(region, fs_mhz, 2048)
                raw = [b + s for b, s in zip(base, shelf)]
                equalized = [b + s for b, s in table]
                low, high = equalizer_band(region)
                omegas = [2.0 * math.pi * (low + (high - low) * i / 16) / fs_mhz for i in range(17)]

                def spread(taps):
                    delays = [group_delay(taps, omega) for omega in omegas]
                    return max(delays) - min(delays)

                self.assertLess(spread(equalized), 0.5 * spread(raw))
                self.assertLess(pre_edge_dip(equalized), 0.015)
                self.assertGreater(pre_edge_dip(raw), 0.05)

    def test_threshold_and_transition_width_change_caps(self):
        original = self.results()
        common = self.root / 'shaders' / 'include' / 'common.inc'
        text = common.read_text(encoding='utf-8')
        text, count = re.subn(r'(FILTER_THRESHOLD_ANALOG\s*=\s*)[^;]+;',
                              r'\g<1>0.000001;', text)
        self.assertEqual(count, 1)
        common.write_text(text, encoding='utf-8')
        changed = self.results()
        self.assertGreater(changed['sys-ybr.slang']['Gaussian'],
                           original['sys-ybr.slang']['Gaussian'])
        self.assertGreater(changed['sys-bandlimit.slang']['Butterworth'],
                           original['sys-bandlimit.slang']['Butterworth'])
        window = self.root / 'shaders' / 'include' / 'window.inc'
        text = window.read_text(encoding='utf-8')
        text, count = re.subn(r'(DISPLAY_MIN_TRANSITION_WIDTH_HZ\s*=\s*)[^;]+;',
                              r'\g<1>10.0e6;', text)
        self.assertEqual(count, 1)
        window.write_text(text, encoding='utf-8')
        self.assertLess(self.results()['display-rgb-filter.slang']['Kaiser'],
                        original['display-rgb-filter.slang']['Kaiser'])

    def test_component_cap_tracks_moved_attenuation(self):
        source = self.root / 'shaders' / 'include' / 'display-component-filter.inc'
        original = self.results()['display-component-filter.inc']['Kaiser']
        text = source.read_text(encoding='utf-8')
        changed = text.replace('KAISER_ATTEN_DB = 40.0', 'KAISER_ATTEN_DB = 60.0')
        self.assertNotEqual(changed, text)
        source.write_text(changed, encoding='utf-8')
        self.assertGreater(self.results()['display-component-filter.inc']['Kaiser'], original)

    def test_rgb_cap_tracks_moved_attenuation(self):
        source = self.root / 'shaders' / 'include' / 'display-rgb-filter.inc'
        original = self.results()['display-rgb-filter.slang']['Kaiser']
        text = source.read_text(encoding='utf-8')
        changed = text.replace('KAISER_ATTEN_DB = 40.0', 'KAISER_ATTEN_DB = 60.0')
        self.assertNotEqual(changed, text)
        source.write_text(changed, encoding='utf-8')
        self.assertGreater(self.results()['display-rgb-filter.slang']['Kaiser'], original)

    def test_bandlimit_cap_tracks_moved_filter_thresholds(self):
        source = self.root / 'shaders' / 'include' / 'sys-bandlimit-filter.inc'
        original = self.results()['sys-bandlimit.slang']
        common = self.root / 'shaders' / 'include' / 'common.inc'
        common_text = common.read_text(encoding='utf-8')
        changed_common = common_text.replace(
            'FILTER_THRESHOLD_DIGITAL = 1.0 / 256.0', 'FILTER_THRESHOLD_DIGITAL = 0.000001')
        self.assertNotEqual(changed_common, common_text)
        common.write_text(changed_common, encoding='utf-8')
        text = source.read_text(encoding='utf-8')
        self.assertEqual(text.count('FILTER_THRESHOLD_ANALOG'), 2)
        source.write_text(text.replace('FILTER_THRESHOLD_ANALOG', 'FILTER_THRESHOLD_DIGITAL'),
                          encoding='utf-8')
        changed = self.results()['sys-bandlimit.slang']
        self.assertGreater(changed['Gaussian'], original['Gaussian'])
        self.assertGreater(changed['Butterworth'], original['Butterworth'])

    def test_shader_threshold_selection_and_invalid_threshold(self):
        common = self.root / 'shaders' / 'include' / 'common.inc'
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
        shader = self.root / 'shaders' / 'include' / 'display-yc-sharpen-setup.inc'
        original = self.results()['display-yc-sharpen-amp.slang']
        text = shader.read_text(encoding='utf-8')
        shader.write_text(text.replace(
            'SHARPNESS_PRIMARY_BANDWIDTH_HZ = 3.0e6',
            'SHARPNESS_PRIMARY_BANDWIDTH_HZ = 1.5e6'), encoding='utf-8')
        changed = self.results()['display-yc-sharpen-amp.slang']
        self.assertGreater(changed['primary Gaussian'], original['primary Gaussian'])
        self.assertEqual(changed['secondary Gaussian'], original['secondary Gaussian'])
        switched = text.replace(
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_ANALOG)',
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_DIGITAL)')
        shader.write_text(switched, encoding='utf-8')
        changed = self.results()['display-yc-sharpen-amp.slang']
        self.assertEqual(changed['primary Gaussian'], original['primary Gaussian'])
        self.assertGreater(changed['secondary Gaussian'], original['secondary Gaussian'])
        first = 'gaussian_decay_time(emphasis_sigma, FILTER_THRESHOLD_ANALOG)'
        second = 'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_DIGITAL)'
        self.assertEqual(switched.count(first), 1)
        self.assertEqual(switched.count(second), 1)
        swapped = switched.replace(first, 'TEMPORARY_CALL').replace(second, first)
        shader.write_text(swapped.replace('TEMPORARY_CALL', second), encoding='utf-8')
        self.assertEqual(self.results()['display-yc-sharpen-amp.slang'], changed)
        shader.write_text(text.replace(
            'gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_ANALOG)',
            'gaussian_decay_time(emphasis2_sigma, 0.001)'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Invalid truncation threshold'):
            self.results()

    def test_sharpener_cap_uses_working_not_display_reference(self):
        baseline = self.results()['display-yc-sharpen-amp.slang']
        with patch('scripts.generate_filter_taps.DISPLAY_DSP_HZ', 16.0e6):
            self.assertEqual(self.results()['display-yc-sharpen-amp.slang'], baseline)
        with patch('scripts.generate_filter_taps.SYSTEM_DSP_HZ', 16.0e6):
            changed = self.results()['display-yc-sharpen-amp.slang']
        self.assertLess(changed['primary Gaussian'], baseline['primary Gaussian'])
        self.assertLess(changed['secondary Gaussian'], baseline['secondary Gaussian'])

    def test_composite_cap_tracks_width_and_working_rate(self):
        baseline = self.results()['display-cv.slang']['Gaussian']
        menu = self.root / 'shaders' / 'menus' / 'parameters' / 'ceb-service-video-cv.inc'
        text = menu.read_text(encoding='utf-8')
        changed, count = re.subn(
            r'(#pragma parameter DISPLAY_BANDPASS_WIDTH\s+"[^"]+"\s+\S+\s+)\S+',
            r'\g<1>0.2', text)
        self.assertEqual(count, 1)
        menu.write_text(changed, encoding='utf-8')
        self.assertGreater(self.results()['display-cv.slang']['Gaussian'], baseline)
        menu.write_text(text, encoding='utf-8')
        with patch('scripts.generate_filter_taps.SYSTEM_DSP_HZ', 16.0e6):
            self.assertLess(self.results()['display-cv.slang']['Gaussian'], baseline)

    def test_rejects_unstable_system_bandwidth_range(self):
        menu = self.root / 'shaders' / 'menus' / 'parameters' / 'fbb-sys-encode-filter.inc'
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
        for name in ('filter-taps.inc', 'rf-taps.inc', 'rf-cheb-taps.inc', 'timing-profiles.inc',
                     'timing-raster-position.inc', 'timing-presentation.inc'):
            generated = output / 'shaders' / 'include' / name
            prototype = self.root / 'shaders' / 'include' / name
            self.assertTrue(generated.is_file())
            self.assertNotEqual(generated.read_text(encoding='utf-8'), prototype.read_text(encoding='utf-8'))
            self.assertFalse((output / 'shaders' / name).exists())
        for shader, designs in self.results().items():
            self.assertIn(f'{shader}: {max(designs.values())}', log.getvalue())

    def test_prepare_out_folder_excludes_ide_prototypes(self):
        output = self.root / 'out'
        with patch.object(build, 'ROOT', str(self.root)), \
                patch.object(build, 'OUT', str(output)), \
                patch.object(build, 'PRESETS_OUT', str(output / 'presets')), \
                patch.object(build, 'top_dirs', ['shaders']), \
                patch.object(build, 'top_files', []):
            build.prepare_out_folder()
        self.assertTrue((output / 'shaders' / 'include' / 'common.inc').is_file())
        for name in ('filter-taps.inc', 'rf-taps.inc', 'rf-cheb-taps.inc', 'timing-profiles.inc',
                     'timing-raster-position.inc', 'timing-presentation.inc'):
            self.assertFalse((output / 'shaders' / 'include' / name).exists())

    def test_presetgen_preserves_generated_includes(self):
        output = self.root / 'out'
        presetdata = self.root / 'presetdata'
        (presetdata / 'input').mkdir(parents=True)
        shutil.copy2(ROOT / 'presetdata' / 'input' / 'consumer' / 'md-rgb.json', presetdata / 'input')
        config = json.loads((ROOT / 'presetdata' / 'presetgen.json').read_text(encoding='utf-8'))
        for key in ('pipeline_root', 'parameter_root'):
            config[key] = str(ROOT / 'presetdata' / config[key])
        (presetdata / 'presetgen.json').write_text(json.dumps(config), encoding='utf-8')
        with patch.object(build, 'ROOT', str(self.root)), \
                patch.object(build, 'OUT', str(output)), \
                patch.object(build, 'PRESETS_OUT', str(output / 'presets')), \
                patch.object(build, 'top_dirs', ['shaders']), \
                patch.object(build, 'top_files', []):
            build.prepare_out_folder()
        include = output / 'shaders' / 'include'
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(self.root, include)
        generate_timing_profiles(ROOT, include)
        expected = {name: (include / name).read_text(encoding='utf-8')
                    for name in ('filter-taps.inc', 'rf-taps.inc', 'rf-cheb-taps.inc', 'timing-profiles.inc',
                                 'timing-raster-position.inc', 'timing-presentation.inc')}
        with patch.object(build, 'OUT', str(output)), \
                patch.object(build, 'PRESETDATA', str(presetdata)):
            build.run_presetgen()
        for name, content in expected.items():
            self.assertEqual((include / name).read_text(encoding='utf-8'), content)
        self.assertTrue((output / 'presets' / 'consumer' / 'md-rgb.slangp').is_file())

