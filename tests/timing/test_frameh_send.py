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
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from scripts.generate_filter_taps import calculate_filter_taps, generate_filter_taps
from scripts.generate_timing_profiles import generate_timing_profiles
from shader_test_support import ROOT, shader_function, timing_profile_source
from timing.test_contract_timings import CPP_HEADER, cpp_shader_source


class FrameHSendTests(unittest.TestCase):
    def test_send_vertex_interface_survives_optimization(self):
        compiler = shutil.which('glslangValidator')
        reflector = shutil.which('spirv-cross')
        if compiler is None or reflector is None:
            self.skipTest('glslangValidator and spirv-cross are required for shader reflection')

        def expand(path):
            if path.name == 'timing-profiles.inc':
                return timing_profile_source()
            text = path.read_text(encoding='utf-8')
            return re.sub(r'(?m)^#include "([^"]+)"\s*$',
                          lambda match: expand(path.parent / match.group(1)), text)

        with tempfile.TemporaryDirectory() as temp:
            for name in ('send-timing', 'send-system-setup', 'send-display-setup'):
                source = expand(ROOT / 'shaders' / f'{name}.slang')
                common, stages = source.split('#pragma stage vertex', 1)
                vertex, fragment = stages.split('#pragma stage fragment', 1)
                common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
                self.assertNotIn('gl_FragCoord', fragment)
                if name in ('send-system-setup', 'send-display-setup'):
                    self.assertNotIn('timing_profile_select(', source)
                for stage, body in (('vert', vertex), ('frag', fragment)):
                    shader = Path(temp) / f'{name}.{stage}'
                    binary = Path(temp) / f'{name}-{stage}.spv'
                    shader.write_text(common + body, encoding='utf-8')
                    subprocess.run([compiler, '-V', '-Os', '-S', stage, '-o', str(binary), str(shader)],
                                   check=True, capture_output=True, text=True)
                    result = subprocess.run([reflector, str(binary), '--reflect'],
                                            check=True, capture_output=True, text=True)
                    reflected = json.loads(result.stdout)
                    inputs = {(item['name'], item['location']) for item in reflected.get('inputs', [])}
                    if stage == 'vert':
                        self.assertTrue({('Position', 0), ('TexCoord', 1)} <= inputs)
                        self.assertFalse(reflected.get('textures', []))
                    else:
                        self.assertIn(('vTexCoord', 0), inputs)
                        if name == 'send-timing':
                            self.assertFalse(reflected.get('textures', []))
                            self.assertNotIn('FrameTimeDelta', source)
                        if name in ('send-system-setup', 'send-display-setup'):
                            self.assertEqual({item['name'] for item in reflected.get('textures', [])}, {'Timing'})
            for name in ('sys-sync', 'noise-dac', 'noise-txrx-dsp', 'sys-ybr-yc3-pixel',
                         'sys-bandlimit-cv', 'display-cv', 'display-clamp-yc', 'display-clamp-ybr',
                         'display-yc-sharpen-amp', 'display-yc-demod', 'display-ybr-filter',
                         'phosphor-trichrome', 'framev', 'beam'):
                source = expand(ROOT / 'shaders' / f'{name}.slang')
                common, stages = source.split('#pragma stage vertex', 1)
                vertex, fragment = stages.split('#pragma stage fragment', 1)
                common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
                vertex_shader = Path(temp) / f'{name}.vert'
                vertex_binary = Path(temp) / f'{name}-vert.spv'
                vertex_shader.write_text(common + vertex, encoding='utf-8')
                if name in ('phosphor-trichrome', 'framev', 'beam'):
                    self.assertNotIn('timing_profile_select(', source)
                subprocess.run([compiler, '-V', '-Os', '-S', 'vert', '-o', str(vertex_binary), str(vertex_shader)],
                               check=True, capture_output=True, text=True)
                result = subprocess.run([reflector, str(vertex_binary), '--reflect'],
                                        check=True, capture_output=True, text=True)
                self.assertFalse(json.loads(result.stdout).get('textures', []))
                disassembler = shutil.which('spirv-dis')
                if disassembler is not None:
                    assembly = subprocess.run([disassembler, str(vertex_binary)],
                                              check=True, capture_output=True, text=True).stdout
                    self.assertNotRegex(assembly, r'\bOpImage(?:Fetch|Read|Sample\w*|Gather\w*)\b')
                shader = Path(temp) / f'{name}.frag'
                binary = Path(temp) / f'{name}.spv'
                shader.write_text(common + fragment, encoding='utf-8')
                preprocessed = subprocess.run([compiler, '-E', '-S', 'frag', str(shader)],
                                              check=True, capture_output=True, text=True)
                self.assertNotIn('timing_profile_select(', preprocessed.stdout)
                subprocess.run([compiler, '-V', '-Os', '-S', 'frag', '-o', str(binary), str(shader)],
                               check=True, capture_output=True, text=True)
                result = subprocess.run([reflector, str(binary), '--reflect'],
                                        check=True, capture_output=True, text=True)
                textures = {item['name'] for item in json.loads(result.stdout).get('textures', [])}
                if name == 'sys-bandlimit-cv':
                    expected = {'Sum', 'Timing', 'SystemSetup'}
                elif name == 'noise-txrx-dsp':
                    expected = {'Source', 'Timing', 'SystemSetup'}
                elif name == 'display-cv':
                    expected = {'NoiseTxRx', 'Timing', 'DisplaySetup'}
                elif name in ('display-yc-sharpen-amp', 'display-yc-demod'):
                    expected = {'Source', 'Timing', 'DisplaySetup'}
                elif name == 'phosphor-trichrome':
                    expected = {'Source', 'Timing', 'Phosphor3Feedback'}
                elif name == 'framev':
                    expected = {'Source', 'Timing', 'CRTLinearFeedback'}
                else:
                    expected = {'Source', 'Timing'}
                self.assertEqual(textures, expected)

            source = expand(ROOT / 'shaders' / 'legacy-phosphor-trichrome.slang')
            common, stages = source.split('#pragma stage vertex', 1)
            fragment = stages.split('#pragma stage fragment', 1)[1]
            common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
            shader = Path(temp) / 'legacy-phosphor-trichrome.frag'
            binary = Path(temp) / 'legacy-phosphor-trichrome.spv'
            shader.write_text(common + fragment, encoding='utf-8')
            subprocess.run([compiler, '-V', '-Os', '-S', 'frag', '-o', str(binary), str(shader)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([reflector, str(binary), '--reflect'],
                                    check=True, capture_output=True, text=True)
            self.assertEqual({item['name'] for item in json.loads(result.stdout).get('textures', [])},
                             {'Source', 'Phosphor3Feedback'})
            source = expand(ROOT / 'shaders' / 'legacy-framev.slang')
            common, stages = source.split('#pragma stage vertex', 1)
            fragment = stages.split('#pragma stage fragment', 1)[1]
            common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
            shader = Path(temp) / 'legacy-framev.frag'
            binary = Path(temp) / 'legacy-framev.spv'
            shader.write_text(common + fragment, encoding='utf-8')
            subprocess.run([compiler, '-V', '-Os', '-S', 'frag', '-o', str(binary), str(shader)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([reflector, str(binary), '--reflect'],
                                    check=True, capture_output=True, text=True)
            self.assertEqual({item['name'] for item in json.loads(result.stdout).get('textures', [])},
                             {'Source', 'CRTLinearFeedback'})
            source = expand(ROOT / 'shaders' / 'legacy-beam.slang')
            common, stages = source.split('#pragma stage vertex', 1)
            fragment = stages.split('#pragma stage fragment', 1)[1]
            common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
            shader = Path(temp) / 'legacy-beam.frag'
            binary = Path(temp) / 'legacy-beam.spv'
            shader.write_text(common + fragment, encoding='utf-8')
            subprocess.run([compiler, '-V', '-Os', '-S', 'frag', '-o', str(binary), str(shader)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([reflector, str(binary), '--reflect'],
                                    check=True, capture_output=True, text=True)
            self.assertEqual({item['name'] for item in json.loads(result.stdout).get('textures', [])},
                             {'Source'})

    def test_pce_send_state_matches_profile_and_legacy(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
        storage = (ROOT / 'shaders' / 'include' / 'contract-storage.inc').read_text(encoding='utf-8')
        state_source = (ROOT / 'shaders' / 'include' / 'frameh-state.inc').read_text(encoding='utf-8')
        yc_source = (ROOT / 'shaders' / 'include' / 'sys-yc-frame.inc').read_text(encoding='utf-8')
        send_source = (ROOT / 'shaders' / 'include' / 'timing-send.inc').read_text(encoding='utf-8')
        setup_source = (ROOT / 'shaders' / 'include' / 'system-setup.inc').read_text(encoding='utf-8')
        sender = (ROOT / 'shaders' / 'send-timing.slang').read_text(encoding='utf-8')
        bandlimit = (ROOT / 'shaders' / 'sys-bandlimit-cv.slang').read_text(encoding='utf-8')
        txrx = (ROOT / 'shaders' / 'noise-txrx-dsp.slang').read_text(encoding='utf-8')
        noise_frame = (ROOT / 'shaders' / 'include' / 'noise-frame.inc').read_text(encoding='utf-8')
        dsp = (ROOT / 'shaders' / 'include' / 'dsp.inc').read_text(encoding='utf-8')
        receiver = (ROOT / 'shaders' / 'frameh.slang').read_text(encoding='utf-8')
        sync = (ROOT / 'shaders' / 'sys-sync.slang').read_text(encoding='utf-8')
        legacy_sync = (ROOT / 'shaders' / 'legacy-sys-sync.slang').read_text(encoding='utf-8')
        noise = (ROOT / 'shaders' / 'noise-dac.slang').read_text(encoding='utf-8')
        legacy_noise = (ROOT / 'shaders' / 'legacy-noise-dac.slang').read_text(encoding='utf-8')
        yc3 = (ROOT / 'shaders' / 'sys-ybr-yc3-pixel.slang').read_text(encoding='utf-8')
        yc3_render = (ROOT / 'shaders' / 'include' / 'sys-yc3-pixel-render.inc').read_text(encoding='utf-8')
        raster_source = (ROOT / 'shaders' / 'include' / 'raster-mapping.inc').read_text(encoding='utf-8')
        state = re.search(r'struct FrameHState\s*\{[^}]*\};', state_source).group()
        sync_state = re.search(r'struct SyncState\s*\{[^}]*\};', sync).group()
        noise_state = re.search(r'struct NoiseDACState\s*\{[^}]*\};', noise).group()
        yc_state = re.search(r'struct SysYCFrame\s*\{[^}]*\};', yc_source).group()
        yc3_parameters = re.search(r'struct SysYC3PixelRenderParameters\s*\{[^}]*\};', yc3_render).group()
        yc3_parameters = yc3_parameters.replace('vec2 output_size;', 'vec2 output_size = vec2(0);')
        functions = '\n'.join(shader_function(contract, signature) for signature in (
            'float contract_data_length(', 'float contract_pixel_packed_width(',
        ))
        functions += '\n' + shader_function(storage, 'bool contract_pixel_texture_fits(')
        functions += '\n' + shader_function(state_source, 'FrameHState frameh_legacy_state(')
        yc_functions = '\n'.join(shader_function(contract, signature) for signature in (
            'double contract_working_frame_width(', 'float contract_working_sample_rate(',
        ))
        yc_functions += '\n' + shader_function(yc_source, 'SysYCFrame sys_yc_frame(')
        yc_functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), yc_functions,
        )
        sender_main = shader_function(sender.split('#pragma stage fragment', 1)[1], 'void main()')
        sender_main = sender_main.replace('void main()', 'void send_record()')
        sender_vertex = shader_function(sender.split('#pragma stage vertex', 1)[1], 'void main()')
        sender_vertex = (sender_vertex.replace('void main()', 'void select_sender_mode()')
                         .replace('    gl_Position = global.MVP * Position;\n', '')
                         .replace('    vTexCoord = TexCoord;\n', '')
                         .replace('config.OriginalSize.xy', 'config.OriginalSize.xy()')
                         .replace('config.FIELD_ODD', 'FIELD_ODD')
                         .replace('ivec2(0)', 'ivec2(0, 0)')
                         .replace('vec2(exception)', 'float(exception.x), float(exception.y)'))
        sender_vertex = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), sender_vertex)
        send_functions = '\n'.join(shader_function(send_source, signature) for signature in (
            'vec4 timing_send_frameh_record(', 'bool timing_send_valid(', 'vec4 timing_send_field_rates(',
            'vec4 timing_send_encode_double(', 'double timing_send_decode_double(',
            'double timing_send_working_width(', 'vec3 timing_send_working_geometry(',
            'float timing_send_horizontal_frequency(',
            'vec2 timing_send_sync_dimensions(', 'ivec2 timing_send_raster_exception(',
            'float timing_send_clamp_porch_end(', 'float timing_send_beam_active_top(',
            'vec4 timing_send_yc_signal(',
            'FrameHState timing_send_read_frameh(',
        ))
        send_functions = send_functions.replace('sampler2D', 'int')
        send_functions = send_functions.replace(
            'vec4(vec2(state.exceptions), sync_dimensions)',
            'vec4(vec2(state.exceptions.x, state.exceptions.y), sync_dimensions.x, sync_dimensions.y)')
        send_functions = send_functions.replace(
            'vec2(exception)', 'vec2(exception.x, exception.y)')
        send_functions = (send_functions.replace('.xy)', '.xy())').replace('.xy;', '.xy();')
                          .replace('.zw;', '.zw();').replace('.xyz;', '.xyz();'))
        setup_functions = '\n'.join(shader_function(setup_source, signature) for signature in (
            'bool system_setup_valid(', 'vec4 system_setup_bandlimit(', 'float system_setup_noise_max_lod(',
        )).replace('sampler2D', 'int')
        bandlimit_main = shader_function(bandlimit.split('#pragma stage fragment', 1)[1], 'void main()')
        bandlimit_main = bandlimit_main.replace('void main()', 'void render_bandlimit()')
        bandlimit_main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                                'FrameHState empty{};', bandlimit_main, flags=re.DOTALL)
        for field in ('SystemSetupSize', 'TimingSize', 'SumSize', 'OutputSize'):
            bandlimit_main = bandlimit_main.replace(f'config.{field}.xy', f'config.{field}.xy()')
        bandlimit_main = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), bandlimit_main,
        )
        txrx_frame = shader_function(txrx, 'NoiseFrame noise_txrx_frame_from_timing(')
        legacy_txrx_frame = shader_function(noise_frame, 'NoiseFrame noise_frame(')
        txrx_main = shader_function(txrx.split('#pragma stage fragment', 1)[1], 'void main()')
        txrx_main = txrx_main.replace('void main()', 'void render_txrx()')
        txrx_main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                           'FrameHState empty{};', txrx_main, flags=re.DOTALL)
        for field in ('TimingSize', 'SystemSetupSize', 'SourceSize', 'OutputSize'):
            txrx_main = txrx_main.replace(f'config.{field}.xy', f'config.{field}.xy()')
        txrx_main = txrx_main.replace('TIMING_RASTER_EXCEPTIONS[0]', 'SEND_RASTER_EXCEPTIONS[0]')
        def cpp_literals(source):
            return re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                          lambda match: match.group(1) + ('' if match.group(2) else 'f'), source)

        txrx_frame = cpp_literals(txrx_frame)
        legacy_txrx_frame = cpp_literals(legacy_txrx_frame)
        txrx_main = cpp_literals(txrx_main)
        sender_main = sender_main.replace('vRasterSync.xy', 'vRasterSync.xy()').replace(
            'vRasterSync.zw', 'vRasterSync.zw()')
        sender_main = sender_main.replace('config.OriginalSize.xy', 'config.OriginalSize.xy()')
        sender_main = sender_main.replace('config.FIELD_ODD', 'FIELD_ODD')
        sender_main = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), sender_main,
        )
        read_state = shader_function(receiver, 'FrameHState frameh_read_state()')
        read_state = read_state.replace('.xy)', '.xy())').replace('.xy,', '.xy(),')
        sync_functions = shader_function(sync, 'SyncState sync_state_from_timing(')
        sync_functions += '\n' + shader_function(legacy_sync, 'SyncState compute_sync_state()')
        sync_functions = sync_functions.replace('config.OriginalSize.xy', 'config.OriginalSize.xy()')
        sync_functions = sync_functions.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        sync_functions = sync_functions.replace('config.SourceSize.xy', 'config.SourceSize.xy()')
        sync_functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), sync_functions,
        )
        noise_functions = shader_function(noise, 'NoiseDACState noise_dac_state_from_timing(')
        noise_functions += '\n' + shader_function(legacy_noise, 'NoiseDACState compute_noise_state(')
        noise_functions = noise_functions.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        noise_functions = noise_functions.replace('config.SourceSize.xy', 'config.SourceSize.xy()')
        noise_functions = noise_functions.replace('config.FIELD_ODD', 'FIELD_ODD')
        noise_functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), noise_functions,
        )
        noise_reader = shader_function(noise, 'void noise_dac_read_timing()')
        noise_reader = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                              'FrameHState empty{};', noise_reader, flags=re.DOTALL)
        noise_reader = noise_reader.replace('config.TimingSize.xy', 'config.TimingSize.xy()')
        noise_reader = noise_reader.replace('config.SourceSize.xy', 'config.SourceSize.xy()')
        noise_reader = noise_reader.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        noise_reader = noise_reader.replace('TIMING_RASTER_EXCEPTIONS[0]', 'SEND_RASTER_EXCEPTIONS[0]')
        yc3_main = shader_function(yc3.split('#pragma stage fragment', 1)[1], 'void main()')
        yc3_main = yc3_main.replace('void main()', 'void render_yc3()')
        yc3_main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                          'FrameHState empty{};', yc3_main, flags=re.DOTALL)
        yc3_main = yc3_main.replace('config.TimingSize.xy', 'config.TimingSize.xy()')
        yc3_main = yc3_main.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        yc3_main = yc3_main.replace('TIMING_RASTER_EXCEPTIONS[0]', 'SEND_RASTER_EXCEPTIONS[0]')
        yc3_main = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), yc3_main,
        )
        raster_functions = '\n'.join(shader_function(raster_source, signature) for signature in (
            'float raster_clock_start(', 'vec2 raster_line_range(', 'vec2 raster_position(',
        )).replace('TIMING_RASTER_EXCEPTIONS', 'SEND_RASTER_EXCEPTIONS')
        raster_functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), raster_functions,
        )
        functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions,
        )
        header = CPP_HEADER.replace(
            '    float x, y, z, w;\n    vec4() = default;',
            '    float x, y, z, w;\n    vec2 xy() const { return vec2(x, y); }\n'
            '    vec2 zw() const { return vec2(z, w); }\n'
            '    vec3 xyz() const { return vec3(x, y, z); }\n    vec4() = default;',
        ).replace(
            '    ivec2() = default;',
            '    ivec2() = default;\n    explicit ivec2(vec2 v) : x(int(v.x)), y(int(v.y)) {}',
        )
        header = header.replace(
            '    vec4(float x, float y, float z, float w)',
            '    vec4(vec2 v, float z, float w) : x(v.x), y(v.y), z(z), w(w) {}\n'
            '    vec4(float x, float y, float z, float w)',
        )
        prelude = r'''
using std::exp2; using std::log2; using std::sqrt; using std::isnan; using std::min;
FrameHState vFrameH;
vec2 vTexCoord(0, 0);
vec4 vRasterSync;
vec4 FragColor;
vec4 records[11], setup_records[3];
ivec2 SEND_RASTER_EXCEPTIONS[1];
int Source = 0;
int Timing = 0;
int SystemSetup = 1;
int Sum = 2;
int vTimingProfileMode;
NoiseDACState vNoiseState;
vec4 vRasterPattern;
ivec2 vRasterExceptions;
struct { vec4 OriginalSize, SourceSize, SumSize, OutputSize, TimingSize, SystemSetupSize;
         uint FrameCount;
         float FIELD_ODD, PHASE_ZERO, OriginalFPS, TIMING_SEND_ENABLE;
         float ENCODER_SETUP, REGION_SELECT_525, REGION_SELECT_625, TIMING_PROFILE, TIMING_MODE, CARRIER_SHAPE;
         float DEBUG_PAL, DEBUG_SYS_COMPONENT_YC_BYPASS, SYS_FILTER_TYPE, SYS_CV_BANDLIMIT_BYPASS;
         float TXRX_NOISE_FEEDBACK_DB, TXRX_NOISE_XTALK_DB, TXRX_NOISE_AWGN_DB;
         float TXRX_NOISE_BYPASS, TXRX_NOISE_VIEW_MAG_DELTAV, TXRX_NOISE_MAG_DELTAV_MIP_LOD;
         float TXRX_NOISE_GAIN, TXRX_NOISE_SAMPLING;
         uint CurrentSubFrame, TotalSubFrames; } config;
const float DSP_SD_WORKING_FS = 32.0e6f;
const float DSP_SD_IQ_WORKING_FS = DSP_SD_WORKING_FS / 2.0f;
#define OPTION_XTALK_SAMPLE_COUNT 11
#define OPTION_DEBUG
#define TIMING_PROFILE_MODE vTimingProfileMode
#define FIELD_ODD config.FIELD_ODD
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD, 59.94f)
vec4 texelFetch(int texture, ivec2 pos, int) {
    if (texture == SystemSetup) return setup_records[pos.x];
    if (texture == Timing) return records[pos.x];
    throw std::runtime_error("unexpected texture");
}
struct uvec2 { uint x, y; uvec2(uint a, uint b) : x(a), y(b) {} };
uvec2 unpackDouble2x32(double value) {
    uint64_t bits;
    std::memcpy(&bits, &value, sizeof(bits));
    return uvec2(uint(bits), uint(bits >> 32));
}
double packDouble2x32(uvec2 words) {
    uint64_t bits = uint64_t(words.x) | (uint64_t(words.y) << 32);
    double value;
    std::memcpy(&value, &bits, sizeof(value));
    return value;
}
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x * b.x, a.y * b.y); }
struct GaussianFilter {
    float sigma, t_limit, gain;
    GaussianFilter(float a, float b, float c) : sigma(a), t_limit(b), gain(c) {}
};
struct PolyphaseFilter {
    float taps;
    explicit PolyphaseFilter(float a) : taps(a) {}
};
int bandlimit_calls;
vec2 bandlimit_source_size(0, 0);
float bandlimit_input_width, bandlimit_output_width, bandlimit_input_length, bandlimit_output_length, bandlimit_fits;
double bandlimit_input_frame, bandlimit_output_frame;
GaussianFilter bandlimit_gaussian(0, 0, 0);
float bandlimit_taps;
bool bandlimit_cv, bandlimit_bypass;
vec4 sys_bandlimit_sample(int texture, vec2 source_size, vec2, float in_width, float out_width, float in_length, float out_length,
    double in_frame, double out_frame, float fits, GaussianFilter gf, PolyphaseFilter pf, float, bool cv, bool bypass) {
    if (texture != Sum) throw std::runtime_error("wrong bandlimit input");
    ++bandlimit_calls;
    bandlimit_source_size = source_size;
    bandlimit_input_width = in_width; bandlimit_output_width = out_width;
    bandlimit_input_length = in_length; bandlimit_output_length = out_length;
    bandlimit_input_frame = in_frame; bandlimit_output_frame = out_frame; bandlimit_fits = fits;
    bandlimit_gaussian = gf; bandlimit_taps = pf.taps; bandlimit_cv = cv; bandlimit_bypass = bypass;
    return vec4(0);
}
float region_resolve_encoder_setup(float setup, float, float) { return setup; }
vec4 sys_yc3_pixel_render(int, vec2, SysYC3PixelRenderParameters p) {
    if (p.texture_fits < 0.5f) return vec4(1, 0, 1, 1);
    return vec4(p.phase, p.pal, p.bypass ? 1 : 0, p.fs);
}
struct NoiseFrame { double frame_width; float data_length, storage_width, texture_fits, max_lod; };
struct NoiseTraceSampling {
    vec2 source_size = vec2(0);
    float storage_width, data_length, trace_layout, fs, fsc, phase;
    NoiseTraceSampling() = default;
    NoiseTraceSampling(vec2 size, float width, float length, float layout, float rate, float carrier, float phase)
        : source_size(size), storage_width(width), data_length(length), trace_layout(layout),
          fs(rate), fsc(carrier), phase(phase) {}
};
struct NoiseRenderParameters {
    NoiseFrame frame;
    NoiseTraceSampling trace_state;
    vec2 output_size = vec2(0);
    vec4 raster_pattern;
    ivec2 raster_exceptions;
    float carrier_present, feedback_db, crosstalk_db, awgn_sigma;
    uint frame_count, current_subframe, total_subframes, stream;
    int sample_count;
    bool trace, iq, check_carrier;
};
struct NoiseRenderDebugParameters { float bypass, view_delta, debug_lod, sampling, exponent, gain; };
const uint NOISE_STREAM_DSP = 0x13198A2Eu;
NoiseRenderParameters captured_txrx;
NoiseRenderDebugParameters captured_debug;
int txrx_calls;
float db_to_linear(float value) { return value; }
vec4 noise_render_debug(int texture, vec2, NoiseRenderParameters p, NoiseRenderDebugParameters debug) {
    if (texture != Source) throw std::runtime_error("wrong noise input");
    ++txrx_calls; captured_txrx = p; captured_debug = debug;
    return vec4(0);
}
'''
        main = r'''
int main() {
    float width, height, fps, explicit_mode, output_width, output_height, source_width, source_height;
    uint frame;
    int profile;
    config.OriginalSize = vec4(282, 242, 0, 0);
    config.TIMING_PROFILE = 6;
    for (float fps : {59.94f, 60.05444f})
    for (float selection : {0.0f, 1.0f, 2.0f}) {
        config.OriginalFPS = fps;
        config.TIMING_MODE = selection;
        select_sender_mode();
        int expected_mode = timing_profile_select(6, vec2(282, 242), fps, 0, 0, selection);
        if (vFrameH.mode != expected_mode)
            throw std::runtime_error("sender did not use profile mode selection");
    }
    config.OutputSize = vec4(11, 1, 0, 0);
    for (int candidate = 0; candidate <= MODE_COUNT; ++candidate)
    for (float h : {223.0f, 224.0f, 225.0f, 479.0f, 480.0f, 481.0f, 576.0f})
    for (uint count : {0u, 1u})
    for (float reversal : {0.0f, 1.0f}) {
        config.OriginalSize = vec4(256, h, 0, 0);
        config.FrameCount = count;
        FIELD_ODD = reversal;
        vFrameH = frameh_legacy_state(candidate, vec2(256, h), count, reversal);
        vRasterSync = vec4(0);
        vTexCoord = vec2(6.5f / 11.0f, 0.5f);
        send_record();
        float expected_top = candidate > 0 ? timing_profile_active_top(candidate,
            h / (vFrameH.interlaced > 0.5f ? 2.0f : 1.0f),
            timing_profile_top_blank_lines(candidate, 0)) : 0;
        if (FragColor.w != expected_top)
            throw std::runtime_error("incorrect sent beam top");
    }
    while (std::cin >> profile >> width >> height >> fps >> explicit_mode >> frame
           >> output_width >> output_height >> source_width >> source_height) {
        vec2 original(width, height);
        int mode = timing_profile_select(profile, original, fps, 0, 0, explicit_mode);
        FrameHState expected = frameh_legacy_state(mode, original, frame, 0);
        expected.texture_fits *= contract_pixel_texture_fits(
            vec2(output_width, output_height), expected.data_length, expected.packed_width) ? 1 : 0;
        vFrameH = frameh_legacy_state(mode, original, frame, 0);
        ivec2 exception = vFrameH.exceptions.y > 0
            ? TIMING_RASTER_EXCEPTIONS[vFrameH.exceptions.x] : ivec2(0, 0);
        vRasterSync = vec4(timing_profile_horizontal_sync_cycles(mode, 0),
            timing_profile_vertical_sync_lines(mode, 0), float(exception.x), float(exception.y));
        config.OriginalSize = vec4(width, height, 0, 0);
        config.FrameCount = frame;
        FIELD_ODD = 0;
        config.PHASE_ZERO = 90;
        config.OriginalFPS = fps;
        config.OutputSize = vec4(11, 1, 0, 0);
        config.TotalSubFrames = 4;
        for (int i = 0; i < 11; ++i) {
            vTexCoord = vec2((i + 0.5f) / 11.0f, 0.5f);
            send_record();
            records[i] = FragColor;
        }
        vec4 rates = timing_send_field_rates(Timing);
        auto same_rate = [](float a, float b) { return a == b || (std::isnan(a) && std::isnan(b)); };
        if (!same_rate(rates.x, contract_subframe_field_rate(mode, height, frame, 0, 1, fps))
            || !same_rate(rates.y, contract_subframe_field_rate(mode, height, frame, 0, 4, fps))
            || rates.z != 1 || rates.w != 1)
            throw std::runtime_error("incorrect sent field rates: mode=" + std::to_string(mode)
                + " profile=" + std::to_string(profile)
                + " expected=" + std::to_string(contract_subframe_field_rate(mode, height, frame, 0, 1, fps))
                + " field=" + std::to_string(rates.x) + " subframe=" + std::to_string(rates.y)
                + " valid=" + std::to_string(rates.z) + "," + std::to_string(rates.w));
        for (float reversal : {0.0f, 1.0f}) for (uint count : {0u, 1u, 2u, 4u}) {
            FIELD_ODD = reversal;
            config.TotalSubFrames = count;
            vTexCoord = vec2(10.5f / 11.0f, 0.5f);
            send_record();
            float expected_rate = contract_subframe_field_rate(mode, height, frame, reversal, count, fps);
            if (!same_rate(FragColor.x, contract_subframe_field_rate(mode, height, frame, reversal, 1, fps))
                || FragColor.z != 1
                || (count == 0 ? FragColor.y != 0 || FragColor.w != 0
                               : !same_rate(FragColor.y, expected_rate) || FragColor.w != 1))
                throw std::runtime_error("incorrect rate for subframe count or field reversal");
        }
        vFrameH.mode = -1;
        config.TotalSubFrames = 1;
        send_record();
        if (FragColor.x != 0 || FragColor.y != 0 || FragColor.z != 0 || FragColor.w != 0)
            throw std::runtime_error("invalid mode has a field rate");
        vFrameH.mode = 0;
        config.OriginalFPS = 0;
        send_record();
        if (FragColor.x != 0 || FragColor.y != 0 || FragColor.z != 0 || FragColor.w != 0)
            throw std::runtime_error("invalid legacy field rate accepted");
        config.OriginalFPS = std::numeric_limits<float>::max();
        config.TotalSubFrames = 4;
        send_record();
        if (FragColor.x != config.OriginalFPS || FragColor.y != 0 || FragColor.z != 1 || FragColor.w != 0)
            throw std::runtime_error("overflowed subframe rate accepted");
        vFrameH.mode = mode;
        config.OriginalFPS = fps;
        FIELD_ODD = 0;
        config.SourceSize = vec4(11, 1, 0, 0);
        config.OutputSize = vec4(output_width, output_height, 0, 0);
        config.TIMING_SEND_ENABLE = 1;
        FrameHState actual = frameh_read_state();
        FrameHState sent = timing_send_read_frameh(Source, config.SourceSize.xy(), vFrameH);
        vec4 yc_signal = timing_send_yc_signal(Source);
        double working_width = timing_send_working_width(Source);
        vec3 working = timing_send_working_geometry(Source);
        float horizontal_frequency = timing_send_horizontal_frequency(Source);
        float expected_horizontal_frequency = contract_h_frequency(mode);
        double legacy_width = contract_working_frame_width(mode, DSP_SD_WORKING_FS / 1.0e6f);
        float legacy_length = max(timing_profile_storage_length(mode, height, frame, 0, legacy_width,
            contract_data_length(legacy_width, sent.height)), 1.0f);
        bool working_ok = (working_width == legacy_width || (std::isnan(working_width) && std::isnan(legacy_width)))
            && working.x == legacy_length
            && working.y == contract_pixel_packed_width(legacy_length)
            && working.z == contract_working_sample_rate(mode, DSP_SD_WORKING_FS / 1.0e6f)
            && (horizontal_frequency == expected_horizontal_frequency
                || (std::isnan(horizontal_frequency) && std::isnan(expected_horizontal_frequency)));
        SysYCFrame old_yc = sys_yc_frame(mode, original, frame, 0, config.PHASE_ZERO, true);
        auto same_float = [](float a, float b) { return a == b || (std::isnan(a) && std::isnan(b)); };
        bool yc_ok = old_yc.width == sent.width && old_yc.data_length == max(sent.data_length, 1.0f)
            && same_float(yc_signal.x, old_yc.phase) && same_float(yc_signal.y, old_yc.fs)
            && same_float(yc_signal.z, old_yc.fsc)
            && same_float(yc_signal.x, contract_initial_subcarrier_phase_frac(mode, height, frame, 0,
                config.PHASE_ZERO + timing_profile_initial_phase(mode, 0), vec3(-1)))
            && same_float(yc_signal.w, signal_pal(mode, height, frame, 0, fps, 0));
        vec2 sync = timing_send_sync_dimensions(Source);
        ivec2 sent_exception = timing_send_raster_exception(Source);
        bool exception_ok = sent_exception.x == exception.x && sent_exception.y == exception.y
            && same_float(timing_send_clamp_porch_end(Source),
                timing_profile_horizontal_clamp_porch_end(mode, vFrameH.width))
            && same_float(timing_send_beam_active_top(Source), mode > 0
                ? timing_profile_active_top(mode, height / (sent.interlaced > 0.5f ? 2.0f : 1.0f),
                    timing_profile_top_blank_lines(mode, 0.0f)) : 0.0f);
        if (vFrameH.exceptions.y == 1) {
            SEND_RASTER_EXCEPTIONS[0] = sent_exception;
            ivec2 span(0, 1);
            float start = float(sent_exception.x - 1) * vFrameH.width;
            float end = start + vFrameH.width + float(sent_exception.y);
            vec2 before = raster_position(vFrameH.pattern, span, start - 1, vFrameH.width);
            vec2 first = raster_position(vFrameH.pattern, span, start, vFrameH.width);
            vec2 last = raster_position(vFrameH.pattern, span, end - 1, vFrameH.width);
            vec2 next = raster_position(vFrameH.pattern, span, end, vFrameH.width);
            exception_ok = exception_ok && before.y == sent_exception.x - 2
                && first.x == 0 && first.y == sent_exception.x - 1
                && last.x == vFrameH.width + sent_exception.y - 1 && last.y == first.y
                && next.x == 0 && next.y == sent_exception.x;
        }
        config.OriginalSize = vec4(width, height, 0, 0);
        config.FrameCount = frame;
        FIELD_ODD = 0;
        config.SourceSize = vec4(source_width, source_height, 0, 0);
        vTimingProfileMode = mode;
        config.TimingSize = vec4(11, 1, 0, 0);
        config.SumSize = vec4(source_width, source_height, 0, 0);
        config.SystemSetupSize = vec4(3, 1, 0, 0);
        config.SourceSize = vec4(3, 1, 0, 0);
        config.SYS_CV_BANDLIMIT_BYPASS = 1;
        setup_records[0] = vec4(2, 0, 0, 0);
        setup_records[1] = vec4(0.25f, 0.5f, 0.75f, 9);
        setup_records[2] = vec4(float(dyadic_max_lod(int(ceil(working.x)), OPTION_XTALK_SAMPLE_COUNT)), 0, 0, 0);
        bandlimit_calls = 0;
        render_bandlimit();
        bool expected_fits = sent.texture_fits >= 0.5f
            && contract_pixel_texture_fits(config.SumSize.xy(), sent.data_length, sent.packed_width)
            && contract_pixel_texture_fits(config.OutputSize.xy(), working.x, working.y);
        bool bandlimit_ok = bandlimit_calls == 1
            && bandlimit_source_size.x == source_width && bandlimit_source_size.y == source_height
            && bandlimit_input_width == sent.packed_width && bandlimit_output_width == working.y
            && bandlimit_input_length == sent.data_length && bandlimit_output_length == working.x
            && bandlimit_input_frame == sent.width && bandlimit_output_frame == legacy_width
            && bandlimit_fits == float(expected_fits) && bandlimit_gaussian.sigma == 0.25f
            && bandlimit_gaussian.t_limit == 0.5f && bandlimit_gaussian.gain == 0.75f
            && bandlimit_taps == 9 && bandlimit_cv && bandlimit_bypass;
        config.SYS_CV_BANDLIMIT_BYPASS = 0;
        bandlimit_calls = 0;
        render_bandlimit();
#ifdef OPTION_CRISPY
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 1 && bandlimit_bypass;
#else
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 1 && !bandlimit_bypass;
#endif
        config.SystemSetupSize.x = 1;
        bandlimit_calls = 0;
        render_bandlimit();
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 0
            && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        config.SystemSetupSize.x = 3;
        setup_records[0].x = 0;
        render_bandlimit();
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 0
            && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        setup_records[0].x = 2;
        records[0].x = 1012;
        render_bandlimit();
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 0
            && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        records[0].x = 1013;
        config.TimingSize.x = 10;
        render_bandlimit();
        bandlimit_ok = bandlimit_ok && bandlimit_calls == 0
            && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        config.TimingSize.x = 11;
        config.SourceSize = vec4(source_width, source_height, 0, 0);
        config.TXRX_NOISE_BYPASS = 1;
        config.TXRX_NOISE_GAIN = 3;
        config.CurrentSubFrame = 2;
        config.TotalSubFrames = 4;
        txrx_calls = 0;
        render_txrx();
        NoiseFrame old_txrx = noise_frame(mode, original, config.SourceSize.xy(), config.OutputSize.xy(),
            frame, 0, false, false, OPTION_XTALK_SAMPLE_COUNT);
        float sc_hz = contract_subcarrier_freq_hz(mode);
        float old_carrier = mode < 0 || isnan(sc_hz) || isinf(sc_hz) || sc_hz < 0
            ? std::numeric_limits<float>::quiet_NaN() : (sc_hz == 0 ? 0 : 1);
        bool txrx_ok = txrx_calls == 1
            && captured_txrx.frame.frame_width == old_txrx.frame_width
            && captured_txrx.frame.data_length == old_txrx.data_length
            && captured_txrx.frame.storage_width == old_txrx.storage_width
            && captured_txrx.frame.texture_fits == old_txrx.texture_fits
            && captured_txrx.frame.max_lod == old_txrx.max_lod
            && same_float(captured_txrx.carrier_present, old_carrier)
            && captured_txrx.raster_pattern.x == sent.pattern.x
            && captured_txrx.raster_pattern.y == sent.pattern.y
            && captured_txrx.raster_pattern.z == sent.pattern.z
            && captured_txrx.raster_pattern.w == sent.pattern.w
            && captured_txrx.raster_exceptions.y == sent.exceptions.y
            && captured_txrx.frame_count == frame && captured_txrx.current_subframe == 2
            && captured_txrx.total_subframes == 4 && captured_txrx.stream == NOISE_STREAM_DSP
            && captured_txrx.sample_count == OPTION_XTALK_SAMPLE_COUNT && !captured_txrx.trace
            && !captured_txrx.iq && captured_txrx.check_carrier
            && captured_debug.bypass == 1 && captured_debug.gain == 3;
        if (sent.exceptions.y == 1)
            txrx_ok = txrx_ok && captured_txrx.raster_exceptions.x == 0
                && SEND_RASTER_EXCEPTIONS[0].x == exception.x && SEND_RASTER_EXCEPTIONS[0].y == exception.y;
        float saved_carrier = records[7].z;
        records[7].z = 0;
        render_txrx();
        txrx_ok = txrx_ok && captured_txrx.carrier_present == 0;
        records[7].z = -1;
        render_txrx();
        txrx_ok = txrx_ok && isnan(captured_txrx.carrier_present);
        records[7].z = saved_carrier;
        float saved_exception_count = records[5].y;
        records[5].y = 2;
        txrx_calls = 0;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        records[5].y = saved_exception_count;
        records[0].x = 1012;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        records[0].x = 1013;
        config.TimingSize.x = 10;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        config.TimingSize.x = 11;
        config.SystemSetupSize.x = 2;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        config.SystemSetupSize.x = 3;
        float saved_lod = setup_records[2].x;
        setup_records[2].x = -1;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        setup_records[2].x = saved_lod;
        float saved_length = records[9].x;
        records[9].x = 0;
        render_txrx();
        txrx_ok = txrx_ok && txrx_calls == 0 && FragColor.x == 1 && FragColor.z == 1;
        records[9].x = saved_length;
        SyncState old_sync = compute_sync_state();
        SyncState new_sync = sync_state_from_timing(sent, config.SourceSize.xy(), config.OutputSize.xy());
        FrameHState unsupported = sent;
        unsupported.exceptions.y = 2;
        bool sync_ok = old_sync.base_frame_width == new_sync.base_frame_width
            && old_sync.frame_height == new_sync.frame_height
            && old_sync.active_left_base == new_sync.active_left_base
            && old_sync.active_top == new_sync.active_top
            && old_sync.active_source_height == new_sync.active_source_height
            && old_sync.clock_factor == new_sync.clock_factor
            && old_sync.clocks_per_line == new_sync.clocks_per_line
            && old_sync.data_length == new_sync.data_length
            && old_sync.packed_width == new_sync.packed_width
            && old_sync.texture_fits == new_sync.texture_fits
            && sync_state_from_timing(unsupported, config.SourceSize.xy(), config.OutputSize.xy()).texture_fits == 0;
        config.TimingSize = vec4(11, 1, 0, 0);
        config.DEBUG_PAL = 1;
        config.DEBUG_SYS_COMPONENT_YC_BYPASS = 1;
        render_yc3();
        bool output_fits = contract_pixel_texture_fits(
            config.OutputSize.xy(), sent.data_length, sent.packed_width);
        bool yc3_ok = sent.texture_fits >= 0.5f && output_fits
            ? same_float(FragColor.x, yc_signal.x) && FragColor.y == 1
                && FragColor.z == 1 && same_float(FragColor.w, yc_signal.y)
            : FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        if (sent.exceptions.y == 1)
            yc3_ok = yc3_ok && SEND_RASTER_EXCEPTIONS[0].x == exception.x
                && SEND_RASTER_EXCEPTIONS[0].y == exception.y;
        float saved_count = records[5].y;
        records[5].y = 2;
        render_yc3();
        yc3_ok = yc3_ok && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        records[5].y = saved_count;
        records[0].x = 1012;
        render_yc3();
        yc3_ok = yc3_ok && FragColor.x == 1 && FragColor.y == 0 && FragColor.z == 1 && FragColor.w == 1;
        records[0].x = 1013;
        NoiseDACState old_noise = compute_noise_state(mode);
        noise_dac_read_timing();
        bool noise_ok = old_noise.frame_width == vNoiseState.frame_width
            && old_noise.frame_height == vNoiseState.frame_height
            && old_noise.data_length == vNoiseState.data_length
            && old_noise.packed_width == vNoiseState.packed_width
            && old_noise.texture_fits == vNoiseState.texture_fits
            && vRasterPattern.x == sent.pattern.x && vRasterPattern.y == sent.pattern.y
            && vRasterExceptions.y == sent.exceptions.y
            && noise_dac_state_from_timing(unsupported, config.SourceSize.xy(), config.OutputSize.xy()).texture_fits == 0;
        if (sent.exceptions.y == 1)
            noise_ok = noise_ok && vRasterExceptions.x == 0
                && SEND_RASTER_EXCEPTIONS[0].x == exception.x && SEND_RASTER_EXCEPTIONS[0].y == exception.y;
        config.SourceSize = vec4(11, 1, 0, 0);
        bool same = actual.mode == expected.mode && actual.width == expected.width
            && actual.height == expected.height && actual.full_height == expected.full_height
            && actual.field == expected.field && actual.interlaced == expected.interlaced
            && actual.factor == expected.factor && actual.clocks == expected.clocks
            && actual.packed_width == expected.packed_width && actual.data_length == expected.data_length
            && actual.texture_fits == expected.texture_fits && actual.placement.x == expected.placement.x
            && actual.placement.y == expected.placement.y && actual.placement.z == expected.placement.z
            && actual.placement.w == expected.placement.w && actual.pattern.x == expected.pattern.x
            && actual.pattern.y == expected.pattern.y && actual.pattern.z == expected.pattern.z
            && actual.pattern.w == expected.pattern.w && actual.exceptions.x == expected.exceptions.x
            && actual.exceptions.y == expected.exceptions.y;
        records[0].x = 1012;
        bool invalid_header = frameh_read_state().texture_fits == 0;
        noise_dac_read_timing();
        noise_ok = noise_ok && vNoiseState.texture_fits == 0;
        records[0].x = 1013;
        config.TimingSize.x = 10;
        noise_dac_read_timing();
        noise_ok = noise_ok && vNoiseState.texture_fits == 0;
        records[0].x = 1012;
        config.SourceSize.x = 10;
        bool invalid_size = frameh_read_state().texture_fits == 0;
        vFrameH = expected;
        config.TIMING_SEND_ENABLE = 0.5f;
        FrameHState legacy = frameh_read_state();
        bool legacy_ok = legacy.mode == expected.mode && legacy.height == expected.height
            && legacy.texture_fits == expected.texture_fits && legacy.placement.y == expected.placement.y;
        std::cout << std::setprecision(17)
                  << same << ' ' << invalid_header << ' ' << invalid_size << ' ' << legacy_ok << ' '
                  << exception_ok << ' ' << sync_ok << ' ' << noise_ok << ' ' << yc_ok << ' ' << yc3_ok << ' ' << working_ok << ' ' << bandlimit_ok << ' ' << txrx_ok << ' '
                  << actual.height << ' ' << actual.factor << ' ' << actual.placement.x << ' '
                  << actual.placement.y << ' ' << actual.data_length << ' ' << actual.texture_fits << ' '
                  << sync.x << ' ' << sync.y << ' ' << yc_signal.x << ' '
                  << yc_signal.y << ' ' << yc_signal.z << ' ' << yc_signal.w << ' '
                  << working_width << ' ' << working.x << ' ' << working.y << ' ' << working.z << ' '
                  << bandlimit_fits << ' ' << horizontal_frequency << ' '
                  << rates.x << ' ' << rates.y << '\n';
    }
}
'''
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        profile = next(p for p in data['profiles'] if p['name'] == 'pcengine')
        cases = []
        expected = []
        expected_yc = []
        expected_working = []
        boundary_fits = {}
        frequency_references = {}
        rate_references = {}
        for mode_number, mode in enumerate(profile['modes'], 1):
            raster = mode['raster']
            clock = Fraction(mode['subcarrier_hz']) * Fraction(*mode['pixel_clock_multiplier'])
            working_width = Fraction(mode['clocks_per_line'] * 32_000_000, 1) / clock
            working_length = math.ceil(mode['field_clocks']['progressive']['even']
                                       * working_width / mode['clocks_per_line'])
            packed = 1 << (math.isqrt(working_length - 1)).bit_length()
            working_reference = (float(working_width), working_length, packed, 32_000_000)
            for horizontal in raster['horizontal_modes']:
                width, factor = horizontal['width'], horizontal['clock_factor']
                for fps, selection in ((60, mode_number), (60 if mode_number == 1 else 59.9, 0)):
                    height = mode['field_lines']['progressive']['even']
                    length = mode['clocks_per_line'] * height
                    rows = (length + 1023) // 1024
                    capacities = (
                        ((2048, 2048), (2048, 2048)),
                        ((1, 1), (2048, 2048)),
                        ((2048, 2048), (1, 1)),
                        ((1024, rows), (1024, rows - 1)),
                        ((1024, rows - 1), (1024, rows)),
                    )
                    for output, source in capacities:
                        frequency_references[len(cases)] = float(clock / mode['clocks_per_line'])
                        rate_references[len(cases)] = float(clock / mode['field_clocks']['progressive']['even'])
                        cases.append(f'6 {width} 242 {fps} {selection} 0 {output[0]} {output[1]} '
                                     f'{source[0]} {source[1]}\n')
                        expected.append((
                            height, factor, raster['horizontal_sync_cycles']
                            + raster['horizontal_clamp_back_porch_cycles'],
                            raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
                            length, int(output[0] >= 1024 and output[1] >= rows),
                            raster['horizontal_sync_cycles'], raster['vertical_sync_lines'],
                        ))
                        expected_yc.append((0.25, mode['subcarrier_hz'] * Fraction(*mode['pixel_clock_multiplier']),
                                            mode['subcarrier_hz'], 0))
                        expected_working.append(working_reference)
            for frame in (1, 2, 17, 16_777_217, 4_294_967_295):
                frequency_references[len(cases)] = float(clock / mode['clocks_per_line'])
                rate_references[len(cases)] = float(clock / mode['field_clocks']['progressive']['even'])
                cases.append(f'6 282 242 60 {mode_number} {frame} 2048 2048 2048 2048\n')
                expected.append((
                    mode['field_lines']['progressive']['even'],
                    raster['horizontal_modes'][0]['clock_factor'],
                    raster['horizontal_sync_cycles'] + raster['horizontal_clamp_back_porch_cycles'],
                    raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
                    mode['field_clocks']['progressive']['even'], 1,
                    raster['horizontal_sync_cycles'], raster['vertical_sync_lines'],
                ))
                ratio = Fraction(mode['pixel_clock_multiplier'][1], mode['pixel_clock_multiplier'][0])
                phase = (frame * mode['field_clocks']['progressive']['even'] * ratio
                         + Fraction(1, 4) + Fraction(mode['initial_phase_degrees'], 360)) % 1
                expected_yc.append((float(phase), mode['subcarrier_hz'] / ratio, mode['subcarrier_hz'], 0))
                expected_working.append(working_reference)
            working_rows = (working_length + packed - 1) // packed
            for output_rows in (working_rows - 1, working_rows):
                boundary_fits[len(cases)] = int(output_rows == working_rows)
                frequency_references[len(cases)] = float(clock / mode['clocks_per_line'])
                rate_references[len(cases)] = float(clock / mode['field_clocks']['progressive']['even'])
                cases.append(f'6 282 242 60 {mode_number} 0 {packed} {output_rows} 2048 2048\n')
                expected.append((
                    mode['field_lines']['progressive']['even'],
                    raster['horizontal_modes'][0]['clock_factor'],
                    raster['horizontal_sync_cycles'] + raster['horizontal_clamp_back_porch_cycles'],
                    raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
                    mode['field_clocks']['progressive']['even'], 1,
                    raster['horizontal_sync_cycles'], raster['vertical_sync_lines'],
                ))
                expected_yc.append((0.25, clock, mode['subcarrier_hz'], 0))
                expected_working.append(working_reference)
        sfc = next(p for p in data['profiles'] if p['name'] == 'sfc')['modes'][0]
        for frame, field in ((0, 'even'), (1, 'odd')):
            rate_references[len(cases)] = float(Fraction(sfc['subcarrier_hz'])
                * Fraction(*sfc['pixel_clock_multiplier']) / sfc['field_clocks']['progressive'][field])
            cases.append(f'1 256 224 60 1 {frame} 2048 2048 2048 2048\n')
            raster = sfc['raster']
            expected.append((
                sfc['field_lines']['progressive'][field], 4,
                raster['horizontal_sync_cycles'] + raster['horizontal_back_porch_cycles'],
                raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
                sfc['field_clocks']['progressive'][field], 1,
                raster['horizontal_sync_cycles'], raster['vertical_sync_lines'],
            ))
            expected_yc.append(None)
            expected_working.append(None)
        pal = next(p for p in data['profiles'] if p['name'] == 'sfc')['modes'][1]
        raster = pal['raster']
        rate_references[len(cases)] = float(Fraction(pal['subcarrier_hz'])
            * Fraction(*pal['pixel_clock_multiplier']) / pal['field_clocks']['interlaced']['odd'])
        cases.append('1 256 478 50 2 0 2048 2048 2048 2048\n')
        expected.append((
            pal['field_lines']['interlaced']['odd'], 4,
            raster['horizontal_sync_cycles'] + raster['horizontal_back_porch_cycles'],
            raster['vertical_sync_lines'] + raster['vertical_back_porch_lines'],
            pal['field_clocks']['interlaced']['odd'], 1,
            raster['horizontal_sync_cycles'], raster['vertical_sync_lines'],
        ))
        expected_yc.append(None)
        expected_working.append(None)
        psx = next(p for p in data['profiles'] if p['name'] == 'psx')
        psx_mode = psx['modes'][0]
        psx_clock = Fraction(psx_mode['subcarrier_hz']) * Fraction(*psx_mode['pixel_clock_multiplier'])
        average_line = Fraction(sum(psx_mode['line_clocks'].values()), 2)
        frequency_references[len(cases)] = float(psx_clock / average_line)
        rate_references[len(cases)] = float(psx_clock / psx_mode['field_clocks']['progressive']['even'])
        cases.append(f'{psx["id"]} 320 240 60 1 0 2048 2048 2048 2048\n')
        expected.append(None)
        expected_yc.append(None)
        expected_working.append(None)
        rate_references[len(cases)] = 60.0
        cases.append('0 256 224 60 0 0 2048 2048 2048 2048\n')
        expected.append(None)
        expected_yc.append(None)
        expected_working.append(None)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'frameh-send.cpp'
            executable = Path(temp) / 'frameh-send'
            source.write_text('#include <cstdint>\n#include <cstring>\n' + header + cpp_shader_source() + functions.split('FrameHState frameh_legacy_state', 1)[0]
                              + state + '\nFrameHState frameh_legacy_state'
                              + functions.split('FrameHState frameh_legacy_state', 1)[1]
                              + '\n' + sync_state + '\n' + noise_state + '\n' + yc_state + '\n' + yc3_parameters
                              + prelude + yc_functions + raster_functions
                              + '\n' + send_functions + '\n' + setup_functions + '\n' + sync_functions + '\n' + noise_functions
                              + '\n' + noise_reader + '\n' + yc3_main + '\n' + bandlimit_main
                              + '\n' + shader_function(dsp, 'int dyadic_max_lod(') + '\n' + legacy_txrx_frame
                              + '\n' + txrx_frame + '\n' + txrx_main
                              + '\n' + sender_vertex + '\n' + sender_main + '\n' + read_state + main.replace(
                                  'MODE_COUNT', str(sum(len(p['modes']) for p in data['profiles']))),
                              encoding='utf-8')
            for options in ([], ['-DOPTION_CRISPY=1']):
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                result = subprocess.run([str(executable)], input=''.join(cases), text=True,
                                        capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                rows = [tuple(map(float, row.split())) for row in result.stdout.splitlines()]
                self.assertEqual(len(rows), len(expected))
                for index, (row, values, yc_values, working_values) in enumerate(
                        zip(rows, expected, expected_yc, expected_working)):
                    self.assertEqual(row[:12], (1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1))
                    if values is not None:
                        self.assertEqual(row[12:20], values)
                    if yc_values is not None:
                        self.assertAlmostEqual(row[20], float(yc_values[0]), delta=1e-6)
                        self.assertAlmostEqual(row[21], float(yc_values[1]), delta=1.0)
                        self.assertAlmostEqual(row[22], float(yc_values[2]), delta=0.5)
                        self.assertEqual(row[23], yc_values[3])
                    if working_values is not None:
                        self.assertAlmostEqual(row[24], working_values[0], delta=1e-12)
                        self.assertEqual(row[25:28], working_values[1:])
                    if index in boundary_fits:
                        self.assertEqual(row[28], boundary_fits[index])
                    if index in frequency_references:
                        self.assertAlmostEqual(row[29], frequency_references[index], delta=0.001)
                    if index in rate_references:
                        self.assertAlmostEqual(row[30], rate_references[index], delta=1e-5)
                        self.assertAlmostEqual(row[31], rate_references[index] * 4, delta=4e-5)

    def test_display_setup_payload(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        sources = {name: (include / f'{name}.inc').read_text(encoding='utf-8')
                   for name in ('gaussian', 'bandpass', 'region-select', 'modulation',
                                'display-cv-setup', 'display-yc-sharpen-setup')}
        functions = '\n'.join(shader_function(sources[name], signature) for name, signature in (
            ('gaussian', 'float gaussian('),
            ('gaussian', 'float gaussian_sigma('),
            ('gaussian', 'float gaussian_decay_time('),
            ('bandpass', 'float gaussian_inphase_bandpass_gain('),
            ('region-select', 'float region_resolve_525('),
            ('region-select', 'float region_resolve_625('),
            ('region-select', 'float region_display_carrier_mode('),
            ('region-select', 'float region_color_lock('),
            ('region-select', 'float region_display_pal('),
            ('region-select', 'float region_default_decoder_setup('),
            ('region-select', 'float region_resolve_decoder_setup('),
            ('modulation', 'float compute_receiver_subcarrier_freq('),
            ('display-cv-setup', 'vec2 display_cv_setup_sigma('),
            ('display-cv-setup', 'float display_cv_setup_taps('),
            ('display-cv-setup', 'vec4 display_cv_setup_filter('),
            ('display-cv-setup', 'vec4 display_cv_setup_signal('),
            ('display-yc-sharpen-setup', 'vec4 display_yc_sharpen_filters('),
            ('display-yc-sharpen-setup', 'vec4 display_yc_sharpen_params('),
        ))
        sender = (ROOT / 'shaders' / 'send-display-setup.slang').read_text(encoding='utf-8')
        main = shader_function(sender.split('#pragma stage fragment', 1)[1], 'void main()')
        main = main.replace('void main()', 'void render()').replace('receiver.xyz', 'receiver.xyz()')
        caps = {name: designs for name, _, designs in calculate_filter_taps(ROOT)}
        taps = caps['display-cv.slang']['Gaussian']
        sharp_taps = max(caps['display-yc-sharpen-amp.slang'].values())
        harness = r'''
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
using std::ceil; using std::cos; using std::exp; using std::floor;
using std::isinf; using std::isnan; using std::log; using std::max; using std::min; using std::sqrt;
using uint = unsigned int;
struct ivec2 { int x,y; ivec2(int x=0, int y=0) : x(x), y(y) {} };
struct vec2 {
    float x,y;
    explicit vec2(float v=0) : x(v), y(v) {}
    vec2(float x, float y) : x(x), y(y) {}
    explicit vec2(ivec2 v) : x(float(v.x)), y(float(v.y)) {}
};
vec2 operator*(float a, vec2 b) { return vec2(a*b.x,a*b.y); }
vec2 max(vec2 a, vec2 b) { return vec2(max(a.x,b.x),max(a.y,b.y)); }
struct vec3 { float x,y,z; };
struct vec4 {
    float x,y,z,w;
    explicit vec4(float v=0) : x(v), y(v), z(v), w(v) {}
    vec4(float x,float y,float z,float w) : x(x), y(y), z(z), w(w) {}
    vec4(vec2 a,vec2 b) : x(a.x), y(a.y), z(b.x), w(b.y) {}
    vec4(vec3 a,float b) : x(a.x), y(a.y), z(a.z), w(b) {}
    vec3 xyz() const { return {x,y,z}; }
};
const float EPS=1.19209289551e-7f, PI=3.14159265359f, GAUSSIAN_PI=3.14159265359f;
const float GAUSSIAN_EPS=1.19209289551e-7f, FILTER_THRESHOLD_ANALOG=0.01f;
const float DISPLAY_COMPOSITE_FILTER_ATTENUATION_DB=3;
const float SHARPNESS_PRIMARY_BANDWIDTH_HZ=3.0e6f, SHARPNESS_SECONDARY_BANDWIDTH_HZ=2.0e6f;
const float SHARPNESS_ATTEN_DB=40, SHARPNESS_MAX_TAPS=TEST_SHARP_TAP_LIMIT;
const float PAL_M_FSC=3575611, PAL_N_FSC=3582056.25f;
const int DISPLAY_COMPOSITE_MAX_TAPS=TEST_TAP_LIMIT;
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
int Timing=1;
ivec2 timing_size(11,1);
vec4 header(1013,1,0,0), source_signal(0.125f,0,3579545,0), FragColor;
vec3 geometry{100,10,32000000};
vec2 vTexCoord;
struct { vec4 OutputSize=vec4(6,1,0,0); float OriginalFPS, DISPLAY_BANDPASS_WIDTH,
    REGION_SELECT_525, REGION_SELECT_625, DECODER_SETUP, DEBUG_PAL; } config;
#define OPTION_DEBUG
ivec2 textureSize(int, int) { return timing_size; }
bool timing_send_valid(int, vec2 size) { return size.x==11 && size.y==1 && header.x==1013; }
vec4 texelFetch(int, ivec2, int) { return header; }
vec4 timing_send_yc_signal(int) { return source_signal; }
vec3 timing_send_working_geometry(int) { return geometry; }
float timing_send_horizontal_frequency(int) { return 15734.25f; }
'''
        checks = r'''
int main() {
    float carrier, fps, width, region525, region625, pal, debug_pal, setup;
    std::cout << std::setprecision(9);
    while (std::cin >> carrier >> fps >> width >> region525 >> region625 >> pal >> debug_pal >> setup) {
        source_signal.z=carrier;
        source_signal.w=pal;
        config.OriginalFPS=fps; config.DISPLAY_BANDPASS_WIDTH=width;
        config.REGION_SELECT_525=region525; config.REGION_SELECT_625=region625;
        config.DEBUG_PAL=debug_pal; config.DECODER_SETUP=setup;
        for (int record=0; record<6; ++record) {
            vTexCoord=vec2((float(record)+0.5f)/6,0);
            render();
            std::cout << FragColor.x << ' ' << FragColor.y << ' ' << FragColor.z << ' ' << FragColor.w << ' ';
        }
        std::cout << '\n';
    }
    header.x=1012; vTexCoord=vec2(0,0); render();
    if (FragColor.x!=0) return 1;
    header.x=1013; source_signal.z=-1; render();
    if (FragColor.x!=0) return 2;
    source_signal.z=0; geometry.z=0; render();
    if (FragColor.x!=0) return 3;
    geometry.z=32000000; header.y=-1; render();
    if (FragColor.x!=0) return 4;
}
'''
        source_text = (harness.replace('TEST_TAP_LIMIT', str(taps))
                       .replace('TEST_SHARP_TAP_LIMIT', str(sharp_taps)) + functions + '\n' + main + checks)
        source_text = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), source_text)
        cases = [(3579545, 60, 1.3, 0, 0, 0, 0, 0, 1, 0, 0),
                 (3575611, 60, 0.3, 3, 0, 0, 0, 0, 1, 1, 0),
                 (4433618.75, 50, 3, 0, 0, 1, 0, 0, 1, 1, 0),
                 (3579545, 50, 1.3, 0, 0, 0, 1, 2, 0, 1, 1),
                 (0, 60, 1.3, 2, 0, 0, 0, 0, 0, 0, 1)]
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-setup.cpp'
            executable = Path(temp) / 'display-setup'
            source.write_text(source_text, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            result = subprocess.run([str(executable)],
                                    input=''.join(' '.join(map(str, case[:8])) + '\n' for case in cases),
                                    text=True, capture_output=True, check=True)
        rows = [list(map(float, row.split())) for row in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(cases))
        for row, (carrier, _, width, _, _, _, _, _, lock, pal, setup) in zip(rows, cases):
            sigma = 32e6 * math.sqrt(0.3 * math.log(10)) / (2 * math.pi * 0.5e6 * width)
            count = min(2 * math.ceil(sigma * math.sqrt(-2 * math.log(0.01))) + 1, taps)
            omega = 2 * math.pi * carrier / 32e6
            gain = sum(math.exp(-((k - (count - 1) / 2) ** 2) / (2 * sigma ** 2))
                       * math.cos(omega * (k - (count - 1) / 2)) ** 2 for k in range(count))
            self.assertEqual(row[:4], [3, 0, 0, 0])
            self.assertAlmostEqual(row[4], sigma, delta=0.0001)
            self.assertAlmostEqual(row[5], sigma, delta=0.0001)
            self.assertAlmostEqual(row[6], gain, delta=0.0001)
            self.assertAlmostEqual(row[7], gain, delta=0.0001)
            self.assertAlmostEqual(row[8], omega, delta=0.000001)
            self.assertAlmostEqual(row[9], 15734.25, delta=0.001)
            self.assertEqual(row[10:12], [lock, count])
            sharp_sigmas = [math.sqrt(4 * math.log(10)) / (2 * math.pi * bandwidth / 32e6)
                            for bandwidth in (3e6, 2e6)]
            self.assertEqual(row[12], 3e6)
            self.assertEqual(row[14], 8e6)
            for sigma_actual, sigma_expected in zip((row[13], row[15]), sharp_sigmas):
                self.assertAlmostEqual(sigma_actual, sigma_expected, delta=0.00001)
            for index, sigma in zip((16, 18), sharp_sigmas):
                count = min(2 * math.ceil(sigma * math.sqrt(-2 * math.log(0.01))) + 1, sharp_taps)
                gain = sum(math.exp(-((k - (count - 1) / 2) ** 2) / (2 * sigma ** 2))
                           for k in range(count))
                self.assertEqual(row[index], count)
                self.assertAlmostEqual(row[index + 1], gain, delta=0.0001)
            self.assertEqual(row[20], 0.125)
            self.assertAlmostEqual(row[21], carrier, delta=0.5)
            self.assertEqual(row[22:24], [pal, setup])

    def test_display_composite_send_consumer(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'display-cv.slang').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        filter_function = shader_function(fragment, 'vec2 filter_notch_bandpass(')
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render()')
        main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                      'FrameHState empty{};', main, flags=re.DOTALL)
        main = main.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        main = main.replace('filter_design.xy', 'filter_design.xy()').replace(
            'filter_design.zw', 'filter_design.zw()')
        common = (ROOT / 'shaders' / 'include' / 'gaussian.inc').read_text(encoding='utf-8')
        bandpass = (ROOT / 'shaders' / 'include' / 'bandpass.inc').read_text(encoding='utf-8')
        functions = '\n'.join(shader_function(source, signature) for source, signature in (
            (common, 'float gaussian('),
            (bandpass, 'float gaussian_carrier_kernel('),
            (bandpass, 'float gaussian_dc_orthogonal_notch('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::cos; using std::exp; using std::floor;
using std::isinf; using std::isnan; using std::max; using std::min;
struct ivec2 { int x, y; ivec2(int x=0, int y=0) : x(x), y(y) {} };
struct vec2 {
    float x, y;
    vec2(float x=0, float y=0) : x(x), y(y) {}
    explicit vec2(ivec2 v) : x(float(v.x)), y(float(v.y)) {}
};
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x*b.x, a.y*b.y); }
vec2 operator/(vec2 a, vec2 b) { return vec2(a.x/b.x, a.y/b.y); }
vec2 floor(vec2 a) { return vec2(floor(a.x), floor(a.y)); }
struct vec3 { float x, y, z; };
struct vec4 {
    union { float x; float r; }; float y, z, w;
    vec4(float v=0) : x(v), y(v), z(v), w(v) {}
    vec4(float x, float y, float z, float w) : x(x), y(y), z(z), w(w) {}
    vec4(vec2 v, float z, float w) : x(v.x), y(v.y), z(z), w(w) {}
    vec2 xy() const { return vec2(x,y); }
    vec2 zw() const { return vec2(z,w); }
};
bool isnan(vec4 v) { return isnan(v.x)||isnan(v.y)||isnan(v.z)||isnan(v.w); }
bool isinf(vec4 v) { return isinf(v.x)||isinf(v.y)||isinf(v.z)||isinf(v.w); }
bool any(bool v) { return v; }
struct FrameHState { int mode; vec4 pattern; ivec2 exceptions; };
const float EPS=1.19209289551e-7f, PI=3.14159265359f, GAUSSIAN_EPS=1.19209289551e-7f;
const int DISPLAY_COMPOSITE_MAX_TAPS=TEST_TAP_LIMIT;
const int NoiseTxRx=1, Timing=2, DisplaySetup=3;
ivec2 noise_size(8,8), timing_size(11,1), setup_size(6,1);
vec4 records[3], FragColor;
vec2 vTexCoord(0,0), last_input_size;
int fetches=0, comb_fetches=0, exception_count=0;
ivec2 TIMING_RASTER_EXCEPTIONS[1];
struct {
    vec4 OutputSize=vec4(8,8,0,0);
    float COLOR_FILTER_MODE=0, COMB_FILTER_LUMA_ADAPT=0.5f;
    float DISPLAY_COMPOSITE_PREFILTER_BYPASS=0, DISPLAY_NOTCH_BYPASS=0, DISPLAY_BANDPASS_BYPASS=0;
} config;
#define OPTION_DEBUG
ivec2 textureSize(int sampler, int) {
    return sampler==NoiseTxRx ? noise_size : sampler==Timing ? timing_size : setup_size;
}
vec4 texelFetch(int sampler, ivec2 p, int) {
    if (sampler != DisplaySetup || p.x<0 || p.x>2) throw std::runtime_error("wrong setup fetch");
    return records[p.x];
}
bool timing_send_valid(int sampler, vec2 size) { return sampler==Timing && size.x==11 && size.y==1; }
double timing_send_working_width(int) { return 64; }
vec3 timing_send_working_geometry(int) { return {64,8,32000000}; }
FrameHState timing_send_read_frameh(int, vec2, FrameHState) {
    return {1, vec4(0), ivec2(-1,exception_count)};
}
ivec2 timing_send_raster_exception(int) { return ivec2(5,-1); }
bool contract_pixel_texture_fits(vec2 size, float length, float width) {
    return size.x>=width && size.y>=ceil(length/width);
}
vec4 fetch_input_sample(int sampler, vec2 size, float, float, float) {
    if (sampler!=NoiseTxRx) throw std::runtime_error("wrong image alias");
    last_input_size=size; ++fetches; return vec4(0.25f,0,0,1);
}
vec2 raster_position(vec4, ivec2, float, double) { return vec2(0,1); }
vec2 raster_line_range(vec4, ivec2, float, double) { return vec2(0,64); }
float comb_system_phase_shift(float, float) { return 0; }
float comb_phase_offset(float, float, float) { return 0; }
float fetch_comb_line_sample(int sampler, vec2 size, float, vec2, float, float, int) {
    if (sampler!=NoiseTxRx || size.x!=noise_size.x) throw std::runtime_error("wrong comb alias");
    ++comb_fetches; return -0.25f;
}
float comb_point_correlation(float, float) { return 1; }
float smoothstep(float, float, float) { return 1; }
float mix(float a, float b, float t) { return a*(1-t)+b*t; }
'''
        checks = r'''
void require(bool v) { if (!v) throw std::runtime_error("display consumer behavior"); }
bool error() { return FragColor.x==1 && FragColor.y==0 && FragColor.z==1 && FragColor.w==1; }
bool near(float a, float b) { return std::abs(a-b)<0.0001f; }
int main() {
    records[0]=vec4(3,0,0,0);
    records[1]=vec4(2,2,1,1);
    records[2]=vec4(0.7f,15000,1,3);
    config.DISPLAY_COMPOSITE_PREFILTER_BYPASS=1;
    render(); require(near(FragColor.x,0.25f) && FragColor.y==0 && fetches==1);
    require(last_input_size.x==8 && last_input_size.y==8);
    noise_size=ivec2(7,8); render(); require(error());
    noise_size=ivec2(8,8);
    timing_size=ivec2(10,1); render(); require(error());
    timing_size=ivec2(11,1);
    setup_size=ivec2(3,1); render(); require(error());
    setup_size=ivec2(6,1);
    records[0].x=0; render(); require(error());
    records[0].x=3;
    exception_count=2; render(); require(error());
    exception_count=1; render(); require(!error() && TIMING_RASTER_EXCEPTIONS[0].x==5);
    exception_count=0;
    config.DISPLAY_COMPOSITE_PREFILTER_BYPASS=0;
    config.DISPLAY_BANDPASS_BYPASS=1;
    render(); require(near(FragColor.x,0.25f) && FragColor.y==0);
    config.DISPLAY_BANDPASS_BYPASS=0;
    config.DISPLAY_NOTCH_BYPASS=1;
    render(); require(near(FragColor.x,0.25f) && FragColor.y>0);
    config.COLOR_FILTER_MODE=1;
    render(); require(near(FragColor.x,0) && near(FragColor.y,0.25f) && comb_fetches==1);
    records[2].z=0;
    render(); require(near(FragColor.x,0.25f) && FragColor.y==0 && comb_fetches==1);
    records[1].x=std::numeric_limits<float>::quiet_NaN();
    render(); require(error());
    records[1].x=2; records[1].z=0;
    render(); require(error());
    records[1].z=1; records[1].w=0;
    render(); require(error());
    records[1].w=1; records[2].w=DISPLAY_COMPOSITE_MAX_TAPS+2;
    render(); require(error());
}
'''
        taps = next(designs['Gaussian'] for name, _, designs in calculate_filter_taps(ROOT)
                    if name == 'display-cv.slang')
        source_text = (harness.replace('TEST_TAP_LIMIT', str(taps)) + functions
                       + '\n' + filter_function + '\n' + main + checks)
        source_text = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), source_text)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-cv.cpp'
            executable = Path(temp) / 'display-cv'
            source.write_text(source_text, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_display_sharpener_matches_legacy(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        sources = {name: (include / f'{name}.inc').read_text(encoding='utf-8')
                   for name in ('gaussian', 'bandpass', 'decibel', 'display-yc-sharpen-setup')}
        functions = '\n'.join(shader_function(sources[name], signature) for name, signature in (
            ('gaussian', 'float gaussian('),
            ('gaussian', 'float gaussian_sigma('),
            ('gaussian', 'float gaussian_decay_time('),
            ('bandpass', 'float gaussian_carrier_kernel('),
            ('decibel', 'float db_to_linear('),
            ('display-yc-sharpen-setup', 'vec4 display_yc_sharpen_filters('),
            ('display-yc-sharpen-setup', 'vec4 display_yc_sharpen_params('),
        ))
        fragments = []
        for name, suffix in (('legacy-display-yc-sharpen-amp', 'legacy'),
                             ('display-yc-sharpen-amp', 'send')):
            shader = (ROOT / 'shaders' / f'{name}.slang').read_text(encoding='utf-8')
            fragment = shader.split('#pragma stage fragment', 1)[1]
            amp = shader_function(fragment, 'vec4 apply_display_yc_amp(')
            main = shader_function(fragment, 'void main()').replace('void main()', f'void render_{suffix}()')
            text = (amp + '\n' + main).replace('apply_display_yc_amp', f'apply_amp_{suffix}')
            text = text.replace('config.SourceSize.xy', 'config.SourceSize.xy()').replace(
                'config.OutputSize.xy', 'config.OutputSize.xy()').replace('center_sample.gba', 'center_sample.gba()')
            if suffix == 'legacy':
                text = text.replace('USER_SHARPNESS', 'config.USER_SHARPNESS')
                text = text.replace('DEBUG_SHARPEN_BYPASS', 'config.DEBUG_SHARPEN_BYPASS')
            fragments.append(text)
        caps = {name: designs for name, _, designs in calculate_filter_taps(ROOT)}
        sharp_taps = max(caps['display-yc-sharpen-amp.slang'].values())
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::abs; using std::ceil; using std::cos; using std::exp; using std::floor;
using std::isinf; using std::isnan; using std::log; using std::max; using std::min; using std::sqrt;
struct ivec2 { int x,y; ivec2(int x=0, int y=0) : x(x), y(y) {} };
struct vec2 {
    float x,y;
    vec2(float x=0, float y=0) : x(x), y(y) {}
    explicit vec2(ivec2 v) : x(float(v.x)), y(float(v.y)) {}
};
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x*b.x,a.y*b.y); }
vec2 floor(vec2 a) { return vec2(floor(a.x),floor(a.y)); }
struct vec3 { float x,y,z; };
struct vec4 {
    union { float x; float r; }; union { float y; float g; };
    union { float z; float b; }; union { float w; float a; };
    explicit vec4(float v=0) : x(v), y(v), z(v), w(v) {}
    vec4(float x,float y,float z,float w) : x(x), y(y), z(z), w(w) {}
    vec4(float x,vec3 v) : x(x), y(v.x), z(v.y), w(v.z) {}
    vec2 xy() const { return vec2(x,y); }
    vec3 gba() const { return {g,b,a}; }
};
bool isnan(vec4 v) { return isnan(v.x)||isnan(v.y)||isnan(v.z)||isnan(v.w); }
bool isinf(vec4 v) { return isinf(v.x)||isinf(v.y)||isinf(v.z)||isinf(v.w); }
bool any(bool v) { return v; }
float clamp(float x,float lo,float hi) { return max(lo,min(hi,x)); }
float mix(float a,float b,float t) { return a*(1-t)+b*t; }
const float EPS=1.19209289551e-7f, PI=3.14159265359f, GAUSSIAN_PI=3.14159265359f;
const float GAUSSIAN_EPS=1.19209289551e-7f, DECIBEL_LN10=2.30258509299f;
const float FILTER_THRESHOLD_ANALOG=0.01f, SHARPNESS_ATTEN_DB=40;
const float SHARPNESS_PRIMARY_BANDWIDTH_HZ=3e6f, SHARPNESS_SECONDARY_BANDWIDTH_HZ=2e6f;
const int SHARPEN_MAX_TAPS=TEST_SHARP_TAP_LIMIT;
const float SHARPNESS_MAX_TAPS=float(SHARPEN_MAX_TAPS);
const int Source=1, Timing=2, DisplaySetup=3;
ivec2 timing_size(11,1), setup_size(6,1);
vec4 records[5], FragColor, sharpness_filters, sharpness_params;
vec2 vTexCoord, ComponentGain;
float Fs=32000000, DataLength=64, StorageWidth=8, TextureFits=1;
struct {
    vec4 SourceSize=vec4(8,8,0,0), OutputSize=vec4(8,8,0,0);
    float USER_SHARPNESS=50, DISPLAY_GAIN_Y=2, DISPLAY_GAIN_C=-3;
    float DISPLAY_BIAS_Y=1, DISPLAY_BIAS_C=-2, DEBUG_SHARPEN_BYPASS=0;
} config;
ivec2 textureSize(int sampler,int) { return sampler==Timing ? timing_size : setup_size; }
bool timing_send_valid(int sampler,vec2 size) { return sampler==Timing && size.x==11 && size.y==1; }
vec3 timing_send_working_geometry(int) { return {DataLength,StorageWidth,Fs}; }
vec4 texelFetch(int sampler,ivec2 p,int) {
    if (sampler==Timing) return vec4(1013,1,0,0);
    if (sampler==DisplaySetup && p.x>=0 && p.x<5) return records[p.x];
    throw std::runtime_error("incorrect sampler");
}
bool contract_pixel_texture_fits(vec2 size,float length,float width) {
    return size.x>=width && size.y>=ceil(ceil(length)/width);
}
vec4 fetch_input_sample(int sampler,vec2 size,float index,float width,float limit) {
    if (sampler!=Source || size.x!=config.SourceSize.x || width!=StorageWidth || limit!=ceil(DataLength)-1)
        throw std::runtime_error("incorrect source geometry");
    index=clamp(index,0,limit);
    return vec4(0.3f+0.1f*cos(index*0.7f),0.2f,0.1f,1);
}
'''
        checks = r'''
void require(bool v) { if (!v) throw std::runtime_error("sharpener parity"); }
bool near(float a,float b) { return std::abs(a-b)<0.00001f; }
bool error() { return FragColor.x==1 && FragColor.y==0 && FragColor.z==1 && FragColor.w==1; }
int main() {
    records[0]=vec4(3,0,0,0);
    records[3]=sharpness_filters=display_yc_sharpen_filters(Fs);
    records[4]=sharpness_params=display_yc_sharpen_params(sharpness_filters);
    for (float lock : {0.0f,1.0f}) {
        records[2]=vec4(0,0,lock,0);
        ComponentGain=vec2(db_to_linear(config.DISPLAY_GAIN_Y),db_to_linear(config.DISPLAY_GAIN_C)*lock);
        for (float sharpness : {0.0f,25.0f,50.0f,75.0f,100.0f}) {
            config.USER_SHARPNESS=sharpness;
            for (float bypass : {0.0f,1.0f}) {
                config.DEBUG_SHARPEN_BYPASS=bypass;
                for (int index : {0,7,20,63}) {
                    vTexCoord=vec2((float(index%8)+0.5f)/8,(float(index/8)+0.5f)/8);
                    render_legacy(); vec4 old=FragColor;
                    render_send();
                    require(near(old.r,FragColor.r) && near(old.g,FragColor.g)
                        && near(old.b,FragColor.b) && near(old.a,FragColor.a));
                }
            }
        }
    }
    config.SourceSize.x=7; TextureFits=0;
    render_legacy(); require(error()); render_send(); require(error());
    config.SourceSize.x=8; TextureFits=1;
    timing_size.x=10; render_send(); require(error()); timing_size.x=11;
    setup_size.x=5; render_send(); require(error()); setup_size.x=6;
    records[0].x=2; render_send(); require(error()); records[0].x=3;
#ifndef OPTION_CRISPY
#ifdef OPTION_DEBUG
    config.DEBUG_SHARPEN_BYPASS=0;
#endif
    records[4].y=0; render_send(); require(error());
    records[4]=sharpness_params; records[4].x=SHARPEN_MAX_TAPS+2;
    render_send(); require(error());
#endif
}
'''
        source_text = (harness.replace('TEST_SHARP_TAP_LIMIT', str(sharp_taps))
                       + functions + '\n' + '\n'.join(fragments) + checks)
        source_text = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), source_text)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-sharpener.cpp'
            executable = Path(temp) / 'display-sharpener'
            source.write_text(source_text, encoding='utf-8')
            for options in ([], ['-DOPTION_DEBUG=1'], ['-DOPTION_CRISPY=1'],
                            ['-DOPTION_DEBUG=1', '-DOPTION_CRISPY=1']):
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_display_demod_matches_legacy(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        fragments = []
        for name, suffix in (('legacy-display-yc-demod', 'legacy'), ('display-yc-demod', 'send')):
            shader = (ROOT / 'shaders' / f'{name}.slang').read_text(encoding='utf-8')
            main = shader_function(shader.split('#pragma stage fragment', 1)[1], 'void main()')
            main = main.replace('void main()', f'void render_{suffix}()')
            main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                          'FrameHState empty = {0, vec4(0), ivec2(0, 0)};', main, flags=re.DOTALL)
            main = main.replace('config.OutputSize.xy', 'config.OutputSize.xy()').replace(').rg;', ').rg();')
            if suffix == 'legacy':
                for symbol, value in (('DISPLAY_SVIDEO_DEMOD_BYPASS', 'config.DISPLAY_SVIDEO_DEMOD_BYPASS'),
                                      ('DECODER_SETUP', 'decoder_setup'),
                                      ('PAL_DECODER_MODE', 'config.PAL_DECODER_MODE'),
                                      ('USER_COLOR', 'config.USER_COLOR'), ('USER_TINT', 'config.USER_TINT'),
                                      ('CORRELATION', 'config.CORRELATION'),
                                      ('COMB_ADJUST_X', 'config.COMB_ADJUST_X')):
                    main = re.sub(r'(?<![\w.])' + symbol + r'\b', value, main)
            fragments.append(main)
        color = (ROOT / 'shaders' / 'include' / 'color.inc').read_text(encoding='utf-8')
        color_function = shader_function(color, 'vec3 yuv_to_ybr(')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::abs; using std::ceil; using std::cos; using std::floor;
