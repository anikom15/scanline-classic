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
    def test_pipelines_use_domain_specific_clamps_without_feedback_aliases(self):
        for pipeline, shader in (('crt-rgb-sd', 'clamp-rgb'), ('crt-rgb-vga', 'clamp-rgb-vga')):
            data = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / f'{pipeline}.json')
                              .read_text(encoding='utf-8'))
            stages = list(data['shaders'].items())
            self.assertEqual(stages[0], ('clamp', shader))
            self.assertNotIn('CLAMP_RGB_PIXEL_DOMAIN', data.get('parameters', {}))
        yc = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / 'crt-yc-sd.json')
                        .read_text(encoding='utf-8'))
        self.assertEqual(list(yc['shaders'].items())[0], ('clamp-y', 'clamp-yc'))
        self.assertEqual(yc['shaders']['clamp-br'], 'clamp-ybr')
        self.assertLess(list(yc['shaders']).index('input'), list(yc['shaders']).index('clamp-br'))
        self.assertLess(list(yc['shaders']).index('clamp-br'), list(yc['shaders']).index('filter'))
        cv = json.loads((ROOT / 'presetdata' / 'pipelines' / 'disp' / 'crt-cv-sd.json')
                        .read_text(encoding='utf-8'))
        self.assertEqual(list(cv['shaders'].items())[:2], [('input', 'display-cv'), ('clamp-y', 'clamp-yc')])
        self.assertEqual(cv['shaders']['clamp-br'], 'clamp-ybr')
        self.assertLess(list(cv['shaders']).index('demod'), list(cv['shaders']).index('clamp-br'))
        self.assertLess(list(cv['shaders']).index('clamp-br'), list(cv['shaders']).index('filter'))
        for pipeline in ('rgb-ybr-cv-iq', 'rgb-yc-cv-iq', 'pce-cv-iq'):
            data = json.loads((ROOT / 'presetdata' / 'pipelines' / 'sys' / f'{pipeline}.json')
                              .read_text(encoding='utf-8'))
            self.assertEqual(list(data['shaders'].items())[-2:],
                             [('iq-cv', 'display-cv-rf-iq'), ('agc', 'agc')])
        for pipeline in ('rgb-ybr-cv', 'rgb-yc-cv', 'pce-cv'):
            data = json.loads((ROOT / 'presetdata' / 'pipelines' / 'sys' / f'{pipeline}.json')
                              .read_text(encoding='utf-8'))
            self.assertNotIn('agc', data['shaders'])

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

        for name in ('clamp-rgb', 'clamp-rgb-vga', 'clamp-yc', 'clamp-ybr',
                     'agc', 'display-yc-demod', 'display-ybr-filter', 'display-ypbpr'):
            source = expand(ROOT / 'shaders' / f'{name}.slang')
            if name != 'display-yc-demod':
                self.assertNotIn('ClampInputFeedback', source)
                self.assertNotIn('AgcInputFeedback', source)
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

    def test_generated_presets_do_not_request_clamp_or_agc_feedback(self):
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
        for (system, display), path in combinations.items():
            shader = shaders[display]
            with self.subTest(preset=path), tempfile.TemporaryDirectory() as temp:
                subprocess.run([sys.executable, str(ROOT / 'external' / 'presetgen' / 'presetgen.py'),
                                '--input', str(path),
                                '--output', temp, '--config', str(ROOT / 'presetdata' / 'presetgen.json')],
                               check=True, capture_output=True, text=True)
                presets = list(Path(temp).rglob('*.slangp'))
                self.assertEqual(len(presets), 1)
                lines = presets[0].read_text(encoding='utf-8').splitlines()
                self.assertTrue(any(line.startswith('shader') and shader in line for line in lines))
                self.assertFalse(any(' = ClampInput' in line for line in lines))
                if system.endswith('-iq'):
                    self.assertTrue(any(line.startswith('shader') and 'agc.slang' in line for line in lines))
                    self.assertFalse(any(' = AgcInput' in line for line in lines))

    def test_decoder_setup_compensates_gain_without_shifting_black(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'display-yc-demod.slang').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render()')
        main = main.replace('config.OutputSize.xy', 'config.OutputSize.xy()').replace(
            ').rg;', ').rg();')
        color = (ROOT / 'shaders' / 'include' / 'color.inc').read_text(encoding='utf-8')
        color_function = shader_function(color, 'vec3 yuv_to_ybr(')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::cos; using std::floor; using std::isinf;
