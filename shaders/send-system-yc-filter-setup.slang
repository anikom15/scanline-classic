#version 450

// Filename: send-system-yc-filter-setup.slang
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#pragma name SystemYCFilterSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/fbb-sys-encode-filter.inc"
#include "menus/parameters/fbc-sys-encode-bandpass.inc"

#include "include/common.inc"
#include "include/cfetch-timing.inc"
#include "include/sys-yc-filter-design.inc"
#include "include/cfetch-system-yc-filter-setup.inc"

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    float SYS_YC_FILTER_TYPE;
    float SYS_BANDWIDTH_Y;
    float SYS_BANDWIDTH_BR;
    float SYS_YC_TRAP;
    float SYS_YC_TRAP_WIDTH;
    float SYS_YC_FILTER_TRACKING_E;
    float SYS_YC_TRAP_E;
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Timing;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 working = cfetch_timing_working_geometry(Timing);
    vec4 signal = cfetch_timing_yc_signal(Timing);
    if (!(working.z > 0.0) || isinf(working.z) || isnan(working.z)
        || isnan(signal.z) || isinf(signal.z) || signal.z < 0.0) {
        FragColor = vec4(0.0);
        return;
    }

    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record == 0) {
        FragColor = vec4(CFETCH_SYSTEM_YC_FILTER_SETUP_VERSION,
            config.SYS_YC_FILTER_TYPE, 0.0, 0.0);
    } else if (record == 1) {
        SysYCLumaFilterDesign design = sys_yc_luma_filter_design(
            working.z, config.SYS_YC_FILTER_TYPE, config.SYS_BANDWIDTH_Y);
        FragColor = vec4(design.filter_param, design.taps, design.filter_gain, design.delay);
    } else if (record >= 2 && record < CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START
        && signal.z > 0.0) {
        SysYCFilterState design = sys_yc_filter_design(
            working.z, signal.z, config.SYS_YC_FILTER_TYPE,
            config.SYS_BANDWIDTH_BR, config.SYS_YC_TRAP_WIDTH,
            config.SYS_YC_FILTER_TRACKING_E, config.SYS_YC_TRAP_E,
            config.SYS_YC_TRAP > 0.5);
        if (record == 2) {
            FragColor = vec4(design.filter_param, design.filter_gain,
                design.chroma_frequency, design.trap_frequency);
        } else if (record == 3) {
            FragColor = vec4(design.taps, design.chroma_delay,
                design.trap_filter_param, design.trap_taps);
        } else {
            vec3 sums = vec3(0.0);
            for (int k = 0; k < int(design.trap_taps); ++k) {
                float t = config.SYS_YC_FILTER_TYPE < 0.5
                    ? float(k) - (design.trap_taps - 1.0) / 2.0 : float(k);
                float h = config.SYS_YC_FILTER_TYPE < 0.5
                    ? gaussian(t, design.trap_filter_param)
                    : pow(max(design.trap_filter_param, EPS), t);
                float carrier = cos(design.trap_frequency * t);
                sums += vec3(h, h * carrier, h * carrier * carrier);
            }
            FragColor = vec4(sums, 0.0);
        }
    } else if (record >= CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START) {
        int k = record - CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START;
        bool gaussian_filter = config.SYS_YC_FILTER_TYPE < 0.5;
        vec4 weights = vec4(0.0);
        if (k < SYS_YC_LUMA_FILTER_MAX_TAPS) {
            SysYCLumaFilterDesign luma = sys_yc_luma_filter_design(
                working.z, config.SYS_YC_FILTER_TYPE, config.SYS_BANDWIDTH_Y);
            if (k < int(luma.taps)) {
                float t = gaussian_filter ? float(k) - (luma.taps - 1.0) / 2.0 : float(k);
                weights.x = gaussian_filter ? gaussian(t, luma.filter_param)
                    : pow(max(luma.filter_param, EPS), t);
            }
        }
        if (signal.z > 0.0 && k < SYS_YC_CHROMA_FILTER_MAX_TAPS) {
            SysYCFilterState design = sys_yc_filter_design(
                working.z, signal.z, config.SYS_YC_FILTER_TYPE,
                config.SYS_BANDWIDTH_BR, config.SYS_YC_TRAP_WIDTH,
                config.SYS_YC_FILTER_TRACKING_E, config.SYS_YC_TRAP_E,
                config.SYS_YC_TRAP > 0.5);
            if (k < int(design.taps)) {
                float t = gaussian_filter ? float(k) - (design.taps - 1.0) / 2.0 : float(k);
                weights.y = gaussian_filter
                    ? gaussian_carrier_kernel(t, design.filter_param, design.chroma_frequency)
                    : pow(max(design.filter_param, EPS), t) * cos(design.chroma_frequency * t);
            }
            if (k < int(design.trap_taps)) {
                float t = gaussian_filter ? float(k) - (design.trap_taps - 1.0) / 2.0 : float(k);
                float h = gaussian_filter ? gaussian(t, design.trap_filter_param)
                    : pow(max(design.trap_filter_param, EPS), t);
                weights.zw = vec2(h * cos(design.trap_frequency * t), h);
            }
        }
        FragColor = weights;
    } else {
        FragColor = vec4(0.0);
    }
}
