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
from pathlib import Path

from shader_test_support import ROOT, shader_function
from timing.test_contract_timings import CPP_HEADER, cpp_shader_source


class FrameVTests(unittest.TestCase):
    def test_timing_snapshot_matches_legacy_framev(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'framev.slang').read_text(encoding='utf-8')
        legacy = (ROOT / 'shaders' / 'legacy-framev.slang').read_text(encoding='utf-8')
        render = (ROOT / 'shaders' / 'include' / 'framev-render.inc').read_text(encoding='utf-8')
        timing = (ROOT / 'shaders' / 'include' / 'timing-send.inc').read_text(encoding='utf-8')
        contract = (ROOT / 'shaders' / 'include' / 'contract.inc').read_text(encoding='utf-8')
        state = re.search(r'struct FrameVState\s*\{[^}]*\};', render).group()
        functions = '\n'.join(shader_function(render, signature) for signature in (
            'FrameVState framev_state(', 'float framev_blank_mix(', 'vec3 framev_sample_source(',
            'vec3 framev_sample(', 'float framev_average_gain(',
        ))
        functions += '\n' + '\n'.join(shader_function(timing, signature) for signature in (
            'bool timing_send_valid(', 'vec4 timing_send_field_rates(',
        ))
        functions += '\n' + shader_function(contract, 'float contract_field(')
        functions += '\n' + shader_function(legacy, 'FrameVState compute_framev_state(')
        fragment = shader_function(shader.split('#pragma stage fragment', 1)[1], 'void main()')
        fragment = (fragment.replace('void main()', 'void render()')
                    .replace('vec2(textureSize(Timing, 0))', 'timing_size'))
        functions = functions.replace('sampler2D', 'int').replace('.zw;', '.zw();').replace('.rgb;', '.rgb();')
        functions += '\n' + fragment
        functions = re.sub(
            r'(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(lf)?\b',
            lambda match: match.group(1) + ('' if match.group(2) else 'f'), functions)
        header = CPP_HEADER.replace(
            '    float x, y, z, w;\n    vec4() = default;',
            '    float x, y, z, w;\n'
            '    vec2 zw() const { return vec2(z, w); }\n'
            '    vec3 rgb() const { return vec3(x, y, z); }\n'
            '    vec4(vec3 v, float a) : x(v.x), y(v.y), z(v.z), w(a) {}\n'
            '    vec4() = default;')
        prelude = r'''
using std::isinf;
using std::min;
float mod(float a,float b) { return a-b*floor(a/b); }
float clamp(float x,float lo,float hi) { return max(lo,min(x,hi)); }
vec2 operator+(vec2 a,float b) { return vec2(a.x+b,a.y+b); }
vec2 operator*(vec2 a,vec2 b) { return vec2(a.x*b.x,a.y*b.y); }
vec3 mix(vec3 a,vec3 b,float t) {
    return vec3(a.x*(1-t)+b.x*t,a.y*(1-t)+b.y*t,a.z*(1-t)+b.z*t);
}
const int Source=1,CRTLinearFeedback=2,Timing=3;
vec2 timing_size(11,1),vTexCoord(0,0);
vec4 records[11],FragColor;
int source_reads=0,feedback_reads=0;
struct {
    vec4 OriginalSize,SourceSize,OutputSize;
    uint FrameCount,CurrentSubFrame,TotalSubFrames;
    float OriginalFPS,FIELD_ODD,double_refresh,blank_weight;
    float DEBUG_ZERO_SCANLINE_BLANK_WEIGHT;
} config;
#define DOUBLE_REFRESH config.DOUBLE_REFRESH
#define CURRENT_SUBFRAME config.CurrentSubFrame
#define TOTAL_SUBFRAMES config.TotalSubFrames
#ifdef OPTION_DEBUG
#define SCANLINE_BLANK_WEIGHT (config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT > 0.5 ? 0.0f : config.SCANLINE_BLANK_WEIGHT)
#else
#define SCANLINE_BLANK_WEIGHT config.SCANLINE_BLANK_WEIGHT
#endif
vec4 texelFetch(int sampler,ivec2 pos,int) {
    if (sampler!=Timing || pos.y!=0 || pos.x<0 || pos.x>=11)
        throw std::runtime_error("incorrect timing fetch");
    return records[pos.x];
}
vec4 texture(int sampler,vec2 tex) {
    if (sampler==Source) ++source_reads;
    else if (sampler==CRTLinearFeedback) ++feedback_reads;
    else throw std::runtime_error("incorrect image sampler");
    return vec4(float(sampler)*10+tex.x,tex.y,float(sampler),1);
}
'''
        checks = r'''
bool same(vec4 a,vec4 b) {
    return a.x==b.x && a.y==b.y && a.z==b.z && a.w==b.w;
}
bool error() { return same(FragColor,vec4(1,0,1,1)); }
void require(bool condition) { if (!condition) throw std::runtime_error("FrameV mismatch"); }
int main() {
    config.SourceSize=vec4(8,600,0.125f,1.0f/600);
    config.SCANLINE_BLANK_WEIGHT=75;
    config.OriginalFPS=60;
    for (int mode=0; mode<=MODE_COUNT; ++mode)
    for (float height : {224.0f,480.0f,576.0f})
    for (uint frame : {0u,1u,16777217u})
    for (float reverse : {0.0f,1.0f})
    for (float out_height : {300.0f,626.0f,1252.0f})
    for (float refresh : {0.0f,1.0f,2.0f})
    for (uint total : {1u,2u}) {
        config.OriginalSize=vec4(256,height,0,0);
        config.OutputSize=vec4(8,out_height,0,0);
        config.FrameCount=frame; config.FIELD_ODD=reverse; config.DOUBLE_REFRESH=refresh;
        config.TotalSubFrames=total; config.CurrentSubFrame=total-1;
        config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT=total==2 ? 1 : 0;
        float field=contract_field_parity(mode,frame,reverse);
        records[0]=vec4(1013,float(mode),1,contract_frame_height(mode,height,frame,reverse));
        records[1]=vec4(contract_is_interlaced(mode,height),field,0,0);
        records[2]=vec4(0,0,0,contract_full_frame_height(mode,height,frame,reverse));
        records[10]=vec4(contract_subframe_field_rate(mode,height,frame,reverse,1,60),0,1,0);
        FrameVState old=compute_framev_state(mode);
        for (float y : {0.0f,1.0f,2.0f,3.0f,4.0f,31.0f,out_height-1}) {
            vTexCoord=vec2(2.5f/8,(y+0.5f)/out_height);
            source_reads=feedback_reads=0;
            render();
            vec4 actual=FragColor;
            int sent_source_reads=source_reads,sent_feedback_reads=feedback_reads;
            source_reads=feedback_reads=0;
            float output_x=floor(vTexCoord.x*config.OutputSize.x);
            float output_y=floor(vTexCoord.y*config.OutputSize.y);
            bool has_subframes=total>1;
            vec3 color=framev_sample(Source,CRTLinearFeedback,config.SourceSize,output_x,output_y,
                old,has_subframes,SCANLINE_BLANK_WEIGHT);
            vec4 expected(color,framev_average_gain(old,has_subframes,SCANLINE_BLANK_WEIGHT));
            if (!same(actual,expected) || source_reads!=sent_source_reads || feedback_reads!=sent_feedback_reads) {
                std::cerr << "mode " << mode << " height " << height << " frame " << frame
                          << " reverse " << reverse << " output " << out_height
                          << " refresh " << refresh << " subframes " << total << " y " << y << '\n';
                throw std::runtime_error("snapshot differs from legacy FrameV");
            }
        }
    }
    FrameVState s=framev_state(2,4,1,0,50,8,1,0,1);
    require(s.v_scale==2 && s.frame_height==2 && s.full_height==4 && s.line_period==4
        && s.num_blanks==3 && s.is_odd_blanks==1 && s.effective_double_refresh==1);
    source_reads=feedback_reads=0;
    vec3 live=framev_sample(Source,CRTLinearFeedback,config.SourceSize,2,0,s,false,75);
    require(live.x==10.3125f && live.z==1);
    require(source_reads==1 && feedback_reads==0);
    vec3 previous=framev_sample(Source,CRTLinearFeedback,config.SourceSize,2,1,s,false,75);
    require(previous.x==20.3125f && previous.z==2);
    require(source_reads==1 && feedback_reads==1);
    require(framev_average_gain(s,false,75)==1);
    framev_sample(Source,CRTLinearFeedback,config.SourceSize,-1,1,s,false,75);
    framev_sample(Source,CRTLinearFeedback,config.SourceSize,2,8,s,false,75);
    require(source_reads==1 && feedback_reads==1);
    s=framev_state(2,4,1,0,55,8,1,1,2);
    require(s.effective_double_refresh==1 && s.subframe_field_offset==1);
    vec3 blank=framev_sample(Source,CRTLinearFeedback,config.SourceSize,2,0,s,true,50);
#ifdef OPTION_NOSCANLINES
    require(blank.x==10.3125f && framev_average_gain(s,true,50)==1);
#else
    require(blank.x==10.3125f*0.25f && framev_average_gain(s,true,50)==0.625f);
#endif
    s=framev_state(2,4,1,0,55.01f,8,1,1,2);
    require(s.effective_double_refresh==0 && s.subframe_field_offset==0);
    config.OutputSize=vec4(8,626,0,0);
    records[0]=vec4(1013,1,1,262); records[1]=vec4(0,0,0,0);
    records[2]=vec4(0,0,0,262); records[10]=vec4(60,0,1,0);
    source_reads=feedback_reads=0;
    timing_size.x=16; render(); require(error()); timing_size.x=11;
    records[0].x=1012; render(); require(error()); records[0].x=1013;
    records[0].y=0.5f; render(); require(error()); records[0].y=1;
    records[0].w=std::numeric_limits<float>::quiet_NaN(); render(); require(error()); records[0].w=262;
    records[2].w=std::numeric_limits<float>::infinity(); render(); require(error()); records[2].w=262;
    records[1].x=2; render(); require(error()); records[1].x=0;
    records[1].y=2; render(); require(error()); records[1].y=0;
    records[10].z=0; render(); require(error()); records[10].z=1;
    records[10].x=std::numeric_limits<float>::quiet_NaN(); render(); require(error());
    records[10].x=std::numeric_limits<float>::infinity(); render(); require(error());
    require(source_reads==0 && feedback_reads==0);
}
'''
        catalog = json.loads((ROOT / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
        mode_count = sum(len(profile['modes']) for profile in catalog['profiles'])
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'framev-timing.cpp'
            source_text = header + cpp_shader_source() + state + prelude + functions + checks.replace(
                'MODE_COUNT', str(mode_count))
            source_text = (source_text.replace('config.DOUBLE_REFRESH', 'config.double_refresh')
                           .replace('config.SCANLINE_BLANK_WEIGHT', 'config.blank_weight'))
            source.write_text(source_text, encoding='utf-8')
            for index, options in enumerate(([], ['-DOPTION_DEBUG=1'], ['-DOPTION_NOSCANLINES=1'])):
                executable = Path(temp) / f'framev-timing-{index}'
                subprocess.run([compiler, '-std=c++17', '-O0', *options, str(source), '-o', str(executable)],
                               check=True)
                subprocess.run([str(executable)], check=True)

    def test_debug_zero_blank_weight(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        source = (ROOT / 'shaders' / 'legacy-framev.slang').read_text(encoding='utf-8')
        render = (ROOT / 'shaders' / 'include' / 'framev-render.inc').read_text(encoding='utf-8')
        defines = source[source.index('#ifdef OPTION_DEBUG\n#define SCANLINE_BLANK_WEIGHT'):
                         source.index('// Subframe support')]
        functions = '\n'.join((
            shader_function(render, 'float framev_blank_mix('),
            shader_function(render, 'float framev_average_gain('),
        ))
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::min;
template <typename A, typename B> float max(A a, B b) { return std::max(float(a), float(b)); }
float clamp(float x, float lo, float hi) { return std::max(lo, std::min(x, hi)); }
struct FrameVState {
    float num_blanks, is_odd_blanks, line_period, is_interlaced, effective_double_refresh;
};
struct Config {
    float SCANLINE_BLANK_WEIGHT = 75.0f;
#ifdef OPTION_DEBUG
    float DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 0.0f;
#endif
} config;
#define HAS_SUBFRAMES false
'''
        checks = r'''
void expect_close(float actual, float expected) {
    if (std::abs(actual - expected) > 0.00001f)
        throw std::runtime_error("unexpected blank mix or signal gain");
}
int main() {
    FrameVState state{3.0f, 1.0f, 4.0f, 0.0f, 0.0f};
    expect_close(framev_blank_mix(1.0f, 4.0f, state, SCANLINE_BLANK_WEIGHT), 0.5625f);
    expect_close(framev_blank_mix(2.0f, 4.0f, state, SCANLINE_BLANK_WEIGHT), 1.125f);
    expect_close(framev_average_gain(state, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT), 0.4375f);
#ifdef OPTION_DEBUG
    config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 1.0f;
    expect_close(framev_blank_mix(1.0f, 4.0f, state, SCANLINE_BLANK_WEIGHT), 0.0f);
    expect_close(framev_blank_mix(2.0f, 4.0f, state, SCANLINE_BLANK_WEIGHT), 0.0f);
    expect_close(framev_average_gain(state, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT), 1.0f);
    config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT = 0.0f;
    expect_close(framev_average_gain(state, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT), 0.4375f);
#endif
    state.is_interlaced = 1.0f;
    state.effective_double_refresh = 1.0f;
    expect_close(framev_average_gain(state, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT), 1.0f);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            cpp = Path(temp) / 'framev.cpp'
            executable = Path(temp) / 'framev-test'
            cpp.write_text(harness + defines + functions + checks, encoding='utf-8')
            for debug in (False, True):
                command = [compiler, '-std=c++17', '-O0', str(cpp), '-o', str(executable)]
                if debug:
                    command.insert(1, '-DOPTION_DEBUG')
                subprocess.run(command, check=True)
                subprocess.run([str(executable)], check=True)