using std::isinf; using std::isnan; using std::max; using std::sin;
struct ivec2 { int x,y; ivec2(int x=0,int y=0) : x(x),y(y) {} };
struct vec2 {
    union { float x; float r; }; union { float y; float g; };
    vec2(float x=0,float y=0) : x(x),y(y) {}
    explicit vec2(ivec2 v) : x(float(v.x)),y(float(v.y)) {}
};
vec2 operator*(vec2 a,vec2 b) { return vec2(a.x*b.x,a.y*b.y); }
vec2 operator*(float a,vec2 b) { return vec2(a*b.x,a*b.y); }
vec2 operator*(vec2 a,float b) { return b*a; }
vec2 operator+(vec2 a,vec2 b) { return vec2(a.x+b.x,a.y+b.y); }
vec2 mix(vec2 a,vec2 b,float t) { return (1-t)*a+t*b; }
float mix(float a,float b,float t) { return (1-t)*a+t*b; }
float mod(float a,float b) { return a-b*floor(a/b); }
struct vec3 {
    union { float x; float r; }; union { float y; float g; }; union { float z; float b; };
    vec3(float x=0,float y=0,float z=0) : x(x),y(y),z(z) {}
    vec3(float x,vec2 v) : x(x),y(v.x),z(v.y) {}
};
struct vec4 {
    union { float x; float r; }; union { float y; float g; };
    union { float z; float b; }; union { float w; float a; };
    explicit vec4(float v=0) : x(v),y(v),z(v),w(v) {}
    vec4(float x,float y,float z,float w) : x(x),y(y),z(z),w(w) {}
    vec4(vec3 v,float a) : x(v.x),y(v.y),z(v.z),w(a) {}
    vec2 xy() const { return vec2(x,y); }
    vec2 rg() const { return vec2(r,g); }
};
bool isnan(vec4 v) { return isnan(v.x)||isnan(v.y)||isnan(v.z)||isnan(v.w); }
bool isinf(vec4 v) { return isinf(v.x)||isinf(v.y)||isinf(v.z)||isinf(v.w); }
bool any(bool v) { return v; }
struct FrameHState { int mode; vec4 pattern; ivec2 exceptions; };
const float PI=3.14159265359f;
const int Source=1,Timing=2,DisplaySetup=3;
ivec2 timing_size(11,1),setup_size(6,1),TIMING_RASTER_EXCEPTIONS[1];
vec4 records[6],FragColor,vRasterPattern;
ivec2 vRasterExceptions(-1,0);
vec2 vTexCoord;
double FrameWidth=64;
float DataLength=64,StorageWidth=8,TextureFits=1,Fs=32000000,Fsc=3579545;
float InitialSubcarrierPhaseFrac=0.125f,HorizontalFrequency=15734.25f,DecoderPal=0,ColorLock=1,decoder_setup=0;
int exception_count=0, comb_calls=0;
struct { vec4 OutputSize=vec4(8,8,0,0); float PAL_DECODER_MODE=0,USER_COLOR=50,USER_TINT=0;
    float DISPLAY_SVIDEO_DEMOD_BYPASS=0,CORRELATION=0.5f,COMB_ADJUST_X=0; } config;
