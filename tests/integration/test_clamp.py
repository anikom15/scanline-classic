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
import sys
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function, timing_profile_source
from timing.test_contract_timings import CPP_HEADER, cpp_shader_source


class ClampTests(unittest.TestCase):
    def test_pipelines_use_domain_specific_clamps_and_raw_history(self):
        for pipeline, shader in (('crt-rgb-sd', 'clamp-rgb'), ('crt-rgb-vga', 'clamp-rgb-vga')):
            data = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / f'{pipeline}.json')
                              .read_text(encoding='utf-8'))
            stages = list(data['shaders'].items())
            self.assertEqual(stages[0], ('clamp', shader))
            self.assertNotIn('CLAMP_RGB_PIXEL_DOMAIN', data.get('parameters', {}))
        for pipeline in ('rgb', 'rgb-vga', 'rgb-ttl', 'famicom-rgb', 'famicom-rgb-ttl',
                         'rgb-ybr-yc', 'rgb-yc', 'famicom-yc'):
            data = json.loads((ROOT / 'presetdata' / 'pipelines' / 'sys' / f'{pipeline}.json')
                              .read_text(encoding='utf-8'))
            final_stage = list(data['shaders'])[-1]
            self.assertEqual(data['options'][final_stage]['alias'], 'ClampInput')
        yc = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / 'crt-yc-sd.json')
                        .read_text(encoding='utf-8'))
        self.assertEqual(list(yc['shaders'].items())[0], ('clamp', 'clamp-yc'))
        cv = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / 'crt-cv-sd.json')
                        .read_text(encoding='utf-8'))
        self.assertEqual(list(cv['shaders'].items())[:2], [('input', 'display-cv'), ('clamp', 'clamp-yc')])
        self.assertEqual(cv['options']['input']['alias'], 'ClampInput')

    def test_clamp_shader_compiles(self):
        compiler = shutil.which('glslangValidator')
        if compiler is None:
            self.skipTest('glslangValidator is required to compile shader stages')

        def expand(path):
            if path.name == 'timing-profiles.inc':
                return timing_profile_source()
            text = path.read_text(encoding='utf-8')
            return re.sub(r'(?m)^#include "([^"]+)"\s*$',
                          lambda match: expand(path.parent / match.group(1)), text)

        for name in ('clamp-rgb', 'clamp-rgb-vga', 'clamp-yc'):
            source = expand(ROOT / 'shaders' / f'{name}.slang')
            parameter = 'CLAMP_YC_BYPASS' if name == 'clamp-yc' else 'CLAMP_RGB_BYPASS'
            self.assertRegex(source, rf'#pragma parameter {parameter} "[^"]+" \S+ 0\.0 1\.0 1\.0')
            self.assertIn(f'bypass = config.{parameter} > 0.5;', source)
            self.assertIn('config.FrameCount, bypass, true);' if name == 'clamp-yc'
                          else 'config.FrameCount, bypass, false);', source)
            self.assertNotIn('CLAMP_RGB_WIDE_VERTICAL', source)
            common, stages = source.split('#pragma stage vertex', 1)
            vertex, fragment = stages.split('#pragma stage fragment', 1)
            common = re.sub(r'(?m)^#pragma (?:parameter|include_optional).*\n', '', common)
            with tempfile.TemporaryDirectory() as temp:
                for stage, body in (('vert', vertex), ('frag', fragment)):
                    path = Path(temp) / f'{name}.{stage}'
                    path.write_text(common + body, encoding='utf-8')
                for debug in (False, True):
                    options = ['-DOPTION_DEBUG=1'] if debug else []
                    for stage in ('vert', 'frag'):
                        path = Path(temp) / f'{name}.{stage}'
                        subprocess.run([compiler, '-V', *options, '-S', stage,
                                        '-o', str(Path(temp) / 'shader.spv'), str(path)], check=True)
                    subprocess.run([compiler, '-V', *options, '-l', '-o', str(Path(temp) / 'linked.spv'),
                                    str(Path(temp) / f'{name}.vert'), str(Path(temp) / f'{name}.frag')],
                                   check=True)

    def test_generated_presets_alias_the_actual_clamp_input(self):
        displays = {
            'rgb': 'crt-rgb-sd', 'famicom-rgb': 'crt-rgb-sd', 'famicom-rgb-ttl': 'crt-rgb-sd',
            'rgb-vga': 'crt-rgb-vga', 'rgb-ttl': 'crt-rgb-vga',
            'rgb-yc': 'crt-yc-sd', 'rgb-ybr-yc': 'crt-yc-sd', 'famicom-yc': 'crt-yc-sd',
            'rgb-yc-cv': 'crt-cv-sd', 'rgb-yc-cv-iq': 'crt-cv-sd',
            'rgb-ybr-cv': 'crt-cv-sd', 'rgb-ybr-cv-iq': 'crt-cv-sd',
            'pce-cv': 'crt-cv-sd', 'pce-cv-iq': 'crt-cv-sd',
        }
        shaders = {'crt-rgb-sd': 'clamp-rgb.slang', 'crt-rgb-vga': 'clamp-rgb-vga.slang',
                   'crt-yc-sd': 'clamp-yc.slang', 'crt-cv-sd': 'clamp-yc.slang'}
        combinations = {}
        for path in (ROOT / 'presetdata' / 'input').rglob('*.json'):
            data = json.loads(path.read_text(encoding='utf-8'))
            pipelines = data.get('pipelines', [])
            systems = [Path(p).stem for p in pipelines if p.startswith('sys/')]
            display = [Path(p).stem for p in pipelines if p.startswith('disp/')]
            if not systems or not display:
                continue
            with self.subTest(preset=path):
                self.assertEqual(len(systems), 1)
                self.assertEqual(len(display), 1)
                self.assertIn(systems[0], displays)
                self.assertEqual(display[0], displays[systems[0]])
            combinations.setdefault((systems[0], display[0]), path)
        self.assertTrue(combinations)
        for (_, display), path in combinations.items():
            shader = shaders[display]
            with self.subTest(preset=path), tempfile.TemporaryDirectory() as temp:
                subprocess.run([sys.executable, str(ROOT / 'external' / 'presetgen' / 'presetgen.py'),
                                '--input', str(path),
                                '--output', temp, '--config', str(ROOT / 'presetdata' / 'presetgen.json')],
                               check=True, capture_output=True, text=True)
                presets = list(Path(temp).rglob('*.slangp'))
                self.assertEqual(len(presets), 1)
                lines = presets[0].read_text(encoding='utf-8').splitlines()
                clamp = next(int(re.match(r'shader(\d+)\s*=', line).group(1))
                             for line in lines if line.startswith('shader') and shader in line)
                self.assertIn(f'alias{clamp - 1} = ClampInput', lines)
                self.assertEqual(sum(' = ClampInput' in line for line in lines), 1)

    def test_sampling_and_geometry(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        raster = (include / 'raster-mapping.inc').read_text(encoding='utf-8')
        random = (include / 'random.inc').read_text(encoding='utf-8')
        clamp = (include / 'clamp.inc').read_text(encoding='utf-8')
        state = re.search(r'struct ClampState \{.*?\};', clamp, re.DOTALL).group()
        functions = '\n'.join(
            [shader_function(contract, signature) for signature in (
                'float contract_data_length(', 'float contract_pixel_packed_width(',
                'bool contract_pixel_texture_fits(', 'double contract_working_frame_width(')]
            + [shader_function(random, signature) for signature in ('uint hash_u32(', 'float hash_float(')]
            + [shader_function(raster, signature) for signature in (
                'float raster_clock_start(', 'vec2 raster_line_range(', 'vec2 raster_position(')]
            + [state]
            + [shader_function(clamp, signature) for signature in (
                'float clamp_walk(', 'float clamp_active_left_raster(', 'float clamp_active_left(',
                'bool clamp_in_vertical_sync(',
                'vec2 clamp_horizontal_window(',
                'float clamp_vertical_line(', 'vec2 clamp_sample_window(', 'float clamp_choose_sample(',
                'vec2 clamp_sample_taps(', 'ClampState clamp_state(',
                'vec4 clamp_read_samples(', 'vec4 clamp_horizontal_sample(')]
        )
        sample = shader_function(clamp, 'vec4 clamp_sample(').replace(
            'vec2(textureSize(previous, 0))', 'texture_size(previous)').replace(
            'vec4(input_value.r - offset.r, input_value.gba)',
            'vec4(input_value.x - offset.x, input_value.y, input_value.z, input_value.w)')
        catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        cases = []
        mode_id = 0
        for profile in catalog['profiles']:
            for mode in profile['modes']:
                mode_id += 1
                for output in profile['output_modes']:
                    if mode['name'] in output['timing_modes']:
                        width, height = output['size']
                        cases.append(f'{{{mode_id}, {width}, {height}}}')
        cases.insert(0, '{0, 256, 224}')
        # GLSL unsuffixed decimal literals are floats; lf denotes doubles.
        functions = re.sub(r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
                           lambda m: m.group(1) + ('' if m.group(2) else 'f'), functions + '\n' + sample)
        harness = r'''
#include <stdexcept>
#include <vector>
using std::min;
float clamp(float value, float lo, float hi) { return std::clamp(value, lo, hi); }
struct uvec2 { uint x, y; uvec2(uint x, uint y) : x(x), y(y) {} };
vec4 operator+(vec4 a, vec4 b) { return vec4(a.x+b.x,a.y+b.y,a.z+b.z,a.w+b.w); }
vec4 operator-(vec4 a, vec4 b) { return vec4(a.x-b.x,a.y-b.y,a.z-b.z,a.w-b.w); }
vec4 operator*(vec4 a, float b) { return vec4(a.x*b,a.y*b,a.z*b,a.w*b); }
vec4 operator*(vec4 a, vec4 b) { return vec4(a.x*b.x,a.y*b.y,a.z*b.z,a.w*b.w); }
vec4& operator+=(vec4& a, vec4 b) { a = a+b; return a; }
using sampler2D = int;
struct Fetch { int sampler; float index; float width; };
std::vector<Fetch> fetches;
float history_size = 4096;
bool border_fixture = false;
double fixture_width = 1;
double fixture_left = 0;
bool pce_fixture = false;
bool noise_fixture = false;
bool constant_fixture = false;
uint noise_frame = 0;
double pce_width = 1;
double pce_left = 0;
double pce_top = 0;
vec2 texture_size(int) { return vec2(history_size, history_size); }
uint fixture_hash(uint x) {
    x ^= x >> 17; x *= 0xed5ad4bbu;
    x ^= x >> 11; x *= 0xac4c1b51u;
    x ^= x >> 15; x *= 0x31848babu;
    return x ^ (x >> 14);
}
vec4 signal(int sampler, float index) {
    if (constant_fixture) return vec4(0.25f);
    if (noise_fixture) {
        uint frame = noise_frame - (sampler == 2 ? 1u : 0u);
        float v = float(fixture_hash(uint(index) * 0x9e3779b9u ^ fixture_hash(frame ^ 0x54f1u)))
            * (1.0f / 4294967295.0f) - 0.5f;
        return vec4(v, 2*v, -3*v, 4*v);
    }
    if (pce_fixture) {
        double line = floor(double(index) / pce_width);
        double clock = (double(index) - line * pce_width) * 1365.0 / pce_width;
        return line >= pce_top && line < pce_top + 243 && clock >= pce_left
            ? vec4(0.25f, 0.5f, 0.75f, 1.0f) : vec4(0);
    }
    if (border_fixture) {
        double line = floor(double(index) / fixture_width);
        double clock = (double(index) - ceil(line * fixture_width)) * 3420.0 / fixture_width;
        return line >= 8 && clock >= fixture_left ? vec4(0.25f, 0.5f, 0.75f, 1.0f) : vec4(0);
    }
    float v = index * 0.001f + sampler * 2.0f;
    return vec4(v, 2*v+1, -3*v, 4*v-2);
}
vec4 fetch_input_sample(int sampler, vec2, float index, float width, float limit) {
    if (index < 0 || index > limit) throw std::runtime_error("out-of-field sample");
    fetches.push_back({sampler, index, width});
    return signal(sampler, index);
}
'''
        checks = r'''
vec4 clamp_sample(int source, int previous, vec2 size, vec2 pixel, ClampState state,
                      int mode, vec2 original, uint frame, bool bypass) {
    return clamp_sample(source, previous, size, pixel, state, mode, original, frame, bypass, false);
}
vec4 clamp_sample(int source, int previous, vec2 size, vec2 pixel, ClampState state,
                      int mode, vec2 original, uint frame) {
    return clamp_sample(source, previous, size, pixel, state, mode, original, frame, false, false);
}
void near(float a, float b) {
    if (std::abs(a-b) > 0.0001f) throw std::runtime_error("clamp mismatch");
}
void check_vec(vec4 a, vec4 b) {
    near(a.x,b.x); near(a.y,b.y); near(a.z,b.z); near(a.w,b.w);
}
bool inside(float index, vec2 window, float length) {
    return index >= window.x && index < min(window.y, length);
}
float vertical_line(ClampState state) {
    return raster_position(state.pattern,state.exceptions,state.vertical_taps.x,state.width).y;
}
float vertical_start(ClampState state, int mode, float source_width) {
    float left=clamp_active_left(state,mode,source_width,vertical_line(state));
    vec2 h=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                   state.maximum_porch_clocks,false,mode==0);
    return max(left,h.y);
}
void check_sample_windows(ClampState state, int mode, float source_width, float line) {
    for (unsigned i=0;i+1<fetches.size();++i) {
        Fetch f=fetches[i];
        bool history=f.sampler==2;
        if (f.sampler!=1 && !history) throw std::runtime_error("invalid clamp source");
        vec4 pattern=history ? state.previous_pattern : state.pattern;
        ivec2 exceptions=history ? state.previous_exceptions : state.exceptions;
        float length=history ? state.previous_length : state.data_length;
        float width=history ? state.previous_packed_width : state.packed_width;
        if (f.width!=width) throw std::runtime_error("wrong field packing");
        vec2 vc=raster_line_range(pattern,exceptions,vertical_line(state),double(state.base_width));
        vec2 vw=clamp_sample_window(pattern,exceptions,vertical_line(state),state.width,
                                    state.base_width,vertical_start(state,mode,source_width),vc.y);
        bool valid=inside(f.index,vw,length);
        for (float hline : {line, line>0 ? line-1 : 1}) {
            float left=clamp_active_left_raster(state,mode,source_width,hline,pattern,exceptions);
            bool sync=clamp_in_vertical_sync(state,mode,hline);
            vec2 hc=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                             state.maximum_porch_clocks,sync,mode==0);
            vec2 hw=clamp_sample_window(pattern,exceptions,hline,state.width,state.base_width,hc.x,hc.y);
            valid=valid || inside(f.index,hw,length);
        }
        if (!valid) throw std::runtime_error("sample escaped its field's safe windows");
    }
}
int main() {
    vec2 h = clamp_horizontal_window(100, 400, 120, false, false);
    near(h.x,100); near(h.y,220);
    h = clamp_horizontal_window(100, 180, 120, false, false);
    near(h.y,180);
    h = clamp_horizontal_window(100, 130, 120, false, false);
    near(h.y,150);
    h = clamp_horizontal_window(100, 100, 120, false, false);
    near(h.y,150);
    h = clamp_horizontal_window(300, 300, 120, false, false);
    near(h.y,450);
    h = clamp_horizontal_window(300, 300, 120, true, false);
    near(h.x,150); near(h.y,300);
    h = clamp_horizontal_window(100, 60, 120, true, true);
    near(h.x,0); near(h.y,60);
    near(clamp_vertical_line(3, 3, 0.25f), 3);
    near(clamp_vertical_line(3, 3, 0.75f), 4);
    near(clamp_vertical_line(3, 4, 0.75f), 4);
    near(clamp_vertical_line(3, 8, 0.75f), 6);
    float step = 0, unfiltered = 0;
    for (uint frame = 0; frame < 1000; ++frame) {
        float a = clamp_walk(frame, 17), b = clamp_walk(frame, 18);
        if (a < 0 || a >= 1 || b < 0 || b >= 1)
            throw std::runtime_error("walk outside bounds");
        if (frame) {
            step += std::abs(a - clamp_walk(frame - 1, 17));
            unfiltered += std::abs(hash_float(uvec2(frame,17)) - hash_float(uvec2(frame-1,17)));
        }
    }
    if (!(step < 0.4f * unfiltered)) throw std::runtime_error("walk not temporally smoothed");

    for (float source_width : {256.0f, 348.0f}) {
        int md = timing_profile_select(4, vec2(source_width,240), 60, 0, 0, 0);
        fixture_left = source_width == 256 ? 510 : 676;
        for (float fs : {0.0f, 32.0f}) {
            for (uint frame = 0; frame < 32; ++frame) {
                ClampState t = clamp_state(md, vec2(source_width,240), vec2(2048,2048),
                                                 vec2(2048,2048), frame, 0, fs);
                if (t.valid < 0.5f || vertical_line(t) < 3 || vertical_line(t) >= 8)
                    throw std::runtime_error("vertical sample includes centered border");
                near(t.active_left, float(fixture_left));
                near(t.horizontal_porch_end, source_width == 256 ? 500 : 572);
                vec2 porch = clamp_horizontal_window(t.horizontal_sync,
                    min(t.active_left, t.horizontal_porch_end), t.maximum_porch_clocks, false, false);
                if (porch.y > t.horizontal_porch_end)
                    throw std::runtime_error("horizontal sample includes physical border");
                fixture_width = t.width;
                border_fixture = true;
                vec2 range = raster_line_range(t.pattern, t.exceptions, 30, t.width);
                float index = range.x + ceil(1000.0 * t.width / 3420.0);
                vec2 pixel(index - floor(index / t.packed_width) * t.packed_width,
                           floor(index / t.packed_width));
                fetches.clear();
                check_vec(clamp_sample(1,2,vec2(2048,2048),pixel,t,md,vec2(source_width,240),frame),
                          vec4(0.25f, 0.5f, 0.75f, 1.0f));
                check_sample_windows(t,md,source_width,30);
                border_fixture = false;
            }
        }
    }

    int md_interlaced = timing_profile_select(4, vec2(348,481), 60, 0, 0, 0);
    for (uint frame = 0; frame < 32; ++frame) {
        ClampState t = clamp_state(md_interlaced, vec2(348,481), vec2(2048,2048),
                                         vec2(2048,2048), frame, 0, 32);
        if (t.valid < 0.5f || vertical_line(t) < 3 || vertical_line(t) >= 7)
            throw std::runtime_error("vertical sample includes an interlaced field's border");
    }
    bool previous_field_edge_tested = false;
    for (uint frame = 1; frame < 100000; frame += 2) {
        if (clamp_walk(frame, 0x8359u) < 0.8f) continue;
        ClampState t = clamp_state(md_interlaced, vec2(348,481), vec2(2048,2048),
                                         vec2(2048,2048), frame, 0, 32);
        if (t.valid < 0.5f || vertical_line(t) >= 7)
            throw std::runtime_error("vertical sample includes previous field border");
        previous_field_edge_tested = true;
        break;
    }
    if (!previous_field_edge_tested) throw std::runtime_error("missing previous field edge case");

    int md_overscan = timing_profile_select(4, vec2(348,248), 60, 0, 0, 0);
    bool vertical_spill = false;
    for (uint frame = 0; frame < 32; ++frame) {
        ClampState t = clamp_state(md_overscan, vec2(348,248), vec2(2048,2048),
                                         vec2(2048,2048), frame, 0, 32);
        if (t.valid < 0.5f || vertical_line(t) < 3 || vertical_line(t) >= 5)
            throw std::runtime_error("vertical minimum crosses sync or exceeds its window");
        if (vertical_line(t) == 4) {
            vec2 pos = raster_position(t.pattern, t.exceptions, t.vertical_taps.x, t.width);
            near(pos.y, 4);
            if (pos.x * t.base_width / float(t.width) < t.active_left)
                throw std::runtime_error("vertical spill missed source content");
            vertical_spill = true;
        }
    }
    if (!vertical_spill) throw std::runtime_error("vertical minimum never sampled source content");

    for (float fps : {60.05f, 59.9f}) {
        for (float source_width : {282.0f, 375.0f, 376.0f, 564.0f}) {
            int pce = timing_profile_select(6, vec2(source_width,243), fps, 0, 0, 0);
            for (float fs : {0.0f, 32.0f}) {
                for (uint frame = 0; frame < 32; ++frame) {
                    ClampState t = clamp_state(pce, vec2(source_width,243), vec2(4096,1024),
                                                     vec2(4096,1024), frame, 0, fs);
                    if (t.valid < 0.5f) throw std::runtime_error("invalid PC Engine state");
                    near(t.horizontal_sync, 119); near(t.horizontal_porch_end, 237);
                    near(t.active_left, source_width == 375 ? 238.5f : 237);
                    pce_fixture = true; pce_width = t.width; pce_left = t.active_left; pce_top = t.active_top;
                    for (int line : {0, 1, 2, 3, 4, 30}) {
                        vec2 range = raster_line_range(t.pattern, t.exceptions, float(line), t.width);
                        float index = range.x + ceil(500.0 * t.width / 1365.0);
                        vec2 pixel(index - floor(index / t.packed_width) * t.packed_width,
                                   floor(index / t.packed_width));
                        fetches.clear();
                        vec4 result = clamp_sample(1,2,vec2(4096,1024),pixel,t,pce,
                                                       vec2(source_width,243),frame);
                        if (fetches.empty())
                            throw std::runtime_error("invalid PC Engine sample");
                        if (line == 30) check_vec(result, vec4(0.25f, 0.5f, 0.75f, 1.0f));
                        check_sample_windows(t,pce,source_width,float(line));
                    }
                    pce_fixture = false;
                }
            }
        }
    }

    ClampState generic = clamp_state(0, vec2(256,54), vec2(4096,1024),
                                           vec2(4096,1024), 0, 0, 0);
    if (generic.valid < 0.5f || !clamp_in_vertical_sync(generic, 0, 2)
        || clamp_in_vertical_sync(generic, 0, 3))
        throw std::runtime_error("legacy active image did not suppress vertical sync");
    for (int line : {2, 3}) {
        vec2 range = raster_line_range(generic.pattern, generic.exceptions, float(line), generic.width);
        float index = range.x + 300;
        vec2 pixel(index - floor(index / generic.packed_width) * generic.packed_width,
                   floor(index / generic.packed_width));
        fetches.clear();
        clamp_sample(1,2,vec2(4096,1024),pixel,generic,0,vec2(256,54),0);
        if (fetches.empty()) throw std::runtime_error("invalid legacy sample");
        check_sample_windows(generic,0,256,float(line));
    }
    for (float width : {780.0f, 820.0f}) {
        generic = clamp_state(0, vec2(width,10), vec2(4096,1024), vec2(4096,1024), 0, 0, 0);
        vec2 range = raster_line_range(generic.pattern, generic.exceptions, 1, generic.width);
        float index = range.x + 300;
        vec2 pixel(index - floor(index / generic.packed_width) * generic.packed_width,
                   floor(index / generic.packed_width));
        fetches.clear();
        vec4 result = clamp_sample(1,2,vec2(4096,1024),pixel,generic,0,vec2(width,10),0);
        if (width == 820) {
            if (!fetches.empty()) throw std::runtime_error("sampled undersized legacy DC interval");
            check_vec(result, vec4(1,0,1,1));
        } else {
            if (fetches.empty()) throw std::runtime_error("invalid legacy DC interval");
            check_sample_windows(generic,0,width,1);
        }
    }

    struct Case { int mode; float width, height; };
    const Case cases[] = { /* CASES */ };
    for (const Case& c : cases) {
        for (float fs : {0.0f, 32.0f}) {
            for (uint frame : {0u, 1u}) {
                ClampState t = clamp_state(c.mode, vec2(c.width,c.height), vec2(4096,4096),
                                                 vec2(4096,4096), frame, 0, fs);
                if (t.valid < 0.5f) {
                    std::cerr << "invalid profile " << c.mode << " size " << c.width << "x"
                              << c.height << " rate " << fs << " frame " << frame << '\n';
                    throw std::runtime_error("invalid catalog state");
                }
                float last = ceil(contract_frame_height(c.mode, c.height, frame, 0)) - 1;
                for (float line : {0.0f, vertical_line(t), last}) {
                    vec2 range = raster_line_range(t.pattern, t.exceptions, line, t.width);
                    float index = range.x;
                    vec2 pixel(index - floor(index / t.packed_width) * t.packed_width,
                               floor(index / t.packed_width));
                    fetches.clear();
                    vec4 result = clamp_sample(1,2,vec2(4096,4096),pixel,t,c.mode,
                                                   vec2(c.width,c.height),frame);
                    if (fetches.empty()) {
                        std::cerr << "invalid sample profile " << c.mode << " line " << line
                                  << " rate " << fs << " frame " << frame << '\n';
                        throw std::runtime_error("invalid catalog sample");
                    }
                    check_sample_windows(t,c.mode,c.width,line);
                    (void)result;
                }
            }
        }
    }

    int mode = timing_profile_select(1, vec2(256,224), 60, 0, 0, 0);
    ClampState state = clamp_state(mode,vec2(256,224),vec2(2048,2048),vec2(2048,2048),2,0,32);
    for (float center : {10.0f, 11.0f, 12.0f}) {
        vec2 taps=clamp_sample_taps(vec2(10,13),center,32);
        near(taps.x,10); near(taps.y,3);
    }
    vec2 taps=clamp_sample_taps(vec2(10,50),25,8);
    near(taps.x,22); near(taps.y,8);
    fetches.clear();
    clamp_read_samples(1,vec2(2048,2048),state.packed_width,state.data_length,vec2(10,3));
    if (fetches.size()!=3) throw std::runtime_error("narrow window did not use each sample once");
    for (int i=0;i<3;++i) near(fetches[i].index,10.0f+i);
    vec2 range=raster_line_range(state.pattern,state.exceptions,30,state.width);
    float index=range.x+300;
    vec2 pixel(index-floor(index/state.packed_width)*state.packed_width,floor(index/state.packed_width));
    constant_fixture=true;
    check_vec(clamp_sample(1,2,vec2(2048,2048),pixel,state,mode,vec2(256,224),2),vec4(0));
    constant_fixture=false;
    fetches.clear();
    vec4 result=clamp_sample(1,2,vec2(2048,2048),pixel,state,mode,vec2(256,224),2);
    check_vec(result,vec4(17.562748f,35.1254959f,-52.6882477f,70.2509918f));
    check_sample_windows(state,mode,256,30);
    if (fetches.size()!=97) throw std::runtime_error("wrong fixed clamp sample count");
    fetches.clear();
    vec4 yc=clamp_sample(1,2,vec2(2048,2048),pixel,state,mode,vec2(256,224),2,false,true);
    vec4 raw=signal(1,index);
    near(yc.x,result.x);
    if (yc.y!=raw.y || yc.z!=raw.z || yc.w!=raw.w)
        throw std::runtime_error("Y/C clamp changed chroma or metadata");
    if (fetches.size()!=97) throw std::runtime_error("Y/C clamp did not use fixed sampling");
    check_sample_windows(state,mode,256,30);
    vec4 sums[6]={vec4(0),vec4(0),vec4(0),vec4(0),vec4(0),vec4(0)};
    int counts[6]={};
    for (unsigned i=0;i+1<fetches.size();++i) {
        Fetch f=fetches[i];
        bool history=f.sampler==2;
        vec4 pattern=history ? state.previous_pattern : state.pattern;
        ivec2 exceptions=history ? state.previous_exceptions : state.exceptions;
        float sample_line=raster_position(pattern,exceptions,f.index,state.width).y;
        int group=(sample_line==vertical_line(state) ? 0 : sample_line==30 ? 2 : 4)+(history ? 1 : 0);
        sums[group]+=signal(f.sampler,f.index);
        ++counts[group];
    }
    for (int i=0;i<6;++i) {
        if (!counts[i]) throw std::runtime_error("missing clamp contribution");
        if (counts[i]!=(i<2 ? 32 : 8)) throw std::runtime_error("wrong contribution sample count");
        sums[i]=sums[i]*(1.0f/counts[i]);
    }
    check_vec(result,signal(1,index)-(sums[0]+sums[1]+(sums[2]+sums[3])*0.5f
                                      +(sums[4]+sums[5])*0.5f)*0.25f);

    ClampState first_state=clamp_state(mode,vec2(256,224),vec2(2048,2048),
                                              vec2(2048,2048),0,0,32);
    range=raster_line_range(first_state.pattern,first_state.exceptions,30,first_state.width);
    index=range.x+300;
    pixel=vec2(index-floor(index/first_state.packed_width)*first_state.packed_width,
               floor(index/first_state.packed_width));
    fetches.clear();
    constant_fixture=true;
    vec4 first_result=clamp_sample(1,2,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0);
    check_vec(first_result,vec4(0.0625f));
    if (fetches.size()!=49) throw std::runtime_error("wrong first-field sample count");
    for (Fetch f : fetches) if (f.sampler!=1) throw std::runtime_error("first field read history");
    constant_fixture=false;
    fetches.clear();
    first_result=clamp_sample(1,2,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0);
    check_vec(first_result,vec4(25.3618736f,50.9737473f,-76.0856323f,100.947495f));
    fetches.clear();
    yc=clamp_sample(1,2,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0,false,true);
    raw=signal(1,index);
    near(yc.x,first_result.x);
    if (yc.y!=raw.y || yc.z!=raw.z || yc.w!=raw.w || fetches.size()!=49)
        throw std::runtime_error("first-field Y/C clamp differs from RGB luma sampling");
    for (Fetch f : fetches) if (f.sampler!=1) throw std::runtime_error("first-field Y/C clamp read history");

    fetches.clear();
    clamp_read_samples(1,vec2(2048,2048),state.packed_width,state.data_length,
                       vec2(state.vertical_taps.x,state.vertical_taps.y));
    clamp_read_samples(2,vec2(2048,2048),state.previous_packed_width,state.previous_length,
                       vec2(state.vertical_taps.z,state.vertical_taps.w));
    std::vector<Fetch> vertical_fetches=fetches;
    for (int line : {30,31}) {
        range=raster_line_range(state.pattern,state.exceptions,float(line),state.width);
        index=range.x+300;
        pixel=vec2(index-floor(index/state.packed_width)*state.packed_width,floor(index/state.packed_width));
        fetches.clear();
        clamp_sample(1,2,vec2(2048,2048),pixel,state,mode,vec2(256,224),2);
        if (fetches.size()<vertical_fetches.size())
            throw std::runtime_error("vertical samples depend on the output line");
        for (unsigned i=0;i<vertical_fetches.size();++i)
            if (fetches[i].sampler!=vertical_fetches[i].sampler || fetches[i].index!=vertical_fetches[i].index)
                throw std::runtime_error("vertical samples depend on the output line");
    }

    for (int line : {259,260}) {
        vec2 clocks=raster_line_range(state.pattern,state.exceptions,float(line),double(state.base_width));
        float left=clamp_active_left(state,mode,256,float(line));
        vec2 h=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                        state.maximum_porch_clocks,false,false);
        vec2 window=clamp_sample_window(state.pattern,state.exceptions,float(line),state.width,
                                        state.base_width,h.x,h.y);
        float chosen=clamp_choose_sample(window,clamp_walk(2,uint(line)^0xbb67u));
        fetches.clear();
        clamp_horizontal_sample(1,2,vec2(2048,2048),vec2(2048,2048),state,mode,256,2,
                                float(line),chosen,window,clocks);
        if (fetches.size()!=16) throw std::runtime_error("missing aligned horizontal history");
        double current_clock=double(chosen)*state.base_width/state.width-clocks.x;
        vec2 previous_clocks=raster_line_range(state.previous_pattern,state.previous_exceptions,
                                                float(line),double(state.base_width));
        float previous_index=float(ceil(double(chosen)+(double(previous_clocks.x)-double(clocks.x))
                                        *state.width/double(state.base_width)));
        double previous_clock=double(previous_index)*state.base_width/state.width-previous_clocks.x;
        if (std::abs(current_clock-previous_clock)>state.base_width/state.width+0.001)
            throw std::runtime_error("field samples did not align");
        vec2 previous_window=clamp_sample_window(state.previous_pattern,state.previous_exceptions,float(line),
            state.width,state.base_width,h.x,h.y);
        vec2 expected=clamp_sample_taps(previous_window,previous_index,8);
        for (int i=0;i<8;++i) {
            if (fetches[8+i].sampler!=2) throw std::runtime_error("missing history fetch");
            near(fetches[8+i].index,expected.x+i);
        }
    }
    float line=30;
    vec2 clocks=raster_line_range(state.pattern,state.exceptions,line,double(state.base_width));
    float left=clamp_active_left(state,mode,256,line);
    vec2 porch=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                        state.maximum_porch_clocks,false,false);
    vec2 window=clamp_sample_window(state.pattern,state.exceptions,line,state.width,state.base_width,porch.x,porch.y);
    ClampState partial=state;
    vec2 previous_window=clamp_sample_window(state.previous_pattern,state.previous_exceptions,line,state.width,
                                              state.base_width,porch.x,porch.y);
    partial.previous_length=previous_window.x+2;
    fetches.clear();
    vec4 partial_result=clamp_horizontal_sample(1,2,vec2(2048,2048),vec2(2048,2048),partial,mode,256,2,
                                                line,window.x+10,window,clocks);
    if (fetches.size()!=8) throw std::runtime_error("partial history was not rejected");
    vec4 current_sum(0);
    for (Fetch f : fetches) {
        if (f.sampler!=1) throw std::runtime_error("partial history was sampled");
        current_sum+=signal(1,f.index);
    }
    check_vec(partial_result,current_sum*(1.0f/8));
    fetches.clear();
    partial_result=clamp_horizontal_sample(1,2,vec2(2048,2048),vec2(2048,2048),partial,mode,256,2,
                                           line,window.x,window,clocks);
    if (fetches.size()!=10) throw std::runtime_error("available partial history was not averaged");
    current_sum=vec4(0);
    vec4 history_sum(0);
    for (Fetch f : fetches) {
        if (f.sampler==1) current_sum+=signal(1,f.index);
        else if (f.sampler==2 && inside(f.index,previous_window,partial.previous_length))
            history_sum+=signal(2,f.index);
        else throw std::runtime_error("invalid partial history sample");
    }
    check_vec(partial_result,(current_sum*(1.0f/8)+history_sum*0.5f)*0.5f);

    int interlaced=timing_profile_select(1,vec2(256,448),60,0,0,0);
    ClampState longer=clamp_state(interlaced,vec2(256,448),vec2(2048,2048),
                                        vec2(2048,2048),2,0,32);
    float last=ceil(contract_frame_height(interlaced,448,2,0))-1;
    for (float current_line : {last,last-1}) {
        vec2 current_clocks=raster_line_range(longer.pattern,longer.exceptions,current_line,
                                               double(longer.base_width));
        float current_left=clamp_active_left(longer,interlaced,256,current_line);
        vec2 current_porch=clamp_horizontal_window(longer.horizontal_sync,
            min(current_left,longer.horizontal_porch_end),longer.maximum_porch_clocks,false,false);
        vec2 current_window=clamp_sample_window(longer.pattern,longer.exceptions,current_line,longer.width,
                                                longer.base_width,current_porch.x,current_porch.y);
        fetches.clear();
        clamp_horizontal_sample(1,2,vec2(2048,2048),vec2(2048,2048),longer,interlaced,256,2,
                                current_line,current_window.x,current_window,current_clocks);
        int history_count=0;
        for (Fetch f : fetches) if (f.sampler==2) ++history_count;
        if ((current_line==last && history_count!=0) ||
            (current_line!=last && history_count!=8))
            throw std::runtime_error("missing previous line was not handled independently");
    }

    double previous_estimate[2]={}, change_squares[2]={};
    noise_fixture=true;
    for (uint frame=2;frame<1026;++frame) {
        noise_frame=frame;
        ClampState v=clamp_state(mode,vec2(256,224),vec2(2048,2048),vec2(2048,2048),frame,0,32);
        double estimate[2]={};
        for (int i=0;i<32;++i) {
            double value=signal(1,v.vertical_taps.x+i).x+signal(2,v.vertical_taps.z+i).x;
            estimate[0]+=value/(4.0*32);
            if (i>=12 && i<20) estimate[1]+=value/(4.0*8);
        }
        if (frame>2) for (int j=0;j<2;++j)
            change_squares[j]+=(estimate[j]-previous_estimate[j])*(estimate[j]-previous_estimate[j]);
        previous_estimate[0]=estimate[0]; previous_estimate[1]=estimate[1];
    }
    noise_fixture=false;
    std::cout << "Fixed 32/8 field-change RMS ratio: "
              << std::sqrt(change_squares[0]/change_squares[1]) << '\n';
    if (std::sqrt(change_squares[0]/change_squares[1])>0.65)
        throw std::runtime_error("fixed vertical averaging did not reduce field flicker");

    ClampState s = clamp_state(mode, vec2(256,224), vec2(1,1), vec2(1,1), 0, 0, 32);
    check_vec(clamp_sample(1,2,vec2(1,1),vec2(0,0),s,mode,vec2(256,224),0), vec4(1,0,1,1));
    s = clamp_state(mode, vec2(256,224), vec2(2048,2048), vec2(2048,2048), 1, 0, 32);
    history_size = 1;
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(0,0),s,mode,vec2(256,224),1), vec4(1,0,1,1));
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(0,0),s,mode,vec2(256,224),1,false,true),
              vec4(1,0,1,1));
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true,true),
              signal(1,3));
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(s.packed_width,0),s,mode,vec2(256,224),1,true,true),
              vec4(0));
    fetches.clear();
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true),
              signal(1,3));
    if (fetches.size()!=1 || fetches[0].sampler!=1 || fetches[0].index!=3)
        throw std::runtime_error("clamp bypass did not read only the source sample");
    fetches.clear();
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(s.packed_width,0),s,mode,vec2(256,224),1,true),
              vec4(0));
    if (!fetches.empty()) throw std::runtime_error("clamp bypass read packed padding");
    s.valid = 0;
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true),
              signal(1,3));
    if (fetches.size()!=1) throw std::runtime_error("clamp bypass depends on porch geometry");
    fetches.clear();
    s.texture_fits = 0;
    check_vec(clamp_sample(1,2,vec2(2048,2048),vec2(0,0),s,mode,vec2(256,224),1,true),
              vec4(1,0,1,1));
    if (!fetches.empty()) throw std::runtime_error("clamp bypass read undersized texture");
}
'''
        checks = checks.replace('/* CASES */', ','.join(cases))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'clamp-rgb.cpp'
            exe = Path(temp) / 'clamp-rgb-test.exe'
            header = CPP_HEADER.replace('struct vec2 {', 'struct vec2 {\n    vec2() = default;', 1)
            source.write_text(header + harness + cpp_shader_source() + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
