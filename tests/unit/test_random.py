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

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class BlueNoiseTests(unittest.TestCase):
    def test_spatial_noise_shape_and_boundaries(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        functions = '\n'.join(
            shader_function(random, signature) for signature in (
                'uint hash_u32(',
                'float hash_float(',
                'float tpdf_blue_noise(',
                'float tpdf_blue_noise_1x(',
            )
        )
        harness = r'''
#include <cmath>
#include <iostream>
#include <stdexcept>
using uint = unsigned int;
struct vec2 { float x,y; vec2(float a,float b): x(a),y(b) {} };
vec2 floor(vec2 v) { return {std::floor(v.x),std::floor(v.y)}; }
struct ivec2 { int x,y; ivec2(vec2 v): x(int(v.x)),y(int(v.y)) {} };
struct uvec2 {
    uint x,y;
    uvec2(uint a,uint b): x(a),y(b) {}
    uvec2(ivec2 v): x(uint(v.x)),y(uint(v.y)) {}
};
'''
        checks = r'''
struct Metrics {
    double sum=0, sq=0, adjacent=0, vertical=0, temporal=0, block_sq=0;
    double low_power=0, high_power=0, field_sq=0;
    int count=0, blocks=0;
    void add(double v, double left, double up, double previous) {
        sum+=v; sq+=v*v; adjacent+=v*left; vertical+=v*up; temporal+=v*previous;
        field_sq+=(v+previous)*(v+previous)*0.25;
        ++count;
    }
    double variance() const { return sq/count-(sum/count)*(sum/count); }
    double correlation(double product) const {
        return (product/count-(sum/count)*(sum/count))/variance();
    }
    double block_ratio() const { return std::sqrt(block_sq/blocks/variance()); }
    double field_ratio() const { return std::sqrt(field_sq/count/variance()); }
    double spectrum_ratio() const { return low_power/high_power; }
};

int main() {
    Metrics current[2];
    constexpr double pi=3.14159265358979323846;
    constexpr uint salt=0x3C6EF372u;
    for (uint frame=1;frame<65;++frame) for (int y=8;y<24;++y) {
        for (int base=16;base<272;base+=32) {
            double block[2]={}, lo_r[2]={}, lo_i[2]={}, hi_r[2]={}, hi_i[2]={};
            for (int i=0;i<32;++i) {
                int x=base+i;
                vec2 p{float(x),float(y)}, left{float(x-1),float(y)}, up{float(x),float(y-1)};
                double v[2]={tpdf_blue_noise_1x(p,frame,salt), tpdf_blue_noise(p,frame,salt)};
                double l[2]={tpdf_blue_noise_1x(left,frame,salt), tpdf_blue_noise(left,frame,salt)};
                double u[2]={tpdf_blue_noise_1x(up,frame,salt), tpdf_blue_noise(up,frame,salt)};
                double t[2]={tpdf_blue_noise_1x(p,frame-1,salt), tpdf_blue_noise(p,frame-1,salt)};
                for (int j=0;j<2;++j) {
                    current[j].add(v[j],l[j],u[j],t[j]);
                    block[j]+=v[j];
                    lo_r[j]+=v[j]*std::cos(2*pi*i/32);
                    lo_i[j]+=v[j]*std::sin(2*pi*i/32);
                    hi_r[j]+=v[j]*std::cos(30*pi*i/32);
                    hi_i[j]+=v[j]*std::sin(30*pi*i/32);
                    if (i%8==7) {
                        current[j].block_sq+=(block[j]/8)*(block[j]/8);
                        ++current[j].blocks;
                        block[j]=0;
                    }
                }
            }
            for (int j=0;j<2;++j) {
                current[j].low_power+=lo_r[j]*lo_r[j]+lo_i[j]*lo_i[j];
                current[j].high_power+=hi_r[j]*hi_r[j]+hi_i[j]*hi_i[j];
            }
        }
    }
    for (int j=0;j<2;++j) {
        Metrics& m=current[j];
        std::cout << (j==0 ? "1D" : "2D")
                  << " RMS=" << std::sqrt(m.variance())
                  << " horizontal=" << m.correlation(m.adjacent)
                  << " vertical=" << m.correlation(m.vertical)
                  << " temporal=" << m.correlation(m.temporal)
                  << " 8-sample=" << m.block_ratio()
                  << " 2-field=" << m.field_ratio()
                  << " low/high=" << m.spectrum_ratio() << '\n';
        if (std::abs(std::sqrt(m.variance())-(j==0 ? std::sqrt(1.0/24) : std::sqrt(5.0/192)))>0.003 ||
            std::abs(m.correlation(m.adjacent)-(j==0 ? -0.5 : -0.4))>0.03 ||
            std::abs(m.correlation(m.vertical)-(j==0 ? 0.0 : -0.4))>0.03 ||
            std::abs(m.correlation(m.temporal))>0.03 ||
            std::abs(m.block_ratio()-(j==0 ? 0.125 : std::sqrt(3.0/64)))>0.02 ||
            m.spectrum_ratio()>(j==0 ? 0.12 : 0.25))
            throw std::runtime_error("blue noise spatial statistics differ from the high-pass model");
    }
    for (int edge=0;edge<3;++edge) {
        double sum=0, sq=0;
        constexpr int n=8192;
        for (int i=1;i<=n;++i) {
            double v=edge==0 ? tpdf_blue_noise_1x(vec2(0,float(i)),0,salt) :
                edge==1 ? tpdf_blue_noise(vec2(0,float(i)),0,salt) :
                          tpdf_blue_noise(vec2(float(i),0),0,salt);
            sum+=v; sq+=v*v;
        }
        double rms=std::sqrt(sq/n-(sum/n)*(sum/n));
        if (std::abs(rms-(edge==0 ? std::sqrt(1.0/24) : std::sqrt(5.0/192)))>0.01)
            throw std::runtime_error("edge or first-frame noise has the wrong variance");
    }
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'blue-noise.cpp'
            executable = Path(temp) / 'blue-noise'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_full_width_tpdf_dithering(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        random = (ROOT / 'shaders' / 'include' / 'random.inc').read_text(encoding='utf-8')
        digital = (ROOT / 'shaders' / 'include' / 'digital.inc').read_text(encoding='utf-8')
        functions = '\n'.join(
            shader_function(source, signature) for source, signature in (
                (random, 'uint hash_u32('),
                (random, 'float hash_float('),
                (random, 'float tpdf_noise('),
                (random, 'float tpdf_blue_noise('),
                (random, 'float tpdf_blue_noise_1x('),
                (digital, 'float dither_pow5('),
                (digital, 'float tpdf_from_blue_noise('),
                (digital, 'float apply_dither('),
                (digital, 'float apply_dither_blue('),
                (digital, 'float apply_dither_blue_1x('),
            )
        )
        harness = r'''
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
using uint = unsigned int;
using std::abs; using std::max; using std::pow; using std::sqrt;
float clamp(float v,float lo,float hi) { return std::clamp(v,lo,hi); }
struct vec2 { float x,y; vec2(float a,float b): x(a),y(b) {} };
vec2 floor(vec2 v) { return {std::floor(v.x),std::floor(v.y)}; }
struct ivec2 { int x,y; ivec2(vec2 v): x(int(v.x)),y(int(v.y)) {} };
struct uvec2 {
    uint x,y;
    uvec2(uint a,uint b): x(a),y(b) {}
    uvec2(ivec2 v): x(uint(v.x)),y(uint(v.y)) {}
};
'''
        checks = r'''
int main() {
    using Dither = float (*)(float,int,int,vec2,uint,uint);
    Dither dither[3]={apply_dither,apply_dither_blue_1x,apply_dither_blue};
    constexpr double pi=3.14159265358979323846;
    constexpr double phase[5]={0.1,0.25,0.5,0.75,0.9};
    constexpr uint salt=0xC6EF3720u;
    double sum[3]={}, sq[3]={}, below[3]={}, center[3]={}, cdf[3][9]={};
    double error[3][5]={}, error_sq[3][5]={};
    double block_sq[2]={}, low[2]={}, high[2]={};
    int count=0, blocks=0;
    for (uint frame=0;frame<32;++frame) for (int y=8;y<16;++y)
        for (int base=16;base<528;base+=32) {
            double block[2]={}, lo_r[2]={}, lo_i[2]={}, hi_r[2]={}, hi_i[2]={};
            for (int i=0;i<32;++i) {
                vec2 p{float(base+i),float(y)};
                double raw=tpdf_blue_noise(p,frame,salt);
                double values[3];
                for (int j=0;j<3;++j) {
                    values[j]=double(dither[j](0.0f,16,8,p,frame,salt))*255;
                    double v=values[j];
                    if (std::abs(v)>1.00001)
                        throw std::runtime_error("dither exceeds one output LSB");
                    sum[j]+=v; sq[j]+=v*v; below[j]+=v< -0.5; center[j]+=std::abs(v)<0.25;
                    for (int k=0;k<9;++k) cdf[j][k]+=v<(-0.8+0.2*k);
                    for (int k=0;k<5;++k) {
                        double e=std::round(phase[k]+v)-phase[k];
                        error[j][k]+=e; error_sq[j][k]+=e*e;
                    }
                }
                double shaped[2]={raw,values[2]};
                for (int k=0;k<2;++k) {
                    block[k]+=shaped[k];
                    lo_r[k]+=shaped[k]*std::cos(2*pi*i/32);
                    lo_i[k]+=shaped[k]*std::sin(2*pi*i/32);
                    hi_r[k]+=shaped[k]*std::cos(30*pi*i/32);
                    hi_i[k]+=shaped[k]*std::sin(30*pi*i/32);
                    if (i%8==7) {
                        block_sq[k]+=(block[k]/8)*(block[k]/8);
                        block[k]=0;
                    }
                }
                if (i%8==7) ++blocks;
                ++count;
            }
            for (int k=0;k<2;++k) {
                low[k]+=lo_r[k]*lo_r[k]+lo_i[k]*lo_i[k];
                high[k]+=hi_r[k]*hi_r[k]+hi_i[k]*hi_i[k];
            }
        }
    for (int j=0;j<3;++j) {
        std::cout << (j==0 ? "white" : j==1 ? "1D" : "2D") << " TPDF"
                  << " mean=" << sum[j]/count << " RMS=" << std::sqrt(sq[j]/count)
                  << " below -0.5=" << below[j]/count << " within 0.25=" << center[j]/count << '\n';
        if (std::abs(sum[j]/count)>0.01 || std::abs(sq[j]/count-1.0/6)>0.005 ||
            std::abs(below[j]/count-0.125)>0.01 || std::abs(center[j]/count-0.4375)>0.01)
            throw std::runtime_error("dither distribution is not full-width TPDF");
        for (int k=0;k<9;++k) {
            double threshold=-0.8+0.2*k;
            double tail=0.5*(1-std::abs(threshold))*(1-std::abs(threshold));
            double expected=threshold<0 ? tail : 1-tail;
            if (std::abs(cdf[j][k]/count-expected)>0.01)
                throw std::runtime_error("dither CDF is not triangular");
        }
        for (int k=0;k<5;++k)
            if (std::abs(error[j][k]/count)>0.01 || std::abs(error_sq[j][k]/count-0.25)>0.01)
                throw std::runtime_error("dithered quantization error depends on input phase");
        for (int bits : {6,7,8,10}) {
            vec2 p{100,20};
            float levels=std::pow(2.0f,float(bits))-1.0f;
            float v=dither[j](0.0f,16,bits,p,5,salt)*levels;
            float reference=dither[j](0.0f,16,8,p,5,salt)*255.0f;
            if (std::abs(v-reference)>1e-5f || dither[j](0.25f,bits,bits,p,5,salt)!=0.25f)
                throw std::runtime_error("dither bit-depth scaling or bypass is incorrect");
        }
    }
    double raw_variance=5.0/192;
    std::cout << "2D raw/remapped 8-sample=" << std::sqrt(block_sq[0]/blocks/raw_variance)
              << "/" << std::sqrt(block_sq[1]/blocks/(sq[2]/count))
              << " low/high=" << low[0]/high[0] << "/" << low[1]/high[1] << '\n';
    if (low[1]/high[1]>=0.35 || std::sqrt(block_sq[1]/blocks/(sq[2]/count))>=0.3)
        throw std::runtime_error("TPDF remapping excessively weakens the 2D high-pass shape");

    double area_sq[2]={}, point_sq[2]={};
    int areas=0;
    for (uint frame=0;frame<32;++frame) for (int by=0;by<8;++by) for (int bx=0;bx<8;++bx) {
        double area[2]={};
        for (int y=0;y<16;++y) for (int x=0;x<16;++x) {
            double raw=tpdf_blue_noise(vec2(float(bx*16+x),float(by*16+y)),frame,salt);
            double values[2]={raw,tpdf_from_blue_noise(float(raw))};
            for (int k=0;k<2;++k) {
                area[k]+=values[k];
                point_sq[k]+=values[k]*values[k];
            }
        }
        for (int k=0;k<2;++k)
            area_sq[k]+=(area[k]/256)*(area[k]/256);
        ++areas;
    }
    double area_ratio[2];
    for (int k=0;k<2;++k)
        area_ratio[k]=std::sqrt((area_sq[k]/areas)/(point_sq[k]/(areas*256)));
    std::cout << "2D raw/remapped 16x16 average=" << area_ratio[0] << "/" << area_ratio[1] << '\n';
    if (area_ratio[0]>=0.015 || area_ratio[1]>=0.04)
        throw std::runtime_error("2D dither retains excessive low-frequency noise");
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'dither.cpp'
            executable = Path(temp) / 'dither'
            source.write_text(harness + functions + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