ivec2 textureSize(int sampler,int) { return sampler==Timing ? timing_size : setup_size; }
bool timing_send_valid(int sampler,vec2 size) { return sampler==Timing && size.x==11 && size.y==1; }
vec4 texelFetch(int sampler,ivec2 p,int) {
    if (sampler!=DisplaySetup || p.x<0 || p.x>=6) throw std::runtime_error("incorrect setup sampler");
    return records[p.x];
}
vec3 timing_send_working_geometry(int) { return vec3(DataLength,StorageWidth,Fs); }
double timing_send_working_width(int) { return FrameWidth; }
FrameHState timing_send_read_frameh(int,vec2,FrameHState) {
    return {1,vRasterPattern,ivec2(-1,exception_count)};
}
ivec2 timing_send_raster_exception(int) { return ivec2(5,-1); }
bool contract_pixel_texture_fits(vec2 size,float length,float width) {
    return size.x>=width && size.y>=ceil(ceil(length)/width);
}
vec4 fetch_input_sample(int sampler,vec2 size,float index,float width,float limit) {
    if (sampler!=Source || size.x!=8 || width!=8 || limit!=63) throw std::runtime_error("incorrect source");
    return vec4(0.35f+0.001f*index,0.2f,0,1);
}
vec4 texture(int sampler,vec2) {
    if (sampler!=Source) throw std::runtime_error("incorrect bypass source");
    return vec4(0.4f,0.2f,0.1f,1);
}
float carrier_phase(float index,float carrier,float fs,float initial) {
    return mod(index*carrier/fs+initial,1);
}
vec2 raster_position(vec4,ivec2,float index,double) { return vec2(mod(index,8),floor(index/8)); }
vec2 raster_line_range(vec4,ivec2,float line,double) { return vec2(line*8,8); }
float comb_system_phase_shift(float carrier,float horizontal) { return carrier/horizontal; }
float comb_phase_offset(float target,float shift,float step) { return (target-shift)/step; }
float fetch_comb_line_sample(int sampler,vec2,float,vec2,float,float,int channel) {
    if (sampler!=Source || channel!=1) throw std::runtime_error("incorrect comb source");
    ++comb_calls; return -0.1f;
}
float normalize_phase(float phase) { return mod(phase,2*PI); }
float smoothstep(float lo,float hi,float x) {
    float t=max(0.0f,std::min(1.0f,(x-lo)/(hi-lo)));
    return t*t*(3-2*t);
}
float comb_point_correlation(float a,float b) { return abs(a+b); }
'''
        checks = r'''