using std::isnan; using std::sin;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
float mix(float a, float b, float t) { return a * (1.0f - t) + b * t; }
float mod(float a, float b) { return a - b * floor(a / b); }
struct vec2 {
    union { float x; float r; };
    union { float y; float g; };
    vec2(float a, float b) : x(a), y(b) {}
};
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x*b.x,a.y*b.y); }
vec2 operator*(float a, vec2 b) { return vec2(a*b.x,a*b.y); }
vec2 operator*(vec2 a, float b) { return b*a; }
vec2 operator+(vec2 a, vec2 b) { return vec2(a.x+b.x,a.y+b.y); }
vec2 mix(vec2 a, vec2 b, float t) { return (1.0f-t)*a+t*b; }
struct vec3 {
    float r, g, b;
    vec3(float a, float b, float c) : r(a), g(b), b(c) {}
    vec3(float a, vec2 b) : r(a), g(b.x), b(b.y) {}
};
struct vec4 {
    float r, g, b, a;
    vec4(float a=0, float b=0, float c=0, float d=0) : r(a), g(b), b(c), a(d) {}
    vec4(vec3 v, float a) : r(v.r), g(v.g), b(v.b), a(a) {}
    vec2 xy() const { return vec2(r,g); }
    vec2 rg() const { return vec2(r,g); }
};
struct ivec2 { int x, y; };
struct { vec4 OutputSize=vec4(4,4); } config;
vec2 vTexCoord(0,0);
float StorageWidth=4, TextureFits=1, ColorLock=1, DataLength=16;
float InitialSubcarrierPhaseFrac=0, Fsc=1, Fs=4, HorizontalFrequency=1, DecoderPal=0;
float DECODER_SETUP=0, PAL_DECODER_MODE=0, USER_COLOR=50, USER_TINT=0;
const float PI=3.14159265359f, CORRELATION=0.5f, COMB_ADJUST_X=0;
double FrameWidth=4;
vec4 vRasterPattern, FragColor, input;
ivec2 vRasterExceptions;
int Source=0;
vec4 fetch_input_sample(int, vec2, float, float, float) { return input; }
vec2 raster_position(vec4, ivec2, float, double) { return vec2(0,0); }
vec2 raster_line_range(vec4, ivec2, float, double) { return vec2(0,4); }
float carrier_phase(float, float, float, float) { return 0; }
float comb_system_phase_shift(float, float) { return 0; }
float comb_phase_offset(float, float, float) { return 0; }
float fetch_comb_line_sample(int, vec2, float, vec2, float, float, int) { return 0; }
float normalize_phase(float value) { return value; }
float smoothstep(float, float, float) { return 0; }
float comb_point_correlation(float, float) { return 0; }
'''
        checks = r'''
