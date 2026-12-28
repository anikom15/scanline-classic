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
    mat4 MVP;
} config;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = config.MVP * Position;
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
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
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
    } else if ((record == 2 || record == 3) && signal.z > 0.0) {
        SysYCFilterState design = sys_yc_filter_design(
            working.z, signal.z, config.SYS_YC_FILTER_TYPE,
            config.SYS_BANDWIDTH_BR, config.SYS_YC_TRAP_WIDTH,
            config.SYS_YC_FILTER_TRACKING_E, config.SYS_YC_TRAP_E,
            config.SYS_YC_TRAP > 0.5);
        FragColor = record == 2
            ? vec4(design.filter_param, design.filter_gain,
                design.chroma_frequency, design.trap_frequency)
            : vec4(design.taps, design.chroma_delay,
                design.trap_filter_param, design.trap_taps);
    } else {
        FragColor = vec4(0.0);
    }
}