void require(bool v) { if (!v) throw std::runtime_error("demod parity"); }
bool near(float a,float b) { return abs(a-b)<0.00001f; }
bool error() { return FragColor.x==1 && FragColor.y==0 && FragColor.z==1 && FragColor.w==1; }
int main() {
    records[0]=vec4(3,0,0,0);
    for (float lock : {0.0f,1.0f}) for (float pal : {0.0f,1.0f})
    for (float setup : {0.0f,1.0f}) for (float mode : {0.0f,1.0f,2.0f})
    for (float bypass : {0.0f,1.0f}) for (int index : {0,7,8,39,63}) {
        ColorLock=lock; DecoderPal=pal; decoder_setup=setup;
        config.PAL_DECODER_MODE=mode; config.DISPLAY_SVIDEO_DEMOD_BYPASS=bypass;
        config.USER_TINT=23; config.USER_COLOR=43;
        records[2]=vec4(0,HorizontalFrequency,lock,0);
        records[5]=vec4(InitialSubcarrierPhaseFrac,Fsc,pal,setup);
        vTexCoord=vec2((float(index%8)+0.5f)/8,(float(index/8)+0.5f)/8);
        render_legacy(); vec4 old=FragColor; render_send();
        require(near(old.r,FragColor.r) && near(old.g,FragColor.g)
            && near(old.b,FragColor.b) && near(old.a,FragColor.a));
    }
    config.DISPLAY_SVIDEO_DEMOD_BYPASS=0;
    timing_size.x=10; render_send(); require(error()); timing_size.x=11;
    setup_size.x=5; render_send(); require(error()); setup_size.x=6;
    records[0].x=2; render_send(); require(error()); records[0].x=3;
    exception_count=2; render_send(); require(error());
    exception_count=1; render_send(); require(!error() && TIMING_RASTER_EXCEPTIONS[0].x==5);
    exception_count=0;
    records[5].x=std::numeric_limits<float>::quiet_NaN(); render_send(); require(error());
    records[5].x=InitialSubcarrierPhaseFrac;
    config.OutputSize.x=7; render_send(); require(error());
}
'''
        source_text = harness + color_function + '\n' + '\n'.join(fragments) + checks
        source_text = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), source_text)
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-demod.cpp'
            executable = Path(temp) / 'display-demod'
            source.write_text(source_text, encoding='utf-8')
            for options in ([], ['-DOPTION_DEBUG=1']):
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_display_component_timing_geometry_matches_profiles(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        raster = (include / 'raster-mapping.inc').read_text(encoding='utf-8')
        component = (include / 'display-component-timing.inc').read_text(encoding='utf-8')
        output_width = (include / 'display-output-width.inc').read_text(encoding='utf-8')
        functions = '\n'.join(
            [shader_function(contract, signature) for signature in (
                'float contract_data_length(', 'double contract_working_frame_width(',
                'double contract_output_frame_width(')]
            + [shader_function(raster, signature) for signature in (
                'float raster_clock_start(', 'vec2 raster_line_range(')]
            + [shader_function(output_width, 'double display_component_output_width(')]
            + [shader_function(component, signature) for signature in (
                'float display_component_output_length(',
                'float display_component_max_line_clocks(', 'bool display_component_presentation_fits(')]
        ).replace('TIMING_RASTER_EXCEPTIONS', 'SEND_EXCEPTIONS')
        functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions)
        catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode_count = sum(len(profile['modes']) for profile in catalog['profiles'])
        checks = r'''
