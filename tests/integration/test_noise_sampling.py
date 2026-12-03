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

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class NoiseSamplingIntegrationTests(unittest.TestCase):
    def test_txrx_span_streams_are_distinct(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        noise = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        span = shader_function(noise, 'int stochastic_delta_v_span(')
        functions = [shader_function(random, 'uint hash_u32(')]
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

        dsp = (ROOT / 'shaders' / 'include' / 'dsp.inc').read_text(encoding='utf-8')
        consumer = (ROOT / 'shaders' / 'noise-txrx-common.inc').read_text(encoding='utf-8')
        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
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
                          shader_function(random, 'uint hash_u32('),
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