void near(float a, float b) {
    if (std::abs(a-b)>0.00001f) throw std::runtime_error("incorrect decoder setup compensation");
}
int main() {
    for (float lock : {0.0f,1.0f}) {
        ColorLock=lock;
        for (float setup : {0.0f,1.0f}) {
            DECODER_SETUP=setup;
            input=vec4(0,0,0,1);
            render();
            near(FragColor.r,0);
            input=vec4(0.4625f,0.185f,0,1);
            render();
            float gain=setup>0.5f ? 1.0f/0.925f : 1.0f;
            near(FragColor.r,0.4625f*gain);
            near(FragColor.g,0);
            near(FragColor.b,lock>0.5f ? 0.37f*gain/0.877283f : 0);
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'decoder-setup.cpp'
            executable = Path(temp) / 'decoder-setup'
            source.write_text(harness + color_function + '\n' + main + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_sampling_and_geometry(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        include = ROOT / 'shaders' / 'include'
        contract = (include / 'contract.inc').read_text(encoding='utf-8')
        raster = (include / 'raster-mapping.inc').read_text(encoding='utf-8')
        random = (include / 'random.inc').read_text(encoding='utf-8')
        clamp = (include / 'clamp.inc').read_text(encoding='utf-8')
        agc = (include / 'agc.inc').read_text(encoding='utf-8')
        region = (include / 'region-select.inc').read_text(encoding='utf-8')
        state = re.search(r'struct ClampState \{.*?\};', clamp, re.DOTALL).group()
        functions = '\n'.join(
            [shader_function(contract, signature) for signature in (
                'float contract_data_length(', 'float contract_pixel_packed_width(',
                'bool contract_pixel_texture_fits(', 'double contract_working_frame_width(')]
            + [shader_function(random, signature) for signature in ('uint hash_u32(', 'float hash_float(')]
            + [shader_function(raster, signature) for signature in (
                'float raster_clock_start(', 'vec2 raster_line_range(', 'vec2 raster_position(')]
            + [shader_function(region, signature) for signature in (
                'float region_resolve_525(', 'float region_default_decoder_setup(',
                'float region_resolve_decoder_setup(')]
            + [state]
            + [shader_function(clamp, signature) for signature in (
                'float clamp_walk(', 'float clamp_active_left(',
                'bool clamp_in_vertical_sync(',
                'vec2 clamp_horizontal_window(',
                'vec2 clamp_sample_window(', 'float clamp_choose_sample(',
                'vec2 clamp_sample_taps(', 'ClampState clamp_state(',
                'vec4 clamp_read_samples(', 'bool clamp_reference(',
                'vec4 clamp_sample_components(', 'vec4 clamp_chroma_sample(')]
        )
        sample = shader_function(clamp, 'vec4 clamp_sample(').replace(
            'vec4(input_value.r - offset.r, input_value.gba)',
            'vec4(input_value.x - offset.x, input_value.y, input_value.z, input_value.w)')
        functions = functions.replace('out vec4 reference', 'vec4& reference')
        agc_sample = shader_function(agc, 'vec4 agc_sample(').replace('.r', '.x')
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
                           lambda m: m.group(1) + ('' if m.group(2) else 'f'),
                           functions + '\n' + sample + '\n' + agc_sample)
        harness = r'''
#include <stdexcept>
#include <vector>
using std::min;
using std::isnan;
using std::abs;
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
bool border_fixture = false;
double fixture_width = 1;
double fixture_left = 0;
bool pce_fixture = false;
bool constant_fixture = false;
bool agc_fixture = false;
vec4 fixture_pattern;
ivec2 fixture_exceptions;
double agc_width = 1;
float agc_base_width = 1, agc_sync = 1, agc_vsync = 1, agc_left = 1;
float agc_gain = 1, agc_bias = 0, agc_sync_level = -0.4f;
vec2 raster_position(vec4 pattern, ivec2 exceptions, float index, double width);
vec2 raster_line_range(vec4 pattern, ivec2 exceptions, float line, double width);
double pce_width = 1;
double pce_left = 0;
double pce_top = 0;
vec4 signal(int sampler, float index) {
    if (constant_fixture) return vec4(0.25f);
    if (agc_fixture) {
        vec2 raster=raster_position(fixture_pattern,fixture_exceptions,index,agc_width);
        vec2 clocks=raster_line_range(fixture_pattern,fixture_exceptions,raster.y,double(agc_base_width));
        double clock=double(index)*agc_base_width/agc_width-clocks.x;
        bool sync=(clock<agc_sync)!=(raster.y<agc_vsync);
        float level=sync ? agc_sync_level : (raster.y>=agc_vsync && clock>=agc_left ? 0.6f : 0.0f);
        float value=agc_bias+agc_gain*level;
        return vec4(value,0.2f,0.3f,0.4f);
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
vec2 clamp_horizontal_window(float sync, float left, float maximum, float guard, bool vertical, bool legacy) {
    return clamp_horizontal_window(sync, left, maximum, guard, vertical, legacy, false);
}
vec4 clamp_sample(int source, vec2 size, vec2 pixel, ClampState state,
                      int mode, vec2 original, uint frame, bool bypass, bool luma_only) {
    return clamp_sample(source, size, pixel, state, mode, original, frame, bypass, luma_only, 16.0f);
}
vec4 clamp_sample(int source, vec2 size, vec2 pixel, ClampState state,
                      int mode, vec2 original, uint frame, bool bypass) {
    return clamp_sample(source, size, pixel, state, mode, original, frame, bypass, false);
}
vec4 clamp_sample(int source, vec2 size, vec2 pixel, ClampState state,
                      int mode, vec2 original, uint frame) {
    return clamp_sample(source, size, pixel, state, mode, original, frame, false, false);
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
void check_sample_windows(ClampState state, int mode, float source_width, float line) {
    for (unsigned i=0;i+1<fetches.size();++i) {
        Fetch f=fetches[i];
        if (f.sampler!=1) throw std::runtime_error("invalid clamp source");
        vec4 pattern=state.pattern;
        ivec2 exceptions=state.exceptions;
        float length=state.data_length;
        float width=state.packed_width;
        if (f.width!=width) throw std::runtime_error("wrong field packing");
        bool valid=false;
        for (float hline : {line, line>0 ? line-1 : 1}) {
            float left=clamp_active_left(state,mode,source_width,hline);
            bool sync=clamp_in_vertical_sync(state,mode,hline);
            vec2 hc=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                             state.maximum_porch_clocks,state.guard_clocks,sync,mode==0);
            vec2 hw=clamp_sample_window(pattern,exceptions,hline,state.width,state.base_width,hc.x,hc.y);
            if (inside(f.index,hw,length)) {
                vec2 clocks=raster_line_range(pattern,exceptions,hline,double(state.base_width));
                double clock=double(f.index)*double(state.base_width)/state.width-double(clocks.x);
                double guard=state.guard_clocks;
                double edge=sync ? (mode==0 ? min(state.horizontal_sync,max(left,0.0f))
                                             : state.horizontal_sync)
                                 : min(left,state.horizontal_porch_end);
                double start=sync ? guard : state.horizontal_sync+guard;
                if (clock+0.001 < start || clock >= edge-guard+0.001)
                    throw std::runtime_error("sample entered a guard interval");
                valid=true;
            }
        }
        if (!valid) throw std::runtime_error("sample escaped its field's safe windows");
    }
}
void check_guard_edges(ClampState state, int mode, float source_width, float line, float fs, bool measure_sync) {
    double guard=fs > 0 ? timing_profile_pixel_clock_exact_hz(mode)*0.1e-6 : 8.0;
    {
        vec4 pattern=state.pattern;
        ivec2 exceptions=state.exceptions;
        float length=state.data_length;
        float left=clamp_active_left(state,mode,source_width,line);
        bool sync=clamp_in_vertical_sync(state,mode,line)!=measure_sync;
        vec2 h=clamp_horizontal_window(state.horizontal_sync,min(left,state.horizontal_porch_end),
                                       state.maximum_porch_clocks,state.guard_clocks,sync,mode==0);
        vec2 window=clamp_sample_window(pattern,exceptions,line,state.width,state.base_width,h.x,h.y);
        window.y=min(window.y,length);
        if (window.y<=window.x) throw std::runtime_error("missing guarded sample window");
        vec2 clocks=raster_line_range(pattern,exceptions,line,double(state.base_width));
        double lower=sync ? 0.0 : state.horizontal_sync;
        double upper=sync ? (mode==0 ? min(state.horizontal_sync,max(left,0.0f))
                                     : state.horizontal_sync)
                          : min(left,state.horizontal_porch_end);
        for (float random : {0.0f,0.999999f}) {
            float chosen=clamp_choose_sample(window,random);
            vec2 taps=clamp_sample_taps(window,chosen,32);
            for (float index : {taps.x,taps.x+taps.y-1}) {
                double clock=double(index)*double(state.base_width)/state.width-double(clocks.x);
                if (clock-lower+0.001<guard || upper-clock+0.001<guard)
                    throw std::runtime_error("guard edge violated");
            }
        }
    }
}
int main() {
    vec2 h = clamp_horizontal_window(100, 400, 120, 8, false, false);
    near(h.x,108); near(h.y,220);
    h = clamp_horizontal_window(100, 180, 120, 8, false, false);
    near(h.x,108); near(h.y,172);
    h = clamp_horizontal_window(100, 115, 120, 8, false, false);
    if (h.y > h.x) throw std::runtime_error("overlapping guards admitted samples");
    h = clamp_horizontal_window(300, 300, 120, 8, true, false);
    near(h.x,188); near(h.y,292);
    h = clamp_horizontal_window(100, 60, 120, 8, true, true);
    near(h.x,8); near(h.y,52);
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
    if (!(step < unfiltered)) throw std::runtime_error("walk not temporally smoothed");

    for (float source_width : {256.0f, 348.0f}) {
        int md = timing_profile_select(4, vec2(source_width,240), 60, 0, 0, 0);
        fixture_left = source_width == 256 ? 510 : 676;
        for (float fs : {0.0f, 32.0f}) {
            for (uint frame = 0; frame < 32; ++frame) {
                ClampState t = clamp_state(md, vec2(source_width,240), vec2(2048,2048),
                                                 vec2(2048,2048), frame, 0, fs);
                if (t.valid < 0.5f) throw std::runtime_error("invalid Mega Drive state");
                near(t.guard_clocks, fs > 0 ? contract_fs_original(md)*0.1e-6f : 8.0f);
                near(t.active_left, float(fixture_left));
                near(t.horizontal_porch_end, source_width == 256 ? 500 : 572);
                vec2 porch = clamp_horizontal_window(t.horizontal_sync,
                    min(t.active_left, t.horizontal_porch_end), t.maximum_porch_clocks, t.guard_clocks, false, false);
                if (porch.y > t.horizontal_porch_end)
                    throw std::runtime_error("horizontal sample includes physical border");
                fixture_width = t.width;
                border_fixture = true;
                vec2 range = raster_line_range(t.pattern, t.exceptions, 30, t.width);
                float index = range.x + ceil(1000.0 * t.width / 3420.0);
                vec2 pixel(index - floor(index / t.packed_width) * t.packed_width,
                           floor(index / t.packed_width));
                fetches.clear();
                check_vec(clamp_sample(1,vec2(2048,2048),pixel,t,md,vec2(source_width,240),frame),
                          vec4(0.25f, 0.5f, 0.75f, 1.0f));
                check_sample_windows(t,md,source_width,30);
                border_fixture = false;
            }
        }
    }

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
                        vec4 result = clamp_sample(1,vec2(4096,1024),pixel,t,pce,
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
        clamp_sample(1,vec2(4096,1024),pixel,generic,0,vec2(256,54),0);
        if (fetches.empty()) throw std::runtime_error("invalid legacy sample");
        check_sample_windows(generic,0,256,float(line));
    }
    for (float width : {780.0f, 830.0f}) {
        generic = clamp_state(0, vec2(width,10), vec2(4096,1024), vec2(4096,1024), 0, 0, 0);
        vec2 range = raster_line_range(generic.pattern, generic.exceptions, 1, generic.width);
        float index = range.x + 300;
        vec2 pixel(index - floor(index / generic.packed_width) * generic.packed_width,
                   floor(index / generic.packed_width));
        fetches.clear();
        vec4 result = clamp_sample(1,vec2(4096,1024),pixel,generic,0,vec2(width,10),0);
        if (width == 830) {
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
                near(t.guard_clocks, fs > 0 ? contract_fs_original(c.mode)*0.1e-6f : 8.0f);
                for (float line : {0.0f, t.vertical_sync + 1.0f, last}) {
                    vec2 range = raster_line_range(t.pattern, t.exceptions, line, t.width);
                    float index = range.x;
                    vec2 pixel(index - floor(index / t.packed_width) * t.packed_width,
                               floor(index / t.packed_width));
                    fetches.clear();
                    vec4 result = clamp_sample(1,vec2(4096,4096),pixel,t,c.mode,
                                                   vec2(c.width,c.height),frame);
                    if (fetches.empty()) {
                        std::cerr << "invalid sample profile " << c.mode << " line " << line
                                  << " rate " << fs << " frame " << frame << '\n';
                        throw std::runtime_error("invalid catalog sample");
                    }
                    check_sample_windows(t,c.mode,c.width,line);
                    if (line != last) {
                        check_guard_edges(t,c.mode,c.width,line,fs,false);
                        check_guard_edges(t,c.mode,c.width,line,fs,true);
                    }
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
    ClampState narrow=state;
    narrow.active_left_tracks_line=0;
    narrow.active_left=narrow.horizontal_sync+2*narrow.guard_clocks;
    fetches.clear();
    check_vec(clamp_sample(1,vec2(2048,2048),pixel,narrow,mode,vec2(256,224),2),vec4(1,0,1,1));
    if (!fetches.empty()) throw std::runtime_error("overlapping normal guards admitted samples");
    constant_fixture=true;
    check_vec(clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),2),vec4(0));
    check_vec(clamp_chroma_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),
                                  2,false,16.0f),vec4(0.25f,0,0,0.25f));
    check_vec(clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),
                           2,false,true,16.0f),vec4(0,0.25f,0.25f,0.25f));
    check_vec(clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),
                           2,true,true,16.0f),vec4(0.25f));
    constant_fixture=false;
    fetches.clear();
    vec4 result=clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),2);
    check_sample_windows(state,mode,256,30);
    fetches.clear();
    vec4 yc=clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),2,false,true);
    vec4 raw=signal(1,index);
    near(yc.x,result.x);
    if (yc.y!=raw.y || yc.z!=raw.z || yc.w!=raw.w)
        throw std::runtime_error("Y/C clamp changed chroma or metadata");
    check_sample_windows(state,mode,256,30);
    for (float sample_count : {1.0f, 16.0f, 32.0f}) {
        fetches.clear();
        vec4 value=clamp_sample(1,vec2(2048,2048),pixel,state,mode,vec2(256,224),
                                2,false,false,sample_count);
        vec4 total(0);
        int groups[2]={};
        for (unsigned i=0;i+1<fetches.size();++i) {
            Fetch f=fetches[i];
            if (f.sampler!=1) throw std::runtime_error("clamp sampled another field");
            float sample_line=raster_position(state.pattern,state.exceptions,f.index,state.width).y;
            if (sample_line!=30 && sample_line!=29)
                throw std::runtime_error("clamp sampled another line");
            int group=sample_line==30 ? 0 : 1;
            ++groups[group];
            total+=signal(f.sampler,f.index);
        }
        for (int count : groups)
            if (count!=int(sample_count)) throw std::runtime_error("wrong horizontal sample count");
        vec4 horizontal_average=total*(0.5f/sample_count);
        check_vec(value,signal(1,index)-horizontal_average);
        if (fetches.size()!=unsigned(2*sample_count+1))
            throw std::runtime_error("unexpected clamp sample count");
        check_sample_windows(state,mode,256,30);
    }

    ClampState first_state=clamp_state(mode,vec2(256,224),vec2(2048,2048),
                                              vec2(2048,2048),0,0,32);
    range=raster_line_range(first_state.pattern,first_state.exceptions,30,first_state.width);
    index=range.x+300;
    pixel=vec2(index-floor(index/first_state.packed_width)*first_state.packed_width,
               floor(index/first_state.packed_width));
    fetches.clear();
    constant_fixture=true;
    vec4 first_result=clamp_sample(1,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0);
    check_vec(first_result,vec4(0));
    for (Fetch f : fetches) if (f.sampler!=1) throw std::runtime_error("first field read history");
    for (float sample_count : {1.0f, 32.0f}) {
        fetches.clear();
        check_vec(clamp_sample(1,vec2(2048,2048),pixel,first_state,
                               mode,vec2(256,224),0,false,false,sample_count),vec4(0));
        if (fetches.size()!=unsigned(2*sample_count+1))
            throw std::runtime_error("wrong first-field horizontal sample count");
        for (Fetch f : fetches) if (f.sampler!=1) throw std::runtime_error("first field read history");
    }
    constant_fixture=false;
    fetches.clear();
    first_result=clamp_sample(1,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0);
    fetches.clear();
    yc=clamp_sample(1,vec2(2048,2048),pixel,first_state,mode,vec2(256,224),0,false,true);
    raw=signal(1,index);
    near(yc.x,first_result.x);
    if (yc.y!=raw.y || yc.z!=raw.z || yc.w!=raw.w)
        throw std::runtime_error("first-field Y/C clamp differs from RGB luma sampling");
    for (Fetch f : fetches) if (f.sampler!=1) throw std::runtime_error("first-field Y/C clamp read history");

    near(region_resolve_decoder_setup(0,60,1),0);
    near(region_resolve_decoder_setup(0,60,2),1);
    near(region_resolve_decoder_setup(0,60,3),0);
    near(region_resolve_decoder_setup(0,50,2),0);
    near(region_resolve_decoder_setup(1,60,2),0);
    near(region_resolve_decoder_setup(2,50,1),1);
    if (!isnan(region_resolve_decoder_setup(0,0,1)))
        throw std::runtime_error("invalid automatic setup did not propagate");

    agc_fixture=true;
    for (uint frame : {0u,2u}) {
        ClampState a=clamp_state(mode,vec2(256,224),vec2(2048,2048),vec2(2048,2048),frame,0,32);
        fixture_pattern=a.pattern; fixture_exceptions=a.exceptions;
        agc_width=a.width; agc_base_width=a.base_width; agc_sync=a.horizontal_sync;
        agc_vsync=a.vertical_sync; agc_left=a.active_left;
        agc_gain=frame==0 ? 2 : 1;
        agc_bias=0.11f;
        for (float line : {0.0f,a.vertical_sync,30.0f}) {
            bool vertical=clamp_in_vertical_sync(a,mode,line);
            float left=clamp_active_left(a,mode,256,line);
            vec2 sync_clocks=clamp_horizontal_window(a.horizontal_sync,min(left,a.horizontal_porch_end),
                a.maximum_porch_clocks,a.guard_clocks,vertical,false,true);
            vec2 porch_clocks=clamp_horizontal_window(a.horizontal_sync,min(left,a.horizontal_porch_end),
                a.maximum_porch_clocks,a.guard_clocks,vertical,false,false);
            vec2 sync_window=clamp_sample_window(a.pattern,a.exceptions,line,a.width,a.base_width,
                                                  sync_clocks.x,sync_clocks.y);
            vec2 porch_window=clamp_sample_window(a.pattern,a.exceptions,line,a.width,a.base_width,
                                                   porch_clocks.x,porch_clocks.y);
            float sync_index=clamp_choose_sample(sync_window,0.5f);
            float porch_index=clamp_choose_sample(porch_window,0.5f);
            vec2 sync_pixel(sync_index-floor(sync_index/a.packed_width)*a.packed_width,
                            floor(sync_index/a.packed_width));
            vec2 porch_pixel(porch_index-floor(porch_index/a.packed_width)*a.packed_width,
                             floor(porch_index/a.packed_width));
            for (float samples : {1.0f,32.0f}) {
                fetches.clear();
                agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),frame,false,samples,0);
                unsigned expected=unsigned(4*samples+1);
                if (fetches.size()!=expected) throw std::runtime_error("AGC sample control was not applied");
            }
            for (float setup : {0.0f,1.0f}) {
                fetches.clear();
                vec4 sync_value=agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                           frame,false,16,setup);
                for (Fetch f : fetches)
                    if (f.sampler!=1) throw std::runtime_error("AGC sampled another field");
                vec4 porch_value=agc_sample(1,vec2(2048,2048),porch_pixel,a,mode,vec2(256,224),
                                            frame,false,16,setup);
                near(sync_value.x-porch_value.x,-0.4f-0.075f*setup);
                near(porch_value.x,agc_bias*(0.4f+0.075f*setup)/(0.4f*agc_gain));
                near(sync_value.y,0); near(sync_value.z,0);
            }
            fetches.clear();
            vec4 bypassed=agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                     frame,true,16,1);
            near(bypassed.x,signal(1,sync_index).x);
            if (fetches.size()!=1) throw std::runtime_error("AGC bypass sampled references");
            agc_sync_level=0;
            check_vec(agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                 frame,false,16,0),vec4(1,0,1,1));
            agc_sync_level=0.4f;
            check_vec(agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                 frame,false,16,0),vec4(1,0,1,1));
            agc_sync_level=-0.0000002f;
            check_vec(agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                 frame,false,16,0),vec4(1,0,1,1));
            agc_sync_level=-0.4f;
            check_vec(agc_sample(1,vec2(2048,2048),sync_pixel,a,mode,vec2(256,224),
                                 frame,false,16,std::numeric_limits<float>::quiet_NaN()),vec4(1,0,1,1));
            check_vec(agc_sample(1,vec2(2048,2048),vec2(a.packed_width,0),a,mode,vec2(256,224),
                                 frame,false,16,0),vec4(0));
        }
    }
    agc_fixture=false;

    ClampState s = clamp_state(mode, vec2(256,224), vec2(1,1), vec2(1,1), 0, 0, 32);
    check_vec(clamp_sample(1,vec2(1,1),vec2(0,0),s,mode,vec2(256,224),0), vec4(1,0,1,1));
    s = clamp_state(mode, vec2(256,224), vec2(2048,2048), vec2(2048,2048), 1, 0, 32);
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true,true),
              signal(1,3));
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(s.packed_width,0),s,mode,vec2(256,224),1,true,true),
              vec4(0));
    fetches.clear();
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true),
              signal(1,3));
    if (fetches.size()!=1 || fetches[0].sampler!=1 || fetches[0].index!=3)
        throw std::runtime_error("clamp bypass did not read only the source sample");
    fetches.clear();
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(s.packed_width,0),s,mode,vec2(256,224),1,true),
              vec4(0));
    if (!fetches.empty()) throw std::runtime_error("clamp bypass read packed padding");
    s.valid = 0;
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(3,0),s,mode,vec2(256,224),1,true),
              signal(1,3));
    if (fetches.size()!=1) throw std::runtime_error("clamp bypass depends on porch geometry");
    fetches.clear();
    s.texture_fits = 0;
    check_vec(clamp_sample(1,vec2(2048,2048),vec2(0,0),s,mode,vec2(256,224),1,true),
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