int main() {
    for (int mode = 0; mode <= MODE_COUNT; ++mode)
    for (float height : {224.0f, 240.0f, 480.0f, 576.0f})
    for (uint frame : {0u, 1u, 2u, 17u})
    for (float reverse : {0.0f, 1.0f}) {
        vec4 pattern;
        ivec2 span;
        timing_profile_raster_descriptor(mode, height, frame, reverse, pattern, span);
        if (span.y > 1) throw std::runtime_error("unsupported exception span");
        if (span.y == 1) {
            SEND_EXCEPTIONS[0] = TIMING_RASTER_EXCEPTIONS[span.x];
            span.x = 0;
        }
        float base = contract_frame_width(mode);
        float field = contract_frame_height(mode, height, frame, reverse);
        double input = contract_working_frame_width(mode, 32);
        double output = display_component_output_width(input);
        double expected_width = contract_output_frame_width(mode, 32, 16);
        if (output != expected_width) throw std::runtime_error("output width mismatch");
        float length = display_component_output_length(field, base, output, pattern, span);
        float expected_length = max(timing_profile_storage_length(mode, height, frame, reverse,
            expected_width, contract_data_length(expected_width, field)), 1.0f);
        if (length != expected_length) {
            std::cerr << "mode " << mode << " height " << height << " frame " << frame
                      << " reverse " << reverse << " length " << length << " expected " << expected_length << '\n';
            throw std::runtime_error("output length mismatch");
        }
        float maximum = display_component_max_line_clocks(field, base, pattern, span);
        float required = float(ceil(double(maximum)*output/double(base)));
        for (float width : {required-1, required, required+1})
        for (float out_height : {ceil(field)-1, ceil(field), ceil(field)+1}) {
            vec2 size(width, out_height);
            bool actual = display_component_presentation_fits(field, base, output, pattern, span, size);
            bool expected = timing_profile_presentation_fits(mode, height, frame, reverse,
                expected_width, base, field, size);
            if (actual != expected) {
                std::cerr << "mode " << mode << " height " << height << " frame " << frame
                          << " reverse " << reverse << " extent " << width << 'x' << out_height << '\n';
                throw std::runtime_error("presentation capacity mismatch");
            }
        }
    }
}
'''.replace('MODE_COUNT', str(mode_count))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-component-timing.cpp'
            executable = Path(temp) / 'display-component-timing'
            source.write_text(CPP_HEADER + '\n#include <stdexcept>\n' + cpp_shader_source()
                              + '\nivec2 SEND_EXCEPTIONS[1];\n' + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_beam_timing_geometry_matches_profiles(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        state_source = (include / 'frameh-state.inc').read_text(encoding='utf-8')
        legacy = (include / 'beam-frame.inc').read_text(encoding='utf-8')
        render = (include / 'beam-render.inc').read_text(encoding='utf-8')
        output_width = (include / 'display-output-width.inc').read_text(encoding='utf-8')
        beam = (ROOT / 'shaders' / 'beam.slang').read_text(encoding='utf-8')
        state = re.search(r'struct FrameHState\s*\{[^}]*\};', state_source).group()
        frame = re.search(r'struct BeamFrame\s*\{[^}]*\};', beam).group()
        functions = '\n'.join(
            [shader_function(contract, signature) for signature in (
                'float contract_data_length(', 'float contract_pixel_packed_width(',
                'double contract_working_frame_width(', 'double contract_output_frame_width(')]
            + [state, shader_function(state_source, 'FrameHState frameh_legacy_state(')]
            + [shader_function(render, 'vec2 active_center_offset('),
               shader_function(output_width, 'double display_component_output_width('),
               shader_function(legacy, 'void beam_frame('), frame,
               shader_function(beam, 'BeamFrame beam_frame_from_timing(')]
        )
        functions = re.sub(r'\bout (float|vec2)\s+(\w+)', r'\1& \2', functions)
        functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions)
        header = CPP_HEADER.replace('    explicit vec2(float value)',
                                    '    vec2() = default;\n    explicit vec2(float value)')
        catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode_count = sum(len(profile['modes']) for profile in catalog['profiles'])
        checks = r'''
