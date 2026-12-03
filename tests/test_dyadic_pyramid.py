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
from pathlib import Path

from scripts.generate_timing_profiles import generate_source


ROOT = Path(__file__).resolve().parent.parent


def timing_profile_source():
    data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
    return generate_source(data)


def shader_function(source, signature):
    start = source.index(signature)
    opening = source.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


class DyadicPyramidTests(unittest.TestCase):
    def test_sync_tracks_exceptional_physical_line_boundaries(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        sync = (ROOT / 'shaders' / 'sys-sync.slang').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        state = re.search(r'struct SyncState\s*\{[^}]+\};', sync)
        if state is None:
            raise ValueError('Missing SyncState')
        fragment = sync.split('#pragma stage fragment', 1)[1]
        shader_code = '\n'.join((
            state.group(),
            shader_function(profiles, 'vec2 timing_profile_raster_position('),
            shader_function(profiles, 'float timing_profile_horizontal_sync_cycles('),
            shader_function(profiles, 'float timing_profile_vertical_sync_lines('),
            shader_function(fragment, 'vec4 fetch_source_texel('),
            shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::max;
using uint = unsigned int;
float max(float x, double y) { return std::max(x,float(y)); }
struct vec2 {
    float x,y;
    vec2(float a=0,float b=0): x(a),y(b) {}
};
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec3 { float r,g,b; vec3(float a,float c,float d): r(a),g(c),b(d) {} };
struct vec4 {
    vec3 rgb; float a;
    vec4(float v): rgb(v,v,v),a(v) {}
    vec4(float a,float b,float c,float d): rgb(a,b,c),a(d) {}
    vec4(vec3 c,float d): rgb(c),a(d) {}
};
struct ivec2 { int x,y; ivec2(int a,int b): x(a),y(b) {} };
struct Size { float x,y; vec2 xy; };
struct { Size OriginalSize, OutputSize, SourceSize; uint FrameCount; } config;
vec2 vTexCoord, SyncDimensions; vec4 FragColor(0); int Source;
int mode; float field_odd, sync_type;
#define TIMING_PROFILE_MODE mode
#define FIELD_ODD field_odd
#define SYS_SYNC_TYPE sync_type
#define raster_position(pattern, span, index, width) timing_profile_raster_position(mode, config.OriginalSize.y, config.FrameCount, field_odd, index, width)
const float BLANKING_APPROX_FRACTION=0.07f;
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
vec4 texelFetch(int, ivec2, int) { return vec4(0.1f,0.2f,0.3f,1); }
'''
        checks = r'''
int main() {
    config.OutputSize={1024,512,{1024,512}};
    config.SourceSize=config.OutputSize;
    vSyncState.base_frame_width=1364; vSyncState.frame_height=262;
    vSyncState.active_left_base=252; vSyncState.active_top=18;
    vSyncState.active_source_height=239; vSyncState.clock_factor=4;
    vSyncState.clocks_per_line=1364; vSyncState.packed_width=1024;
    vSyncState.texture_fits=1; mode=1; field_odd=0; config.FrameCount=1;
    config.OriginalSize={256,239,{256,239}};
    vSyncState.data_length=357364;
    auto sample = [](int index, float expected) {
        int x=index%1024, y=index/1024;
        SyncDimensions=vec2(timing_profile_horizontal_sync_cycles(mode, 0),
                            timing_profile_vertical_sync_lines(mode, 0));
        vTexCoord=vec2((x+0.5f)/1024,(y+0.5f)/512);
        render_sample();
        if (std::abs(FragColor.a-expected)>1e-5f)
            throw std::runtime_error("sync differs at physical line boundary");
    };
    for (int profile : {1,3}) {
        mode=profile;
        for (int line : {3,17,18,240,241,256,257,258,259,260,261}) {
            int start=line*1364-(line>258 ? 4 : 0);
            sample(start, -0.4f);
            sample(start+99, -0.4f);
            sample(start+100, 0.0f);
            sample(start+251, 0.0f);
            sample(start+252, 0.0f);
        }
        sample(2*1364+1363, -0.4f);
        sample(3*1364+100, 0.0f);
        sample(258*1364+1359, 0.0f);
        sample(259*1364-4, -0.4f);
    }
    sample(357364, 0.0f);
    sync_type=1;
    sample(18*1364+99, -1.4f);
    sample(18*1364+100, 0.0f);
    sync_type=2;
    int index=18*1364+99;
    vTexCoord=vec2((index%1024+0.5f)/1024,(index/1024+0.5f)/512);
    render_sample();
    if (std::abs(FragColor.rgb.g+0.2f)>1e-5f || FragColor.a!=0)
        throw std::runtime_error("sync on green mismatch");
    sync_type=0;
    mode=2; config.FrameCount=0; config.OriginalSize={256,478,{256,478}};
    vSyncState.frame_height=312; vSyncState.active_source_height=239;
    vSyncState.data_length=425572;
    sample(18*1364+3, 0.0f);
    sample(18*1364+4, -0.4f);
    sample(311*1364+4, -0.4f);
    sample(425571, 0.0f);
    sample(425572, 0.0f);
    for (int profile : {1,2,3}) {
        mode=profile;
        bool pal=profile==2;
        for (int parity : {0,1}) {
            config.FrameCount=pal ? 1-parity : parity;
            config.OriginalSize={256,478,{256,478}};
            vSyncState.frame_height=pal ? 313-parity : 263-parity;
            vSyncState.data_length=vSyncState.frame_height*1364+(pal && parity ? 4 : 0);
            sample(2*1364+1363, -0.4f);
            sample(3*1364+99, -0.4f);
            sample(3*1364+100, 0.0f);
            sample(18*1364+252, 0.0f);
        }
    }
    mode=0; config.OriginalSize={256,224,{256,224}};
    vSyncState.frame_height=262; vSyncState.active_top=19;
    vSyncState.active_left_base=170; vSyncState.active_source_height=224;
    vSyncState.data_length=262*1364;
    sample(3*1364+200, -0.4f);
    sample(19*1364+100, 0.0f);
    mode=5; config.FrameCount=0; config.OriginalSize={320,240,{320,240}};
    config.OutputSize={1024,1024,{1024,1024}}; config.SourceSize=config.OutputSize;
    vSyncState.base_frame_width=3413; vSyncState.frame_height=263;
    vSyncState.data_length=897487;
    auto psx_sample = [](int index, float expected) {
        int x=index%1024, y=index/1024;
        SyncDimensions=vec2(timing_profile_horizontal_sync_cycles(mode, 0),
                            timing_profile_vertical_sync_lines(mode, 0));
        vTexCoord=vec2((x+0.5f)/1024,(y+0.5f)/1024);
        render_sample();
        if (std::abs(FragColor.a-expected)>1e-5f)
            throw std::runtime_error("PSX sync mismatch");
    };
    psx_sample(3411, -0.4f);
    psx_sample(3412, -0.4f);
    psx_sample(3412+99, -0.4f);
    psx_sample(3412+100, 0.0f);
    psx_sample(6825, -0.4f);
    psx_sample(6825+100, 0.0f);
    psx_sample(897486, 0.0f);
    psx_sample(897487, 0.0f);
    mode=6; config.OriginalSize.y=576; config.FrameCount=0;
    config.OutputSize={1024,2048,{1024,2048}}; config.SourceSize=config.OutputSize;
    vSyncState.base_frame_width=3405; vSyncState.frame_height=312;
    vSyncState.data_length=1062360;
    auto pal_sample = [](int index, float expected) {
        int x=index%1024, y=index/1024;
        SyncDimensions=vec2(timing_profile_horizontal_sync_cycles(mode, 0),
                            timing_profile_vertical_sync_lines(mode, 0));
        vTexCoord=vec2((x+0.5f)/1024,(y+0.5f)/2048);
        render_sample();
        if (std::abs(FragColor.a-expected)>1e-5f)
            throw std::runtime_error("PSX PAL sync mismatch");
    };
    pal_sample(3404, -0.4f);
    pal_sample(3405+99, -0.4f);
    pal_sample(3405+100, 0.0f);
    pal_sample(1062360, 0.0f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'sync-raster.cpp'
            executable = Path(temp) / 'sync-raster'
            path.write_text(harness + state.group() + '\nSyncState vSyncState;\n'
                            + shader_code[len(state.group()):] + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(path), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_sync_uses_profile_blanking_and_rejects_overflow(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        sync = (ROOT / 'shaders' / 'sys-sync.slang').read_text(encoding='utf-8')
        profiles = timing_profile_source()
        state = re.search(r'struct SyncState\s*\{[^}]+\};', sync)
        if state is None:
            raise ValueError('Missing SyncState')
        shader_code = '\n'.join((
            state.group(),
            shader_function(profiles, 'float timing_profile_top_blank_lines('),
            shader_function(profiles, 'float timing_profile_left_blank_cycles('),
            shader_function(profiles, 'float timing_profile_centered_overscan('),
            shader_function(profiles, 'float timing_profile_nominal_width('),
            shader_function(profiles, 'float timing_profile_clock_factor('),
            shader_function(profiles, 'float timing_profile_active_top('),
            shader_function(profiles, 'float timing_profile_active_left('),
            shader_function(profiles, 'float timing_profile_storage_length('),
            shader_function(sync, 'SyncState compute_sync_state()'),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
using std::ceil; using std::floor; using std::max;
using uint = unsigned int;
float max(float x, double y) { return std::max(x,float(y)); }
struct vec2 { float x, y; };
struct Size { float x, y; vec2 xy; };
struct { Size OriginalSize, OutputSize, SourceSize; float OriginalFPS; unsigned FrameCount; } config;
int mode; float height, factor, parity; bool interlaced;
float uintBitsToFloat(unsigned int) { return std::numeric_limits<float>::quiet_NaN(); }
template<typename... T> float contract_frame_width(T...) { return 1364; }
template<typename... T> float contract_frame_height(T...) { return height; }
float contract_data_length(float width, float lines) { return width * lines; }
float contract_pixel_packed_width(float) { return 1024; }
bool contract_pixel_texture_fits(vec2, float, float) { return true; }
template<typename... T> float contract_clocks_per_line(T...) { return 1364; }
template<typename... T> float contract_clock_factor(T...) { return factor; }
template<typename... T> float contract_is_interlaced(T...) { return interlaced ? 1 : 0; }
template<typename... T> float contract_field_parity(T...) { return parity; }
float timing_profile_first_field_odd(int, float) { return 0; }
#define TIMING_PROFILE_MODE mode
#define V_FREQ_MODE 0
#define V_FREQ 0
#define SC_FREQ_MODE 0
#define SC_FREQ 0
#define PIXEL_CLOCK_MODE 0
#define PIXEL_CLOCK 0
#define H_FREQ_MODE 0
#define H_FREQ 0
#define H_BLANK_FUZZ 0
#define FIELD_ODD 0
'''
        checks = r'''
#include <stdexcept>
int main() {
    config.OriginalSize={256,224,{256,224}};
    height=262; factor=4; interlaced=false; parity=0; mode=1;
    SyncState s=compute_sync_state();
    if (s.active_top!=18 || s.active_left_base!=252 || s.texture_fits!=1)
        throw std::runtime_error("profile blanking mismatch");
    config.OriginalSize={512,478,{512,478}};
    height=262; factor=2; interlaced=true; parity=1;
    s=compute_sync_state();
    if (s.active_top!=18 || s.active_left_base!=252 || s.active_source_height!=239)
        throw std::runtime_error("interlaced profile blanking mismatch");
    config.OriginalSize={400,224,{400,224}};
    factor=4; interlaced=false;
    if (compute_sync_state().texture_fits!=0)
        throw std::runtime_error("oversized picture was not rejected");
    config.OriginalSize={256,224,{256,224}};
    height=224;
    if (compute_sync_state().texture_fits!=0)
        throw std::runtime_error("oversized field picture was not rejected");
    height=262;
    mode=0;
    s=compute_sync_state();
    if (s.active_top!=19 || s.active_left_base!=170)
        throw std::runtime_error("legacy centering changed");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'sync.cpp'
            executable = Path(temp) / 'sync-test'
            path.write_text(harness + shader_code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(path), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_noise_pipelines_read_the_send_source_directly(self):
        root = ROOT / 'presetdata' / 'pipelines' / 'sys'
        pipelines = (
            'rgb.json', 'rgb-vga.json', 'famicom-rgb.json', 'famicom-yc.json',
            'rgb-yc.json', 'rgb-yc-cv.json',
            'rgb-ybr-yc.json', 'rgb-ybr-cv.json',
        )
        for name in pipelines:
            with self.subTest(pipeline=name):
                pipeline_root = ROOT / 'presetdata_legacy' / 'pipelines' / 'sys' if name == 'rgb-yc-cv.json' else root
                data = json.loads((pipeline_root / name).read_text(encoding='utf-8'))
                pixel = name in ('rgb.json', 'rgb-vga.json', 'famicom-rgb.json')
                self.assertEqual(data['shaders']['noise-txrx'], 'noise-txrx-pixel' if pixel else 'noise-txrx-dsp')
                keys = list(data['shaders'])
                self.assertEqual(keys[keys.index('noise-txrx') - 1], 'amp')
                self.assertNotIn('amp', data['options'])
                self.assertNotIn('deltav', keys)
                self.assertFalse(any(key.startswith('mip') for key in keys))
                previous_sizes = [
                    data['options'][key]['scale']
                    for key in keys[:keys.index('noise-txrx')]
                    if 'scale' in data['options'].get(key, {})
                ]
                self.assertEqual(previous_sizes[-1], [2048.0, 2048.0] if pixel else [1024.0, 1024.0])

        for name in ('rgb-vga.json', 'famicom-rgb.json', 'famicom-rgb-ttl.json'):
            with self.subTest(pipeline=name):
                data = json.loads((root / name).read_text(encoding='utf-8'))
                self.assertNotIn('bandlimit', data['options'])

    def test_iq_noise_uses_half_rate_packed_geometry(self):
        pipeline = json.loads((ROOT / 'presetdata' / 'pipelines' / 'sys'
                               / 'rgb-ybr-cv-iq.json').read_text(encoding='utf-8'))
        stages = list(pipeline['shaders'].items())
        index = stages.index(('cv-iq', 'cv-rf-iq'))
        self.assertEqual(stages[index - 1:index + 5], [
            ('noise-cv', 'noise-txrx-dsp'), ('cv-iq', 'cv-rf-iq'),
            ('iq-tx-filter', 'iq-tx-filter'), ('noise-txrx', 'noise-txrx-iq'),
            ('iq-rx-filter', 'iq-rx-filter'), ('iq-cv', 'iq-rf-cv'),
        ])
        wrapper = (ROOT / 'shaders' / 'noise-txrx-iq.slang').read_text(encoding='utf-8')
        self.assertIn('#define SEND_IQ_DOMAIN', wrapper)
        self.assertIn('#include "noise-txrx-common.inc"', wrapper)
        common = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        aliases = []
        for variant in ('noise-txrx-dsp', 'noise-txrx-iq'):
            source = (ROOT / 'shaders' / f'{variant}.slang').read_text(encoding='utf-8')
            names = re.findall(r'^\s*#pragma name\s+(\w+)', source + '\n' + common, re.MULTILINE)
            self.assertEqual(len(names), 1)
            aliases.append(names[0])
        self.assertEqual(len(set(aliases)), len(aliases))

        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        contract = (ROOT / 'shaders' / 'contract.inc').read_text(encoding='utf-8')
        dsp = (ROOT / 'shaders' / 'dsp.inc').read_text(encoding='utf-8')
        raster = (ROOT / 'shaders' / 'raster-mapping.inc').read_text(encoding='utf-8')
        state = re.search(r'struct NoiseTxRxState\s*\{[^}]+\};', noise).group()
        functions = '\n'.join((
            state,
            shader_function(contract, 'float contract_data_length('),
            shader_function(contract, 'float contract_pixel_packed_width('),
            shader_function(contract, 'bool contract_pixel_texture_fits('),
            shader_function(dsp, 'int dyadic_max_lod('),
            shader_function(noise, 'NoiseTxRxState compute_noise_state('),
            re.sub(r'(?<=\d)lf\b', '', raster),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::sqrt; using std::log2; using std::exp2;
using std::max; using std::min; using std::isnan; using std::isinf;
float max(float x, double y) { return std::max(x,float(y)); }
using uint = unsigned int;
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
struct vec4 { float x,y,z,w; vec4(float a=0): x(a),y(a),z(a),w(a) {}
    vec4(float a,float b,float c,float d): x(a),y(b),z(c),w(d) {} };
struct ivec2 { int x,y; ivec2(int a,int b): x(a),y(b) {} };
const ivec2 TIMING_RASTER_EXCEPTIONS[] = {ivec2(3,-1)};
float uintBitsToFloat(uint) { return std::numeric_limits<float>::quiet_NaN(); }
struct Size { float y; vec2 xy; };
struct { Size OriginalSize,OutputSize,SourceSize; float OriginalFPS; } config;
struct { uint FrameCount; float FIELD_ODD; } global;
float length_override;
#define TIMING_PROFILE_MODE timingProfileMode
#define V_FREQ_MODE 0
#define V_FREQ 0
#define SC_FREQ_MODE 0
#define SC_FREQ 0
#define PIXEL_CLOCK_MODE 0
#define PIXEL_CLOCK 0
#define H_FREQ_MODE 0
#define H_FREQ 0
#define DSP_WORKING_FS 32.0
#define DSP_SD_WORKING_FS 32000000.0
#define DSP_SD_IQ_WORKING_FS (DSP_SD_WORKING_FS / 2.0)
#define OPTION_XTALK_SAMPLE_COUNT 11
double contract_working_frame_width(...) { return 1365.0; }
float contract_subcarrier_freq_hz(...) { return 3579545.0f; }
double timing_profile_rate_width(int, double width, double) { return width; }
float contract_frame_height(...) { return 262.0; }
float timing_profile_storage_length(int, float, uint, float, double width, float) {
    if (width != 1365.0) throw std::runtime_error("storage length uses wrong rate");
    return length_override;
}
'''
        checks = r'''
int main() {
    for (float length : {2000.0f, 2001.0f, 524289.0f}) {
        length_override = length;
        config.SourceSize.xy = config.OutputSize.xy = vec2(1024,1024);
        NoiseTxRxState state = compute_noise_state(1);
#ifdef SEND_IQ_DOMAIN
        float expected_length = ceil(length / 2.0);
        double expected_width = 682.5;
#else
        float expected_length = length;
        double expected_width = 1365.0;
#endif
        if (state.data_length != expected_length || state.frame_width != expected_width ||
            state.storage_width != contract_pixel_packed_width(expected_length) || state.texture_fits != 1 ||
            state.max_lod != dyadic_max_lod(int(expected_length), OPTION_XTALK_SAMPLE_COUNT))
            throw std::runtime_error("incorrect noise geometry");
        config.SourceSize.xy = vec2(state.storage_width - 1,1024);
        if (compute_noise_state(1).texture_fits != 0)
            throw std::runtime_error("undersized IQ input accepted");
        config.SourceSize.xy = vec2(1024,1024);
        config.OutputSize.xy = vec2(1024,0);
        if (compute_noise_state(1).texture_fits != 0)
            throw std::runtime_error("undersized IQ output accepted");
    }
#ifdef SEND_IQ_DOMAIN
    vec4 pattern(3412,3413,3412,262);
    for (ivec2 span : {ivec2(-1,0), ivec2(0,0), ivec2(0,1)}) {
        for (int i=0; i<5000; ++i) {
            vec2 iq = raster_position(pattern, span, float(i), 682.5);
            vec2 cv = raster_position(pattern, span, float(2*i), 1365.0);
            if (iq.y != cv.y) throw std::runtime_error("IQ raster line differs");
        }
    }
#endif
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'noise-geometry.cpp'
            source.write_text(harness + functions + checks, encoding='utf-8')
            for iq in (False, True):
                executable = Path(temp) / ('noise-iq' if iq else 'noise-dsp')
                flags = ['-DSEND_IQ_DOMAIN'] if iq else []
                subprocess.run([compiler, '-std=c++17', '-O0', *flags, str(source),
                                '-o', str(executable)], check=True)
                subprocess.run([str(executable)], check=True)

    def test_trace_crosstalk_sources_and_carrier(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        dsp = (ROOT / 'shaders' / 'dsp.inc').read_text(encoding='utf-8')
        color = (ROOT / 'shaders' / 'color.inc').read_text(encoding='utf-8')
        functions = '\n'.join((
            shader_function(dsp, 'float carrier_phase('),
            shader_function(color, 'vec3 rgb_to_luma_chroma('),
            shader_function(noise, 'float trace_subcarrier('),
            shader_function(noise, 'vec3 trace_crosstalk_drive('),
            shader_function(noise, 'vec4 apply_trace_noise('),
            shader_function(noise, 'vec4 sample_noise_signal('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::cos; using std::floor; using std::max;
const float PI = 3.14159265359f, EPS = 1.19209289551e-7f;
float fract(float x) { return x - floor(x); }
struct vec2 { float x=0, y=0; };
struct vec3 { float r,g,b; vec3(float x, float y, float z): r(x),g(y),b(z) {} };
vec3 operator+(vec3 a, vec3 b) { return {a.r+b.r,a.g+b.g,a.b+b.b}; }
vec3 operator*(float s, vec3 v) { return {s*v.r,s*v.g,s*v.b}; }
struct vec4 {
    union { struct { float r,g,b,a; }; };
    vec3 rgb;
    vec4(float x, float y, float z, float w): r(x),g(y),b(z),a(w),rgb(x,y,z) {}
    vec4(vec3 v, float w): r(v.r),g(v.g),b(v.b),a(w),rgb(v) {}
};
float dot(vec3 a, vec3 b) { return a.r*b.r + a.g*b.g + a.b*b.b; }
const vec3 RGB_TO_Y_601(0.299f, 0.587f, 0.114f);
struct NoiseTxRxState {
    float storage_width, data_length, fs, fsc, initial_subcarrier_phase_frac;
};
struct { struct { vec2 xy; } SourceSize; } config;
struct { float TRACE_LAYOUT; } global;
int Source;
vec4 fetch_input_sample(int, vec2, float index, float, float) {
    return index == 0 ? vec4(1,0,0,100) : vec4(0,0.299f/0.587f,0,-100);
}
#define TRACE_NOISE
'''
        checks = r'''
void near(float actual, float expected) {
    if (std::abs(actual-expected) > 0.00002f) throw std::runtime_error("trace mismatch");
}
int main() {
    NoiseTxRxState state{10, 10, 12, 1, 0};
    for (int channel=0; channel<4; ++channel) {
        vec4 v(channel==0,channel==1,channel==2,channel==3);
        vec3 result = trace_crosstalk_drive(v);
        const float expected[4][3] = {{0,1,0.5f},{1,0,1},{0.5f,1,0},{1.0f/3,0.5f,1}};
        near(result.r,expected[channel][0]);
        near(result.g,expected[channel][1]);
        near(result.b,expected[channel][2]);
    }
    vec4 result = apply_trace_noise(vec4(1,2,3,-0.4f),vec4(1,0,0,0),0.25f,0.5f,1);
    near(result.r,1.25f); near(result.g,2.5f); near(result.b,3.25f); near(result.a,-0.4f);
    global.TRACE_LAYOUT = 0;
    near(sample_noise_signal(0,state).a,0);
    global.TRACE_LAYOUT = 1;
    near(sample_noise_signal(0,state).a,0.299f);
    near(sample_noise_signal(1,state).a,0.299f);
    near(sample_noise_signal(-1,state).a,0.299f);
    global.TRACE_LAYOUT = 2;
    near(sample_noise_signal(0,state).a,1.0f + 1.0f/3 + 1.0f/5);
    state.initial_subcarrier_phase_frac = 0.125f;
    float expected = cos(2*PI*(1.0f/12 + 0.125f))
        + cos(2*PI*(3.0f/12 + 0.125f))/3
        + cos(2*PI*(5.0f/12 + 0.125f))/5;
    near(sample_noise_signal(1,state).a,expected);
    state.fsc = 0;
    near(sample_noise_signal(1,state).a,0);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'trace.cpp'
            executable = Path(temp) / 'trace-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_trace_noise_accumulates_exponent_scaled_deltas(self):
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        fragment = noise.split('#pragma stage fragment', 1)[1]
        trace_branch = fragment.split(
            'vec4 delta_sample = sample_delta_v_level(sample_index_i, i, line_start, vNoiseState);',
            1)[1].split('#else', 1)[0]

        self.assertIn('pow(float(i+1), TXRX_NOISE_EXP)', trace_branch)
        self.assertNotRegex(trace_branch, r'\bTRACE_NOISE_EXP\b')
        self.assertIn(
            'mag_delta += abs(delta_sample) / pow(float(i+1), TXRX_NOISE_EXP);',
            trace_branch)
        self.assertIn(
            'apply_trace_noise(sample_signal, noise_delta, feedback_gain, crosstalk_gain, 1.0)',
            fragment)

    def test_trace_spans_use_selected_distribution_mean(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        self.assertIn('#ifndef TRACE_NOISE\n// Select a dyadic span', noise)
        self.assertIn('#else\n// Return the exact mean span for the selected discrete distribution.', noise)
        self.assertIn(
            '#ifdef TRACE_NOISE\n    float span = trace_mean_delta_v_span(lod_i);'
            '\n    float offset = mod(float(sample_index - line_start), span);',
            noise)
        self.assertIn('#define TXRX_NOISE_SAMPLING 2.0', noise)

        function = shader_function(noise, 'float trace_mean_delta_v_span(')
        harness = r'''
#include <cmath>
#include <stdexcept>
float TXRX_NOISE_SAMPLING;
'''
        checks = r'''
void near(float actual, double expected) {
    if (std::abs(double(actual) - expected) > 0.1)
        throw std::runtime_error("trace span is not the selected distribution mean");
}
int main() {
    for (int lod=0; lod<=20; ++lod) {
        int span = 1 << lod;
        int half_span = span >> 1;
        TXRX_NOISE_SAMPLING = 0.0f;
        near(trace_mean_delta_v_span(lod), span);
        if (lod == 0) continue;

        TXRX_NOISE_SAMPLING = 1.0f;
        near(trace_mean_delta_v_span(lod), (3.0 * half_span + 1.0) / 2.0);

        TXRX_NOISE_SAMPLING = 2.0f;
        double expected = 0.0;
        for (int j=0; j<half_span; ++j) {
            double probability = (2.0 * half_span - 1.0 - 2.0 * j) /
                (double(half_span) * half_span);
            expected += (half_span + 1 + j) * probability;
        }
        near(trace_mean_delta_v_span(lod), expected);
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'trace-span-mean.cpp'
            executable = Path(temp) / 'trace-span-mean-test'
            source.write_text(harness + function + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_txrx_noise_polarity_is_limited_to_iq_path(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        parameters = (ROOT / 'shaders' / 'menus' / 'parameters' / 'noise-txrx.inc').read_text(encoding='utf-8')
        iq_parameters = (ROOT / 'shaders' / 'menus' / 'parameters' / 'noise-txrx-iq.inc').read_text(encoding='utf-8')
        fragment = noise.split('#pragma stage fragment', 1)[1]
        iq_wrapper = (ROOT / 'shaders' / 'noise-txrx-iq.slang').read_text(encoding='utf-8')
        self.assertIn('#define SEND_IQ_DOMAIN', iq_wrapper)
        self.assertIn('#include "menus/parameters/noise-txrx-iq.inc"', iq_wrapper)
        self.assertIn(
            '#pragma parameter RF_TXRX_NOISE_FEEDBACK_DB "Feedback (dB)" -38.0 -98.0 0.0 1.0',
            iq_parameters)
        self.assertIn(
            '#pragma parameter RF_TXRX_NOISE_XTALK_DB "Crosstalk (dB)" -50.0 -98.0 0.0 1.0',
            iq_parameters)
        self.assertNotIn('RF_TXRX_NOISE_FEEDBACK_DB', parameters)
        self.assertNotIn('RF_TXRX_NOISE_XTALK_DB', parameters)
        self.assertIn('config.RF_TXRX_NOISE_FEEDBACK_DB', noise)
        self.assertIn('config.RF_TXRX_NOISE_XTALK_DB', noise)
        for variant in ('noise-txrx-pixel.slang', 'noise-txrx-dsp.slang'):
            source = (ROOT / 'shaders' / variant).read_text(encoding='utf-8')
            self.assertNotIn('#define SEND_IQ_DOMAIN', source)
        self.assertIn(
            '#ifdef SEND_IQ_DOMAIN\n    vec4 noise_delta = mag_delta * txrx_noise_polarity(sample_index_i);'
            '\n#else\n    vec4 noise_delta = mag_delta;\n#endif',
            fragment)
        self.assertIn(
            'apply_trace_noise(sample_signal, noise_delta, feedback_gain, crosstalk_gain, 1.0)',
            fragment)
        self.assertIn('feedback_gain * noise_delta', fragment)

        functions = '\n'.join((
            shader_function(common, 'uint hash_u32('),
            shader_function(noise, 'float txrx_noise_polarity('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
uint max(uint a, uint b) { return std::max(a,b); }
uint clamp(uint x, uint a, uint b) { return std::clamp(x,a,b); }
struct { uint FrameCount, CurrentSubFrame, TotalSubFrames; } global;
'''
        checks = r'''
int main() {
    global = {1234u, 1u, 1u};
    double sum = 0.0;
    constexpr int sample_count = 131072;
    for (int i=0; i<sample_count; ++i) {
        float polarity = txrx_noise_polarity(i);
        if (polarity != -1.0f && polarity != 1.0f)
            throw std::runtime_error("noise polarity is not signed unit magnitude");
        sum += polarity;
        if (polarity != txrx_noise_polarity(i))
            throw std::runtime_error("noise polarity is not reproducible");
    }
    if (std::abs(sum / sample_count) > 0.01)
        throw std::runtime_error("rectified noise retains a DC offset");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'noise-polarity.cpp'
            executable = Path(temp) / 'noise-polarity-test'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_txrx_span_streams_are_distinct(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        span = shader_function(noise, 'int stochastic_delta_v_span(')
        functions = [shader_function(common, 'uint hash_u32(')]
        for name, define in (('pixel', 'SEND_PIXEL_DOMAIN'), ('dsp', None), ('iq', 'SEND_IQ_DOMAIN')):
            variant = span.replace('stochastic_delta_v_span(', f'span_{name}(', 1)
            if define:
                variant = f'#define {define}\n{variant}\n#undef {define}'
            functions.append(variant)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::min; using std::max; using std::clamp;
struct { uint FrameCount, CurrentSubFrame, TotalSubFrames; } global;
float TXRX_NOISE_SAMPLING = 2.0f;
'''
        checks = r'''
int main() {
    using Fn = int (*)(int, int);
    Fn streams[] = {span_pixel, span_dsp, span_iq};
    for (float mode : {1.0f, 2.0f}) {
        TXRX_NOISE_SAMPLING = mode;
        for (uint frame : {0u, 42u}) {
            global = {frame, 2u, 4u};
            for (int a=0; a<3; ++a) for (int b=a+1; b<3; ++b) {
                double sx=0, sy=0, xx=0, yy=0, xy=0;
                int equal=0;
                constexpr int n=32768;
                for (int i=0; i<n; ++i) {
                    double x=streams[a](i,8), y=streams[b](i,8);
                    sx+=x; sy+=y; xx+=x*x; yy+=y*y; xy+=x*y;
                    equal+=x==y;
                }
                double corr=(n*xy-sx*sy)/std::sqrt((n*xx-sx*sx)*(n*yy-sy*sy));
                if (std::abs(corr)>0.03 || equal>n/20)
                    throw std::runtime_error("noise domains reuse or correlate span streams");
            }
        }
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'noise-streams.cpp'
            executable = Path(temp) / 'noise-streams'
            source.write_text(harness + '\n'.join(functions) + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_direct_causal_noise_stages(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        dsp = (ROOT / 'shaders' / 'dsp.inc').read_text(encoding='utf-8')
        consumer = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        common = (ROOT / 'shaders' / 'common.inc').read_text(encoding='utf-8')
        sampling_default = re.search(
            r'^#define TXRX_NOISE_GAIN 1\.0\n(#define TXRX_NOISE_SAMPLING [0-9.]+)$',
            consumer, re.MULTILINE).group(1)
        debug_sampling_default = re.search(
            r'^#pragma parameter TXRX_NOISE_SAMPLING "[^"]+" ([0-9.]+)',
            consumer, re.MULTILINE).group(1)
        fragment = consumer.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1)
        main = main.split('    float feedback_gain =', 1)[0] + '    FragColor = mag_delta;\n}\n'
        fetch = shader_function(dsp, 'vec4 fetch_input_sample(').replace(
            '{', '{\n    if (sample_index > current_test_index) throw std::runtime_error("future sample read");', 1)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>
using std::ceil; using std::floor; using std::max; using std::min;
using std::exp2; using std::isnan; using std::isinf;
using uint = unsigned int;
float clamp(float x, float a, float b) { return std::clamp(x,a,b); }
uint clamp(uint x, uint a, uint b) { return std::clamp(x,a,b); }
int clamp(int x, int a, int b) { return std::clamp(x,a,b); }
struct vec2 { float x,y; vec2(float a=0,float b=0): x(a),y(b) {} };
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct ivec2 { int x,y; ivec2(int a,int b): x(a),y(b) {} };
struct vec4 {
    union { struct { float x,y,z,w; }; struct { float r,g,b,a; }; };
    vec4(float a=0): x(a),y(a),z(a),w(a) {}
    vec4(float a,float b,float c,float d): x(a),y(b),z(c),w(d) {}
    vec4& operator+=(vec4 v) { x+=v.x; y+=v.y; z+=v.z; w+=v.w; return *this; }
};
vec4 operator-(vec4 a,vec4 b) { return {a.x-b.x,a.y-b.y,a.z-b.z,a.w-b.w}; }
vec4 operator+(vec4 a,vec4 b) { return {a.x+b.x,a.y+b.y,a.z+b.z,a.w+b.w}; }
vec4 operator/(vec4 a,float s) { return {a.x/s,a.y/s,a.z/s,a.w/s}; }
vec4 operator*(vec4 a,float s) { return {a.x*s,a.y*s,a.z*s,a.w*s}; }
vec4 mix(vec4 a,vec4 b,float f) { return a*(1-f)+b*f; }
vec4 abs(vec4 a) { return {std::abs(a.x),std::abs(a.y),std::abs(a.z),std::abs(a.w)}; }
struct Texture { int w,h; std::vector<vec4> pixels; };
using sampler2D = Texture*;
vec4 texelFetch(sampler2D t,ivec2 p,int) {
    if (p.x<0 || p.y<0 || p.x>=t->w || p.y>=t->h)
        throw std::runtime_error("texture fetch out of bounds");
    return t->pixels[p.y*t->w+p.x];
}
struct Size { float x,y; vec2 xy; };
struct { Size OutputSize,SourceSize; } config;
struct NoiseTxRxState { double frame_width; float data_length,storage_width,texture_fits,max_lod;
    float carrier_present=1; } vNoiseState;
sampler2D Source;
vec2 vTexCoord; vec4 FragColor;
int current_test_index;
float debug_bypass,debug_view,debug_lod_value;
float debug_sampling = DEBUG_SAMPLING_DEFAULT;
struct { uint FrameCount, CurrentSubFrame, TotalSubFrames; } global;
bool invalid_raster;
#define TXRX_NOISE_BYPASS debug_bypass
#define TXRX_NOISE_VIEW_MAG_DELTAV debug_view
#define TXRX_NOISE_MAG_DELTAV_MIP_LOD debug_lod_value
#ifdef OPTION_DEBUG
#define TXRX_NOISE_SAMPLING debug_sampling
#else
SAMPLING_DEFAULT
#endif
vec2 fake_raster_position(float index) {
    if (invalid_raster) return {std::numeric_limits<float>::quiet_NaN(),0};
    float start = index < 1364 ? 0 : index < 2727 ? 1364 : 2727;
    return {index-start,0};
}
#define raster_position(pattern, exceptions, index, width) fake_raster_position(index)
const int XTALK_SAMPLE_COUNT = OPTION_XTALK_SAMPLE_COUNT;
'''
        harness = harness.replace('DEBUG_SAMPLING_DEFAULT', debug_sampling_default).replace(
            'SAMPLING_DEFAULT', sampling_default)
        checks = r'''
void check(vec4 a,vec4 b) {
    if (std::abs(a.x-b.x)>1e-5 || std::abs(a.y-b.y)>1e-5 ||
        std::abs(a.z-b.z)>1e-5 || std::abs(a.w-b.w)>1e-5) {
        std::cerr << "at " << current_test_index << " debug " << debug_view << " lod " << debug_lod_value
                  << " got " << a.x << " expected " << b.x << '\n';
        throw std::runtime_error("causal stage result differs");
    }
}
vec4 value(int i) {
    return {float(i%23)*0.125f,-float(i%11)*0.25f,float(i%5)*0.5f,float(i%7)*0.125f};
}
vec4 stage(int i,int span) {
    i=max(i,0);
    return value(i)-value(max(i-span,0));
}
vec4 expected_stage(int i,int span) {
    int start=i<1364 ? 0 : i<2727 ? 1364 : 2727;
    int offset=(i-start)%span;
    int anchor=i-offset;
    return mix(stage(anchor-span,span),stage(anchor,span),float(offset)/span);
}
void sample(int i) {
    current_test_index = i;
    int x=i%8,y=i/8;
    vTexCoord=vec2((x+0.5f)/16,(y+0.5f)/512);
    render_sample();
}
int main() {
    Texture source{16,512,std::vector<vec4>(16*512)};
    Source=&source;
    config.OutputSize={16,512,{16,512}};
    config.SourceSize=config.OutputSize;
    if (dyadic_max_lod(4194304,21)!=20 || dyadic_max_lod(1048576,21)!=20 ||
        dyadic_max_lod(1025,21)!=11 || dyadic_max_lod(4194304,11)!=10 ||
        dyadic_max_lod(4194304,1)!=0)
        throw std::runtime_error("incorrect maximum quality limit");
    for (int length=1;length<=513;++length) {
        int span=1,lod=0;
        while (span<length && lod<20) { span*=2; ++lod; }
        for (int count=1;count<=21;++count)
            if (dyadic_max_lod(length,count)!=min(lod,count-1))
                throw std::runtime_error("incorrect quality limit");
    }
#ifdef OPTION_DEBUG
    debug_sampling=0;
#endif
    for (int length : {1,13,2801}) {
        for (int i=0;i<length;++i) source.pixels[(i/8)*16+i%8]=value(i);
        vNoiseState={1364,float(length),8,1,float(dyadic_max_lod(length,XTALK_SAMPLE_COUNT))};
        for (int i=0;i<length;++i) {
            vec4 expected(0);
            for (int k=0;k<=int(vNoiseState.max_lod);++k) {
#ifdef OPTION_DEBUG
                int span=1<<k;
#else
                int span=stochastic_delta_v_span(i,k);
#endif
                expected += abs(expected_stage(i,span)) / float(k+1);
            }
            sample(i);
            check(FragColor,expected);
        }
#ifdef OPTION_DEBUG
        debug_view=1;
        for (float lod : {-1.0f,0.0f,1.9f,3.0f,8.0f,20.0f}) {
            debug_lod_value=lod;
            int lod_i=int(floor(clamp(lod,0.0f,vNoiseState.max_lod)));
            int i=length-1, span=1<<lod_i;
            sample(i);
            check(FragColor,expected_stage(i,span));
        }
        debug_view=0; debug_bypass=1;
        sample(length-1);
        check(FragColor,value(length-1));
        vNoiseState.carrier_present=0;
        sample(length-1);
        vec4 monochrome=value(length-1);
        monochrome.g=0;
        check(FragColor,monochrome);
        vNoiseState.carrier_present=1;
        debug_bypass=0;
#endif
    }
    vNoiseState.texture_fits=0;
    sample(0);
    check(FragColor,vec4(1,0,1,1));
    vNoiseState.texture_fits=1;
    current_test_index=0; vTexCoord=vec2(8.5f/16,0.5f/512);
    render_sample();
    check(FragColor,vec4(0));
    invalid_raster=true;
    sample(0);
    check(FragColor,vec4(1,0,1,1));
    invalid_raster=false;
#ifdef OPTION_DEBUG
    debug_sampling=DEBUG_SAMPLING_DEFAULT;
    std::vector<int> modes={2,1};
#else
    std::vector<int> modes={2};
#endif
    for (int mode : modes) {
#ifdef OPTION_DEBUG
        if (mode==1) debug_sampling=1;
#endif
        global={16777216u,1u,4u};
        for (int lod=0;lod<=20;++lod) {
            int upper=1<<lod, lower=lod==0 ? 0 : upper/2;
            for (int i=0;i<4096;++i) {
                int span=stochastic_delta_v_span(i,lod);
                if (span<=lower || span>upper)
                    throw std::runtime_error("stochastic span outside required interval");
                if (span!=stochastic_delta_v_span(i,lod))
                    throw std::runtime_error("stochastic span is not reproducible");
            }
        }
        double sum=0, squares=0;
        std::vector<int> bins(128);
        for (int i=0;i<65536;++i) {
            int span=stochastic_delta_v_span(i,8);
            ++bins[span-129];
            sum+=span; squares+=double(span)*span;
        }
        double mean=sum/65536, variance=squares/65536-mean*mean;
        double expected_mean=0, expected_squares=0;
        for (int j=0;j<128;++j) {
            // Integrate the uniform or descending triangular PDF over each bin.
            double probability=mode==1 ? 1.0/128 : (255.0-2*j)/(128*128);
            expected_mean+=(129+j)*probability;
            expected_squares+=(129+j)*(129+j)*probability;
        }
        double expected_variance=expected_squares-expected_mean*expected_mean;
        if (std::abs(mean-expected_mean)>0.5 ||
            std::abs(variance-expected_variance)>35)
            throw std::runtime_error("incorrect stochastic distribution moments");
        if (mode==1) {
            for (int count : bins)
                if (count<380 || count>650)
                    throw std::runtime_error("uniform distribution is not flat");
        } else if (bins[0]+bins[1] < 8*(bins[126]+bins[127])) {
            throw std::runtime_error("triangular distribution does not favor lowest spans");
        }
        int changed_sample=0, changed_lod=0, changed_subframe=0, changed_frame=0;
        for (int i=0;i<1024;++i) {
            global={16777216u,1u,4u};
            int span=stochastic_delta_v_span(i,8);
            changed_sample+=span!=stochastic_delta_v_span(i+1,8);
            changed_lod+=(span-129)/2!=stochastic_delta_v_span(i,7)-65;
            global.CurrentSubFrame=2;
            changed_subframe+=span!=stochastic_delta_v_span(i,8);
            global={16777217u,1u,4u};
            changed_frame+=span!=stochastic_delta_v_span(i,8);
        }
        if (min(min(changed_sample,changed_lod),min(changed_subframe,changed_frame))<900)
            throw std::runtime_error("stochastic seed omits sample, LOD, subframe or frame");
        for (int i=0;i<1024;++i) {
            global={23u,0u,0u};
            int span=stochastic_delta_v_span(i,8);
            global={23u,1u,1u};
            if (span!=stochastic_delta_v_span(i,8))
                throw std::runtime_error("non-subframe fallback differs");
        }
        Source=&source;
        vNoiseState={1364,2801,8,1,float(dyadic_max_lod(2801,XTALK_SAMPLE_COUNT))};
#ifdef OPTION_DEBUG
        debug_view=1;
#endif
        for (int i : {0,1,1363,1364,1365,2726,2727,2800}) {
#ifdef OPTION_DEBUG
            for (int lod=0;lod<=int(vNoiseState.max_lod);++lod) {
                debug_lod_value=float(lod);
                int span=stochastic_delta_v_span(i,lod);
                sample(i);
                check(FragColor,expected_stage(i,span));
            }
            debug_view=0;
#endif
            vec4 expected(0);
            for (int lod=0;lod<=int(vNoiseState.max_lod);++lod)
                expected+=abs(expected_stage(i,stochastic_delta_v_span(i,lod)))/float(lod+1);
            sample(i);
            check(FragColor,expected);
#ifdef OPTION_DEBUG
            debug_view=1;
#endif
        }
        debug_view=0;
    }
#ifdef OPTION_DEBUG
    debug_sampling=0;
#endif
    Texture large{1024,1537,std::vector<vec4>(1024*1537)};
    large.pixels[0]=vec4(2);
    large.pixels[1048576]=vec4(18);
    Source=&large;
    config.SourceSize={1024,1537,{1024,1537}};
    vNoiseState={1024,1572865,1024,1,20};
    current_test_index=1572864;
#ifdef OPTION_DEBUG
    check(sample_delta_v_level(1572864,20,0,vNoiseState),vec4(8));
#else
    int span=stochastic_delta_v_span(1572864,20);
    int offset=1572864%span, anchor=1572864-offset;
    auto sparse_value = [](int index) {
        return vec4(index<=0 ? 2 : index==1048576 ? 18 : 0);
    };
    vec4 previous=sparse_value(anchor-span), earlier=sparse_value(anchor-2*span);
    check(sample_delta_v_level(1572864,20,0,vNoiseState),
          mix(previous-earlier,sparse_value(anchor)-previous,float(offset)/span));
#endif
}
'''
        checks = checks.replace('DEBUG_SAMPLING_DEFAULT', debug_sampling_default)
        code = '\n'.join((shader_function(dsp, 'int dyadic_max_lod('), fetch,
                          shader_function(consumer, 'vec4 sample_noise_signal('),
                          shader_function(common, 'uint hash_u32('),
                          shader_function(consumer, 'float txrx_noise_polarity('),
                          shader_function(consumer, 'int stochastic_delta_v_span('),
                          shader_function(consumer, 'vec4 sample_delta_v_level('), main))
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'causal-noise.cpp'
            executable = Path(temp) / 'causal-noise'
            source.write_text(harness + code + checks, encoding='utf-8')
            for count in (1, 11, 21):
                for debug in (False, True):
                    flags = [f'-DOPTION_XTALK_SAMPLE_COUNT={count}']
                    if debug:
                        flags.append('-DOPTION_DEBUG')
                    with self.subTest(count=count, debug=debug):
                        subprocess.run([compiler, '-std=c++17', '-O0', *flags, str(source),
                                        '-o', str(executable)], check=True)
                        subprocess.run([str(executable)], check=True)

    def test_frame_shader_packed_raster_and_overflow(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        source = (ROOT / 'shaders' / 'frameh.slang').read_text(encoding='utf-8')
        data = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        future_mode = data['profiles'][1]['modes'][1]
        future_mode['line_overrides'] = [
            {'scan': 'interlaced', 'field': 'odd', 'line': 18, 'clocks': 3409}
        ]
        future_mode['field_clocks']['interlaced']['odd'] += 4
        profiles = generate_source(data)
        fragment = source.split('#pragma stage fragment', 1)[1]
        shader_code = '\n'.join((
            shader_function(profiles, 'float timing_profile_top_blank_lines('),
            shader_function(profiles, 'float timing_profile_left_blank_cycles('),
            shader_function(profiles, 'float timing_profile_centered_overscan('),
            shader_function(profiles, 'float timing_profile_nominal_width('),
            shader_function(profiles, 'float timing_profile_active_top('),
            shader_function(profiles, 'float timing_profile_active_left('),
            shader_function(profiles, 'float timing_profile_active_left_tracks_line('),
            shader_function(profiles, 'vec2 timing_profile_line_range('),
            shader_function(profiles, 'vec2 timing_profile_raster_position('),
            shader_function(source, 'vec4 compute_active_placement()'),
            shader_function(fragment, 'float current_field_parity()'),
            shader_function(fragment, 'bool sample_maps_to_active_time(').replace('out vec2', 'vec2&')
                .replace('ActivePlacement.x', 'ActivePlacement.rgb.x')
                .replace('ActivePlacement.y', 'ActivePlacement.rgb.y')
                .replace('ActivePlacement.z', 'ActivePlacement.rgb.z')
                .replace('ActivePlacement.w', 'ActivePlacement.a'),
            shader_function(fragment, 'vec3 fetch_source_sample('),
            shader_function(fragment, 'vec3 sample_active_content('),
            shader_function(fragment, 'void main()').replace('void main()', 'void render_sample()', 1),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
using std::ceil; using std::floor; using std::max;
using uint = unsigned int;
float max(float x, double y) { return std::max(x,float(y)); }
float mod(float a, float b) { return a-b*floor(a/b); }
struct vec2 {
    float x,y;
    vec2() : x(0),y(0) {}
    vec2(float v) : x(v),y(v) {}
    vec2(float a,float b) : x(a),y(b) {}
};
vec2 operator*(vec2 a,vec2 b) { return {a.x*b.x,a.y*b.y}; }
struct vec3 {
    float x,y,z;
    vec3(float a=0,float b=0,float c=0) : x(a),y(b),z(c) {}
};
struct vec4 {
    vec3 rgb;
    float a;
    vec4(float v=0) : rgb(v,v,v),a(v) {}
    vec4(float x,float y,float z,float w) : rgb(x,y,z),a(w) {}
    vec4(vec3 c,float w) : rgb(c),a(w) {}
};
struct Size { float x,y; vec2 zw; };
struct { Size SourceSize, OutputSize, OriginalSize; uint FrameCount; } config;
vec2 vTexCoord;
vec4 FragColor, ActivePlacement;
float FrameWidth, FrameHeight, IsInterlaced, Field, ClocksPerLine, ClockFactor;
float PackedWidth, DataLength, TextureFits, field_odd;
int profile_mode;
#define TIMING_PROFILE_MODE profile_mode
#define FIELD_ODD field_odd
#define BLANKING_COLOR vec3(-1,-1,-1)
#define raster_position(pattern, span, index, width) timing_profile_raster_position(profile_mode, config.OriginalSize.y, config.FrameCount, field_odd, index, width)
#define raster_line_range(pattern, span, line, width) timing_profile_line_range(profile_mode, config.OriginalSize.y, config.FrameCount, field_odd, line, width)
float uintBitsToFloat(unsigned int) { return std::numeric_limits<float>::quiet_NaN(); }
int Source;
vec4 texture(int,vec2 uv) {
    return vec4(floor(uv.x*config.SourceSize.x),floor(uv.y*config.SourceSize.y),1,1);
}
'''
        checks = r'''
void run_case(float height, bool interlaced, float parity, int output_width, int output_height,
              int profile, int width, int source_width, int source_height, int factor) {
    profile_mode=profile;
    FrameWidth=float(width); FrameHeight=height; ClocksPerLine=float(width); ClockFactor=float(factor);
    IsInterlaced=interlaced ? 1 : 0; Field=parity; field_odd=0;
    config.OriginalSize.y=float(source_height);
    config.FrameCount=(profile == 2 || profile == 6) ? uint(1-parity) : uint(parity);
    int delta=profile && parity && ((profile<=3 && ((!interlaced && (profile==1 || profile==3)) ||
                                      (interlaced && profile==2))) || (profile==6 && interlaced))
        ? (profile==2 || profile==6 ? 4 : -4) : 0;
    int special_line=profile==2 || profile==6 ? 18 : 259;
    PackedWidth=1024;
    DataLength=profile==5 ? int(height)/2*6825+(int(height)%2)*3412 : ceil(FrameWidth*height)+delta;
    TextureFits=1;
    config.SourceSize={float(source_width),float(source_height),vec2(1.0f/source_width,1.0f/source_height)};
    config.OutputSize={float(output_width),float(output_height),vec2()};
    int active_height=interlaced ? int(floor((source_height-parity+1)*0.5f)) : source_height;
    int top=profile>=5 ? 12+int(floor(((profile==5 ? 240 : 288)-active_height)*0.5f))
                       : profile ? 18 : int(floor((ceil(height)-active_height)*0.5f));
    int nominal=source_width>=640 ? 640 : source_width>=512 ? 512 : source_width>=368 ? 368
                                 : source_width>=320 ? 320 : 256;
    ActivePlacement=compute_active_placement();
    if (ActivePlacement.rgb.y!=top || ActivePlacement.rgb.z!=active_height ||
        ActivePlacement.a!=(profile==6 ? 1 : 0))
        throw std::runtime_error("vertex active placement differs from reference");
    for (int y=0;y<output_height;++y) for (int x=0;x<output_width;++x) {
        vTexCoord=vec2((x+0.5f)/output_width,(y+0.5f)/output_height);
        render_sample();
        int index=y*1024+x;
        if (x>=1024 || index>=int(DataLength)) {
            if (FragColor.a != 0) throw std::runtime_error("padding not cleared");
            continue;
        }
        int line, clock;
        int start=(special_line-1)*width, end=special_line*width+delta;
        if (profile==5) {
            int pair=index/6825, within=index%6825;
            line=pair*2+(within>=3412);
            clock=within-(within>=3412 ? 3412 : 0);
        }
        else if (delta && index>=start && index<end) { line=special_line-1; clock=index-start; }
        else { int normal=index-(delta && index>=end ? delta : 0); line=normal/width; clock=normal%width; }
        float active_width = nominal + (source_width > nominal ? 0.0f : (source_width-nominal)*0.5f);
        float left=profile>=5 ? (profile==5 ? 3412 : width+(delta && line==special_line-1 ? delta : 0))-100
                                    -active_width*factor
                              : profile ? 252 : (width-source_width*factor)*0.5f;
        float sx=(clock-left-(profile ? 0 : (line*(width%factor))%factor))/factor;
        bool active=line>=top && line<top+active_height && sx>=0 && sx<source_width;
        float expected_x=active ? floor(sx) : -1;
        float expected_y=active ? (interlaced ? (line-top)*2+parity : line-top) : -1;
        if (FragColor.rgb.x!=expected_x || FragColor.rgb.y!=expected_y || FragColor.a!=1)
            throw std::runtime_error("packed raster differs from reference");
    }
    TextureFits=0;
    vTexCoord=vec2(0.5f/output_width,0.5f/output_height);
    render_sample();
    if (FragColor.rgb.x!=1 || FragColor.rgb.y!=0 || FragColor.rgb.z!=1 || FragColor.a!=1)
        throw std::runtime_error("missing overflow color");
}
int main() {
    run_case(262,false,0,2048,512,0,1365,256,200,4);
    run_case(262.5f,true,1,1024,512,0,1365,256,200,4);
    run_case(263,true,0,1024,512,1,1364,256,448,4);
    run_case(262,true,1,1024,512,1,1364,512,478,2);
    run_case(312,false,0,1024,512,2,1364,256,239,4);
    run_case(262,false,0,1024,512,3,1364,256,224,4);
    run_case(262,false,1,1024,512,1,1364,256,239,4);
    run_case(262,false,1,1024,512,3,1364,512,239,2);
    run_case(312,true,1,1024,512,2,1364,256,478,4);
    run_case(263,false,0,1024,1024,5,3413,256,240,10);
    run_case(263,false,1,1024,1024,5,3413,352,256,8);
    run_case(262,true,1,1024,1024,5,3413,368,480,7);
    run_case(263,true,0,1024,1024,5,3413,512,480,5);
    run_case(263,true,0,1024,1024,5,3413,640,480,4);
    run_case(262,true,1,1024,1024,5,3413,640,480,4);
    run_case(314,false,1,1024,2048,6,3405,640,320,4);
    run_case(312,true,1,1024,2048,6,3405,320,576,8);
    run_case(313,true,0,1024,2048,6,3405,368,576,7);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'frame.cpp'
            executable = Path(temp) / 'frame-test'
            path.write_text(harness + shader_code + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(path), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


if __name__ == '__main__':
    unittest.main()