int main() {
    for (int mode=0; mode<=MODE_COUNT; ++mode)
    for (float width : {256.0f, 282.0f, 320.0f, 640.0f})
    for (float height : {223.0f, 224.0f, 225.0f, 479.0f, 480.0f, 481.0f, 576.0f})
    for (uint count : {0u, 1u})
    for (float reverse : {0.0f, 1.0f})
    for (float source_height : {240.0f, 625.0f, 1252.0f})
    for (float aspect : {0.0f, 1.0f, 2.0f, 3.0f}) {
        vec4 original(width, height, 0, 0), source(1024, source_height, 0, 0);
        FrameHState s=frameh_legacy_state(mode, vec2(width,height), count, reverse);
        float active_top=mode>0 ? timing_profile_active_top(mode,
            height/(s.interlaced>0.5f ? 2.0f : 1.0f), timing_profile_top_blank_lines(mode,0)) : 0;
        double working_width=contract_working_frame_width(mode,32);
        BeamFrame actual=beam_frame_from_timing(vec4(1013,float(mode),s.width,s.height),
            vec4(s.interlaced,s.field,s.clocks,s.factor),vec4(0,0,0,s.full_height),
            s.placement,working_width,active_top,original,source,aspect);
        float mask,ow,oh,fh,il,output_width,output_height;
        vec2 center;
        beam_frame(mode,original,source,count,reverse,32,16,aspect,
            mask,ow,oh,fh,il,output_width,output_height,center);
        if (actual.mask_aspect!=mask || actual.original_width!=ow || actual.original_height!=oh
            || actual.full_height!=fh || actual.interlaced!=il || actual.output_width!=output_width
            || actual.output_height!=output_height || actual.active_center.x!=center.x
            || actual.active_center.y!=center.y) {
            std::cerr << "mode " << mode << " size " << width << "x" << height
                      << " frame " << count << " reverse " << reverse << '\n';
            throw std::runtime_error("beam timing geometry mismatch");
        }
    }
}
'''.replace('MODE_COUNT', str(mode_count))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'beam-timing.cpp'
            executable = Path(temp) / 'beam-timing'
            source.write_text(header + cpp_shader_source() + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_beam_fragment_validates_and_routes_timing(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        beam = (ROOT / 'shaders' / 'beam.slang').read_text(encoding='utf-8')
        timing = (include / 'timing-send.inc').read_text(encoding='utf-8')
        render = (include / 'beam-render.inc').read_text(encoding='utf-8')
        output_width = (include / 'display-output-width.inc').read_text(encoding='utf-8')
        frame = re.search(r'struct BeamFrame\s*\{[^}]*\};', beam).group()
        functions = '\n'.join(
            [shader_function(timing, signature) for signature in (
                'bool timing_send_valid(', 'vec4 timing_send_encode_double(',
                'double timing_send_decode_double(', 'vec3 timing_send_working_geometry(',
                'float timing_send_beam_active_top(')]
            + [shader_function(render, 'vec2 active_center_offset('),
               shader_function(output_width, 'double display_component_output_width('), frame,
               shader_function(beam, 'BeamFrame beam_frame_from_timing('),
               shader_function(beam, 'bool beam_valid_width_chunk(')]
        ).replace('sampler2D', 'int').replace('.xyz;', '.xyz();')
        fragment = shader_function(beam.split('#pragma stage fragment', 1)[1], 'void main()')
        functions += '\n' + fragment.replace('void main()', 'void render_beam()').replace(
            'vec2(textureSize(Timing, 0))', 'timing_size')
        functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions)
        header = CPP_HEADER.replace('    explicit vec2(float value)',
                                    '    vec2() = default;\n    explicit vec2(float value)')
        header = header.replace(
            '    float x, y, z, w;\n    vec4() = default;',
            '    float x, y, z, w;\n    vec3 xyz() const { return vec3(x,y,z); }\n'
            '    vec4() = default;')
        prelude = r'''
#include <cstdint>
#include <cstring>
#include <stdexcept>
using std::isnan;
const float DSP_SD_WORKING_FS=32000000;
const int Source=1,Timing=2;
vec2 timing_size(11,1),vTexCoord(0.25f,0.75f);
vec4 records[11],FragColor;
struct uvec2 { uint x,y; uvec2(uint a,uint b):x(a),y(b) {} };
uvec2 unpackDouble2x32(double value) {
    uint64_t bits; std::memcpy(&bits,&value,sizeof(bits)); return uvec2(uint(bits),uint(bits>>32));
}
double packDouble2x32(uvec2 words) {
    uint64_t bits=uint64_t(words.x)|(uint64_t(words.y)<<32);
    double value; std::memcpy(&value,&bits,sizeof(value)); return value;
}
vec4 texelFetch(int sampler,ivec2 pos,int) {
    if (sampler!=Timing || pos.x<0 || pos.x>=11 || pos.y!=0)
        throw std::runtime_error("wrong timing sampler");
    return records[pos.x];
}
struct BeamGeometry {
    float angle,magnetic,hsize,vsize,hpos,vpos,toggle,underscan,trapezoid,corner,sh,sv;
    BeamGeometry(float a,float b,float c,float d,float e,float f,float g,float h,float i,float j,float k,float l)
        : angle(a),magnetic(b),hsize(c),vsize(d),hpos(e),vpos(f),toggle(g),underscan(h),
          trapezoid(i),corner(j),sh(k),sv(l) {}
};
struct {
    vec4 SourceSize,OriginalSize;
    float OriginalAspect,ASPECT,DEFLECTION_ANGLE,MAGNETIC_CORRECTION,USER_H_SIZE,USER_V_SIZE,
        USER_H_POS,USER_V_POS,USER_UNDERSCAN_TOGGLE,UNDERSCAN,TRAPEZOIDAL_CORRECTION,
        CORNER_CORRECTION,S_CORRECTION_H,S_CORRECTION_V,BEAM_BLOOM,BEAM_FOCUS,
        GEOMETRY_BYPASS,BEAM_FILTER_TYPE;
} config;
int render_calls=0;
vec4 beam_render(int sampler,vec4 source,vec4 original,float aspect,vec2 coord,float mask,
    float width,float height,float full,float interlace,float out_width,float out_height,
    vec2 center,BeamGeometry beam,float bloom,float focus,float bypass,float filter) {
    ++render_calls;
    if (sampler!=Source || source.x!=1024 || source.y!=626 || original.x!=256 || original.y!=224
        || aspect!=1.25f || coord.x!=0.25f || coord.y!=0.75f || mask!=16.0f/9
        || width!=341 || height!=262 || full!=262 || interlace!=0
        || out_width!=1000 || out_height!=524 || center.x!=0 || center.y!=0
        || beam.angle!=11 || beam.sv!=12 || bloom!=13 || focus!=14)
        throw std::runtime_error("wrong beam render arguments");
#ifdef OPTION_DEBUG
    if (bypass!=1 || filter!=2) throw std::runtime_error("wrong beam debug controls");
#else
    if (bypass!=0 || filter!=0) throw std::runtime_error("debug controls enabled");
#endif
    return vec4(0.1f,0.2f,0.3f,1);
}
'''
        checks = r'''
void require(bool ok) { if (!ok) throw std::runtime_error("beam fragment mismatch"); }
bool error() { return FragColor.x==1 && FragColor.y==0 && FragColor.z==1 && FragColor.w==1; }
int main() {
    config.SourceSize=vec4(1024,626,0,0); config.OriginalSize=vec4(256,224,0,0);
    config.OriginalAspect=1.25f; config.ASPECT=1; config.DEFLECTION_ANGLE=11;
    config.S_CORRECTION_V=12; config.BEAM_BLOOM=13; config.BEAM_FOCUS=14;
    config.GEOMETRY_BYPASS=1; config.BEAM_FILTER_TYPE=2;
    records[0]=vec4(1013,1,1364,262);
    records[1]=vec4(0,0,0,4); records[2]=vec4(0,0,0,262);
    records[3]=vec4(170,0,0,0); records[6]=vec4(0,0,0,19);
    records[8]=timing_send_encode_double(2000); records[9]=vec4(0,0,32000000,0);
    render_beam(); require(render_calls==1 && FragColor.x==0.1f);
    auto invalid=[]() { render_beam(); require(error() && render_calls==1); };
    timing_size.x=10; invalid(); timing_size.x=11;
    records[0].x=1012; invalid(); records[0].x=1013;
    records[0].y=0.5f; invalid(); records[0].y=1;
    records[0].z=0; invalid(); records[0].z=1364;
    records[0].w=std::numeric_limits<float>::quiet_NaN(); invalid(); records[0].w=262;
    records[2].w=std::numeric_limits<float>::infinity(); invalid(); records[2].w=262;
    records[1].x=2; invalid(); records[1].x=0;
    records[1].w=0; invalid(); records[1].w=4;
    records[3].x=std::numeric_limits<float>::infinity(); invalid(); records[3].x=170;
    records[6].w=std::numeric_limits<float>::quiet_NaN(); invalid(); records[6].w=19;
    records[9].z=16000000; invalid(); records[9].z=32000000;
    vec4 valid=records[8];
    records[8].x=-1; invalid(); records[8]=valid;
    records[8].y=0.5f; invalid(); records[8]=valid;
    records[8].z=65536; invalid(); records[8]=valid;
    records[8].w=std::numeric_limits<float>::quiet_NaN(); invalid();
    records[8]=timing_send_encode_double(0); invalid();
    records[8]=timing_send_encode_double(std::numeric_limits<double>::infinity()); invalid();
    records[8]=timing_send_encode_double(std::numeric_limits<double>::quiet_NaN()); invalid();
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'beam-fragment.cpp'
            executable = Path(temp) / 'beam-fragment'
            source.write_text(header + prelude + functions + checks, encoding='utf-8')
            for options in ([], ['-DOPTION_DEBUG=1']):
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_display_component_fragment_uses_timing_and_source(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'display-ybr-filter.slang').read_text(encoding='utf-8')
        main = shader_function(shader.split('#pragma stage fragment', 1)[1], 'void main()')
        main = main.replace('void main()', 'void render()')
        main = re.sub(r'FrameHState empty = FrameHState\(.*?\);',
                      'FrameHState empty{};', main, flags=re.DOTALL)
        main = main.replace('vec2(textureSize(Timing, 0))', 'mock_timing_size')
        main = main.replace('config.SourceSize.xy', 'config.SourceSize').replace(
            'config.OutputSize.xy', 'config.OutputSize')
        main = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                      lambda match: match.group(1) + ('' if match.group(2) else 'f'), main)
        frameh = (ROOT / 'shaders' / 'include' / 'frameh-state.inc').read_text(encoding='utf-8')
        state = re.search(r'struct FrameHState\s*\{[^}]*\};', frameh).group()
        harness = r'''
#include <stdexcept>
using std::isnan;
struct KaiserFilter { float fc_norm, taps, beta, gain; };
struct PolyphaseFilter { float Delta; explicit PolyphaseFilter(float delta) : Delta(delta) {} };
bool isnan(vec4 v) { return isnan(v.x)||isnan(v.y)||isnan(v.z)||isnan(v.w); }
bool isinf(vec4 v) { return isinf(v.x)||isinf(v.y)||isinf(v.z)||isinf(v.w); }
bool any(bool v) { return v; }
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x*b.x,a.y*b.y); }
const float EPS=1.1920929e-7f, DSP_SD_WORKING_FS=32000000, DSP_SD_OUTPUT_FS=16000000;
const vec3 RGB_TO_Y_601(0.299f,0.587f,0.114f);
const int Source=1,Timing=2;
vec2 mock_timing_size(11,1),vTexCoord(0.25f,0.5f);
vec4 FragColor;
ivec2 TIMING_RASTER_EXCEPTIONS[1];
FrameHState payload;
KaiserFilter yfilt{0.1f,9,2,1},cfilt{0.2f,11,2,1};
double input_width=2000.5;
vec3 geometry(500000,1024,32000000);
float version=1013,pixel_rate=20000000;
int sample_calls=0;
struct { vec2 SourceSize=vec2(1024,1024),OutputSize=vec2(2048,512);
    float BW_MODE=2,USER_MONOCHROME=1,DISPLAY_COMPONENT_BYPASS=0,
    DISPLAY_COMPONENT_FILTER_BYPASS=0,DESKEW_BYPASS=0; } config;
bool timing_send_valid(int sampler,vec2 size) { return sampler==Timing && size.x==11 && size.y==1 && version==1013; }
vec4 texelFetch(int,ivec2,int) { return vec4(version,float(payload.mode),0,0); }
FrameHState timing_send_read_frameh(int,vec2,FrameHState) { return payload; }
ivec2 timing_send_raster_exception(int) { return ivec2(17,-4); }
double timing_send_working_width(int) { return input_width; }
vec3 timing_send_working_geometry(int) { return geometry; }
vec4 timing_send_yc_signal(int) { return vec4(0,pixel_rate,0,0); }
double display_component_output_width(double width) { return width*0.5; }
float display_component_output_length(float,float,double,vec4,ivec2) { return 250001; }
bool contract_pixel_texture_fits(vec2 size,float,float) { return size.x>=1024 && size.y>=512; }
bool display_component_presentation_fits(float,float,double,vec4,ivec2,vec2 size) {
    return size.x>=1001 && size.y>=263;
}
vec4 display_component_sample(int source, vec2 source_size, vec2 pixel, KaiserFilter y, KaiserFilter c,
    PolyphaseFilter p,float height,float input_length,float output_length,double in_width,double out_width,
    vec3 gain,vec3 bias,float ratio,float carry,float factor,float packed,float fits,float base,
    vec4 pattern,ivec2 exceptions,vec3 weights,bool ypbpr,bool svideo,float bw,float mono,
    float bypass,float filter_bypass,float deskew_bypass) {
    ++sample_calls;
    if (source!=Source || source_size.x!=1024 || pixel.x!=512 || pixel.y!=256
        || y.taps!=9 || c.taps!=11 || p.Delta!=0.5f || height!=263
        || input_length!=geometry.x || output_length!=250001 || in_width!=input_width
        || out_width!=input_width*0.5 || gain.x!=1 || bias.x!=0
        || ratio!=0.8f || carry!=0 || factor!=4 || packed!=1024 || fits!=1 || base!=1365
        || pattern.x!=1365 || exceptions.x!=0 || exceptions.y!=1
        || TIMING_RASTER_EXCEPTIONS[0].x!=17 || TIMING_RASTER_EXCEPTIONS[0].y!=-4
        || weights.x!=RGB_TO_Y_601.x || ypbpr || !svideo || bw!=2 || mono!=1)
        throw std::runtime_error("incorrect component shader state");
#ifdef OPTION_DEBUG
    if (bypass!=1 || filter_bypass!=0.25f || deskew_bypass!=0.75f)
        throw std::runtime_error("incorrect debug bypass");
#else
    if (bypass!=0 || filter_bypass!=0 || deskew_bypass!=0)
        throw std::runtime_error("debug bypass leaked");
#endif
    return vec4(0.2f,0.3f,0.4f,1);
}
'''
        checks = r'''
bool error() { return FragColor.x==1 && FragColor.y==0 && FragColor.z==1 && FragColor.w==1; }
int main() {
    payload.mode=22; payload.width=1365; payload.height=263; payload.factor=4;
    payload.pattern=vec4(1365,1365,1365,263); payload.exceptions=ivec2(7,1);
    config.DISPLAY_COMPONENT_BYPASS=1; config.DISPLAY_COMPONENT_FILTER_BYPASS=0.25f;
    config.DESKEW_BYPASS=0.75f;
    render(); if (sample_calls!=1 || FragColor.x!=0.2f) throw std::runtime_error("missing component sample");
    version=1012; render(); if (!error() || sample_calls!=1) throw std::runtime_error("accepted stale timing");
    version=1013; mock_timing_size.x=10; render(); if (!error()) throw std::runtime_error("accepted timing size");
    mock_timing_size.x=11; payload.mode=-1; render(); if (!error()) throw std::runtime_error("accepted mode");
    payload.mode=22; payload.exceptions.y=2; render(); if (!error()) throw std::runtime_error("accepted span");
    payload.exceptions=ivec2(7,1); geometry.z=0; render(); if (!error()) throw std::runtime_error("accepted rate");
    geometry.z=32000000; input_width=std::numeric_limits<double>::quiet_NaN();
    render(); if (!error()) throw std::runtime_error("accepted width");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'display-component-fragment.cpp'
            executable = Path(temp) / 'display-component-fragment'
            source.write_text(CPP_HEADER + state + harness + main + checks, encoding='utf-8')
            for options in ([], ['-DOPTION_DEBUG=1']):
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_phosphor_reads_subframe_rate_and_preserves_feedback(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'phosphor-trichrome.slang').read_text(encoding='utf-8')
        legacy = (ROOT / 'shaders' / 'legacy-phosphor-trichrome.slang').read_text(encoding='utf-8')
        timing = (ROOT / 'shaders' / 'include' / 'timing-send.inc').read_text(encoding='utf-8')
        shared = (ROOT / 'shaders' / 'include' / 'phosphor-trichrome.inc').read_text(encoding='utf-8')
        main = shader_function(shader.split('#pragma stage fragment', 1)[1], 'void main()')
        old_main = shader_function(legacy.split('#pragma stage fragment', 1)[1], 'void main()')
        main = (main.replace('void main()', 'void render()')
                .replace('vec2(textureSize(Timing, 0))', 'mock_timing_size')
                .replace('.rgb', '.rgb()'))
        old_main = (old_main.replace('void main()', 'void render_legacy()')
                    .replace('.rgb', '.rgb()').replace('PHOSPHOR_BYPASS', 'config.PHOSPHOR_BYPASS'))
        helpers = '\n'.join(shader_function(timing, signature) for signature in (
            'bool timing_send_valid(', 'vec4 timing_send_field_rates(',
        )).replace('sampler2D', 'int')
        helpers += '\n' + shader_function(shared, 'vec3 phosphor_persistence(')
        helpers += '\n' + shader_function(shared, 'void phosphor_decay_parameters(').replace('out vec3', 'vec3&')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::isinf;
struct vec2 {
    float x,y;
    vec2(float x, float y) : x(x), y(y) {}
};
struct ivec2 {
    int x,y;
    ivec2(int x, int y) : x(x), y(y) {}
};
struct vec3 {
    float x,y,z;
    explicit vec3(float a) : x(a),y(a),z(a) {}
    vec3(float a,float b,float c) : x(a),y(b),z(c) {}
};
vec3 operator+(float a,vec3 b) { return vec3(a+b.x,a+b.y,a+b.z); }
vec3 operator-(vec3 a,float b) { return vec3(a.x-b,a.y-b,a.z-b); }
vec3 operator*(float a,vec3 b) { return vec3(a*b.x,a*b.y,a*b.z); }
vec3 operator*(vec3 a,float b) { return b*a; }
vec3 operator*(vec3 a,vec3 b) { return vec3(a.x*b.x,a.y*b.y,a.z*b.z); }
vec3 operator/(float a,vec3 b) { return vec3(a/b.x,a/b.y,a/b.z); }
vec3 operator/(vec3 a,float b) { return vec3(a.x/b,a.y/b,a.z/b); }
vec3 operator/(vec3 a,vec3 b) { return vec3(a.x/b.x,a.y/b.y,a.z/b.z); }
vec3 max(vec3 a,vec3 b) { return vec3(std::max(a.x,b.x),std::max(a.y,b.y),std::max(a.z,b.z)); }
vec3 min(vec3 a,vec3 b) { return vec3(std::min(a.x,b.x),std::min(a.y,b.y),std::min(a.z,b.z)); }
vec3 pow(vec3 a,vec3 b) { return vec3(std::pow(a.x,b.x),std::pow(a.y,b.y),std::pow(a.z,b.z)); }
vec3 sqrt(vec3 a) { return vec3(std::sqrt(a.x),std::sqrt(a.y),std::sqrt(a.z)); }
vec3 log(vec3 a) { return vec3(std::log(a.x),std::log(a.y),std::log(a.z)); }
using std::log;
struct vec4 {
    union { float x; float r; };
    union { float y; float g; };
    union { float z; float b; };
    union { float w; float a; };
    vec4() : x(0),y(0),z(0),w(0) {}
    vec4(float a,float b,float c,float d) : x(a),y(b),z(c),w(d) {}
    vec4(vec3 v,float a) : x(v.x),y(v.y),z(v.z),w(a) {}
    vec3 rgb() const { return vec3(x,y,z); }
};
const float EPS=1.19209289551e-7f, TARGET_NITS=100.0f;
const int Source=1,Phosphor3Feedback=2,Timing=3;
vec2 vTexCoord(0.25f,0.75f),mock_timing_size(11,1);
vec3 vn(2,3,4), vtau(0.03f,0.05f,0.08f), luma_weights(0.2f,0.7f,0.1f);
vec4 FragColor, source_color(0.1f,0.3f,0.5f,0.4f), feedback_color(20,50,8,0.9f);
vec4 rates(60,240,1,1);
float version=1013;
int feedback_reads=0, timing_reads=0;
struct { float PHOSPHOR_BYPASS=0; } config;
vec4 texture(int sampler,vec2 tex) {
    if (tex.x!=vTexCoord.x || tex.y!=vTexCoord.y) throw std::runtime_error("incorrect UV");
    if (sampler==Source) return source_color;
    if (sampler==Phosphor3Feedback) { ++feedback_reads; return feedback_color; }
    throw std::runtime_error("incorrect image sampler");
}
vec4 texelFetch(int sampler,ivec2 pos,int) {
    if (sampler!=Timing || pos.y!=0) throw std::runtime_error("incorrect timing sampler");
    ++timing_reads;
    if (pos.x==0) return vec4(version,1,0,0);
    if (pos.x==10) return rates;
    throw std::runtime_error("incorrect timing record");
}
'''
        checks = r'''
bool near(float a,float b) { return std::abs(a-b) < 1e-5f; }
void equal(vec4 a,vec4 b) {
    if (!near(a.x,b.x) || !near(a.y,b.y) || !near(a.z,b.z) || !near(a.w,b.w))
        throw std::runtime_error("phosphor output differs");
}
void error() { equal(FragColor,vec4(1,0,1,1)); }
int main() {
    vec3 n(0), tau(0);
    phosphor_decay_parameters(vec3(1,2,3),vec3(1,2,3),n,tau);
    for (int channel=0; channel<3; ++channel) {
        float t10=0.001f*float(channel+1), t0p1=float(channel+1);
        float a=(-1.0f+std::sqrt(4.0f*t0p1/t10-3.0f))/2.0f;
        float expected_n=std::log(10.0f)/std::log(a);
        float expected_tau=t10/(std::pow(10.0f,1.0f/expected_n)-1.0f);
        float actual_n=channel==0?n.x:channel==1?n.y:n.z;
        float actual_tau=channel==0?tau.x:channel==1?tau.y:tau.z;
        if (!near(actual_n,expected_n) || !near(actual_tau,expected_tau))
            throw std::runtime_error("incorrect decay parameters");
    }
#ifdef OPTION_NOPHOSPHOR
    version=0; render(); equal(FragColor,source_color);
    if (timing_reads || feedback_reads) throw std::runtime_error("bypass reads extra textures");
#else
    vec4 first;
    bool changed=false;
    for (float rate : {59.8261f,60.0544f,120.1088f,240.2176f}) {
        rates.y=rate;
        vec3 base=vtau;
        feedback_reads=0; timing_reads=0;
        render();
        vec4 actual=FragColor;
        if (rate==59.8261f) first=actual;
        else if (!near(first.x,actual.x) || !near(first.y,actual.y) || !near(first.z,actual.z))
            changed=true;
        if (feedback_reads!=1 || timing_reads!=2) throw std::runtime_error("incorrect sampler reads");
        vtau=base*vec3(rate);
        render_legacy();
        equal(actual,FragColor);
        vtau=base;
    }
    if (!changed) throw std::runtime_error("subframe rate did not affect persistence");
#ifdef OPTION_DEBUG
    config.PHOSPHOR_BYPASS=0.5f; rates.y=120.1088f;
    vec3 base=vtau;
    render(); vec4 partial=FragColor;
    vtau=base*vec3(rates.y); render_legacy(); equal(partial,FragColor); vtau=base;
    config.PHOSPHOR_BYPASS=1; version=0; feedback_reads=0; timing_reads=0;
    render(); equal(FragColor,source_color);
    if (feedback_reads || timing_reads) throw std::runtime_error("debug bypass reads extra textures");
    config.PHOSPHOR_BYPASS=0; version=1013;
#endif
    feedback_reads=0; mock_timing_size.x=10; render(); error();
    mock_timing_size.x=11; version=1012; render(); error(); version=1013;
    rates.w=0; render(); error(); rates.w=1;
    rates.w=std::numeric_limits<float>::quiet_NaN(); render(); error(); rates.w=1;
    rates.y=0; render(); error();
    rates.y=-1; render(); error();
    rates.y=std::numeric_limits<float>::quiet_NaN(); render(); error();
    rates.y=std::numeric_limits<float>::infinity(); render(); error();
    if (feedback_reads) throw std::runtime_error("invalid timing read feedback");
#endif
}
'''
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'phosphor.cpp'
            cpp.write_text(harness + helpers + main + old_main + checks, encoding='utf-8')
            for index, options in enumerate(([], ['-DOPTION_DEBUG=1'], ['-DOPTION_NOPHOSPHOR=1'])):
                executable = Path(temp) / f'phosphor-{index}'
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(cpp), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_prototype_presets_keep_legacy_graph_and_insert_send(self):
        script = ROOT / 'external' / 'presetgen' / 'presetgen.py'
        with tempfile.TemporaryDirectory() as temp:
            temp_root = Path(temp)
            staged_shaders = temp_root / 'staged' / 'shaders'
            shutil.copytree(ROOT / 'shaders', staged_shaders)
            generate_filter_taps(ROOT, staged_shaders / 'include')
            generate_timing_profiles(ROOT, staged_shaders / 'include')
            config_data = json.loads((ROOT / 'presetdata' / 'presetgen.json').read_text(encoding='utf-8'))
            config_data['root_path'] = str(staged_shaders)
            config_data['pipeline_root'] = str(ROOT / 'presetdata' / 'pipelines')
            config_data['parameter_root'] = str(ROOT / 'presetdata' / 'params')
            config = temp_root / 'presetgen.json'
            config.write_text(json.dumps(config_data), encoding='utf-8')
            output = temp_root / 'out'
            for kind in ('consumer', 'professional'):
                for name in ('pce-cv', 'pce-cv-send'):
                    subprocess.run([
                        sys.executable, str(script), '--input',
                        str(ROOT / 'presetdata' / 'input' / kind / f'{name}.json'),
                        '--output', str(output), '--config', str(config),
                    ], check=True, capture_output=True, text=True)
                legacy = (output / 'presets' / kind / 'pceav.slangp').read_text(encoding='utf-8')
                prototype = (output / 'presets' / kind / 'pceav-send.slangp').read_text(encoding='utf-8')
                legacy_stages = re.findall(r'^shader\d+ = .*?([^/]+\.slang)$', legacy, re.MULTILINE)
                stages = re.findall(r'^shader\d+ = .*?([^/]+\.slang)$', prototype, re.MULTILINE)
                self.assertIn('legacy-display-cv.slang', legacy_stages)
                self.assertNotIn('display-cv.slang', legacy_stages)
                self.assertIn('legacy-display-yc-sharpen-amp.slang', legacy_stages)
                self.assertIn('legacy-display-yc-demod.slang', legacy_stages)
                self.assertIn('legacy-display-clamp-yc.slang', legacy_stages)
                self.assertIn('legacy-display-clamp-ybr.slang', legacy_stages)
                self.assertIn('legacy-display-ybr-filter.slang', legacy_stages)
                self.assertIn('legacy-phosphor-trichrome.slang', legacy_stages)
                self.assertIn('legacy-framev.slang', legacy_stages)
                self.assertIn('legacy-beam.slang', legacy_stages)
                expected_stages = [stage.removeprefix('legacy-')
                                   if stage in ('legacy-sys-sync.slang', 'legacy-noise-dac.slang',
                                                'legacy-sys-ybr-yc3-pixel.slang',
                                                'legacy-sys-bandlimit-cv.slang',
                                                'legacy-noise-txrx-dsp.slang',
                                                'legacy-display-cv.slang',
                                                'legacy-display-clamp-yc.slang',
                                                'legacy-display-clamp-ybr.slang',
                                                'legacy-display-ybr-filter.slang',
                                                'legacy-display-yc-sharpen-amp.slang',
                                                'legacy-display-yc-demod.slang',
                                                'legacy-phosphor-trichrome.slang',
                                                'legacy-framev.slang', 'legacy-beam.slang') else stage
                                   for stage in legacy_stages[1:]]
                expected_stages.insert(expected_stages.index('sys-bandlimit-cv.slang'), 'send-system-setup.slang')
                expected_stages.insert(expected_stages.index('display-cv.slang'), 'send-display-setup.slang')
                self.assertEqual(stages[1:], ['send-timing.slang'] + expected_stages)
                def includes_profile(path, visited):
                    path = path.resolve()
                    if path in visited:
                        return False
                    visited.add(path)
                    text = path.read_text(encoding='utf-8')
                    for include in re.findall(r'(?m)^#include "([^"]+)"', text):
                        child = path.parent / include
                        if child.name == 'timing-profiles.inc' or includes_profile(child, visited):
                            return True
                    return False

                profile_stages = {
                    stage for stage in stages[1:]
                    if includes_profile(staged_shaders / stage, set())
                }
                self.assertEqual(profile_stages, {'send-timing.slang', 'frameh.slang'})
                self.assertIn('scale_x1 = 11.0', prototype)
                self.assertIn('scale_y1 = 1.0', prototype)
                setup_index = stages.index('send-system-setup.slang')
                self.assertEqual(stages[setup_index - 1], 'sum-pce.slang')
                self.assertEqual(stages[setup_index + 1], 'sys-bandlimit-cv.slang')
                self.assertIn(f'scale_x{setup_index} = 3.0', prototype)
                self.assertIn(f'scale_y{setup_index} = 1.0', prototype)
                display_setup_index = stages.index('send-display-setup.slang')
                self.assertEqual(stages[display_setup_index + 1], 'display-cv.slang')
                self.assertIn(f'scale_x{display_setup_index} = 6.0', prototype)
                self.assertIn(f'scale_y{display_setup_index} = 1.0', prototype)
                display_input_index = stages.index('display-cv.slang')
                self.assertIn(f'scale_x{display_input_index} = 1024.0', prototype)
                self.assertIn(f'scale_y{display_input_index} = 1024.0', prototype)
                for preset_text, shader_stages, name in (
                        (prototype, stages, 'framev.slang'),
                        (legacy, legacy_stages, 'legacy-framev.slang')):
                    frame_index = shader_stages.index(name)
                    self.assertEqual(shader_stages[frame_index - 1], 'crt-linear.slang')
                    self.assertIn(f'scale_type_x{frame_index} = source', preset_text)
                    self.assertIn(f'scale_type_y{frame_index} = absolute', preset_text)
                    self.assertIn(f'scale_x{frame_index} = 1.0', preset_text)
                    self.assertIn(f'scale_y{frame_index} = 626.0', preset_text)
                for preset_text, shader_stages, name in (
                        (prototype, stages, 'beam.slang'),
                        (legacy, legacy_stages, 'legacy-beam.slang')):
                    beam_index = shader_stages.index(name)
                    self.assertIn(f'scale_type{beam_index} = viewport', preset_text)
                    self.assertIn(f'filter_linear{beam_index} = true', preset_text)
                    self.assertIn(f'mipmap_input{beam_index} = true', preset_text)
                    self.assertIn('phosphor-trichrome.slang', shader_stages[beam_index - 1])
                self.assertIn('TIMING_SEND_ENABLE = 1.0', prototype)
                self.assertNotIn('TIMING_SEND_ENABLE = 1.0', legacy)
                self.assertNotIn('TIMING_DELTA_ONLY', prototype)
                self.assertNotIn('TIMING_DELTA_ONLY', legacy)
            subprocess.run([
                sys.executable, str(script), '--input',
                str(ROOT / 'presetdata' / 'input' / 'professional' / 'generic-svideo.json'),
                '--output', str(output), '--config', str(config),
            ], check=True, capture_output=True, text=True)
            svideo = (output / 'presets' / 'professional' / 'aaa-generic-svideo.slangp').read_text(encoding='utf-8')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-display-yc-sharpen-amp\.slang$')
            self.assertNotRegex(svideo, r'(?m)^shader\d+ = .*?/display-yc-sharpen-amp\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-display-yc-demod\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-display-clamp-yc\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-display-clamp-ybr\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-display-ybr-filter\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-phosphor-trichrome\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-framev\.slang$')
            self.assertRegex(svideo, r'(?m)^shader\d+ = .*?/legacy-beam\.slang$')
            for kind, input_name, output_name in (
                    ('professional', 'generic-rgb', 'aaa-generic-rgb'),
                    ('computer', 'teradrive', 'teradrive')):
                subprocess.run([
                    sys.executable, str(script), '--input',
                    str(ROOT / 'presetdata' / 'input' / kind / f'{input_name}.json'),
                    '--output', str(output), '--config', str(config),
                ], check=True, capture_output=True, text=True)
                preset = (output / 'presets' / kind / f'{output_name}.slangp').read_text(encoding='utf-8')
                self.assertRegex(preset, r'(?m)^shader\d+ = .*?/legacy-phosphor-trichrome\.slang$')
                self.assertNotRegex(preset, r'(?m)^shader\d+ = .*?/phosphor-trichrome\.slang$')
                self.assertRegex(preset, r'(?m)^shader\d+ = .*?/legacy-framev\.slang$')
                self.assertNotRegex(preset, r'(?m)^shader\d+ = .*?/framev\.slang$')
                beam_name = 'beam-vga' if kind == 'computer' else 'legacy-beam'
                self.assertRegex(preset, rf'(?m)^shader\d+ = .*?/{beam_name}\.slang$')
                self.assertNotRegex(preset, r'(?m)^shader\d+ = .*?/beam\.slang$')
            generated_profiles = (output / 'shaders' / 'include' / 'timing-profiles.inc').read_text(encoding='utf-8')
            self.assertIn('int timing_profile_select(', generated_profiles)
            self.assertIn('if (profile_id == 6.0)', generated_profiles)


if __name__ == '__main__':
    unittest.main()
