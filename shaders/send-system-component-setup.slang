#version 450

// Filename: send-system-component-setup.slang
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

#pragma name SystemComponentSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/fbb-sys-encode-filter.inc"

#include "include/common.inc"
#include "include/cfetch-timing.inc"
#include "include/sys-component-filter.inc"
#include "include/cfetch-system-component-setup.inc"

layout(push_constant) uniform Push
{
    vec4 TimingSize;
    vec4 OutputSize;
    float SYS_YC_FILTER_TYPE;
    float SYS_BANDWIDTH_Y;
    float SYS_BANDWIDTH_BR;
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
    float working_rate = cfetch_timing_working_geometry(Timing).z;
    if (!(working_rate > 0.0) || isinf(working_rate) || isnan(working_rate)) {
        FragColor = vec4(0.0);
        return;
    }

    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record == 0) {
        FragColor = vec4(CFETCH_SYSTEM_COMPONENT_SETUP_VERSION,
            config.SYS_YC_FILTER_TYPE, 0.0, 0.0);
        return;
    }
    if (record != 1 && record != 2) {
        FragColor = vec4(0.0);
        return;
    }
    vec3 sigma;
    vec3 kernel_gain;
    float taps;
    sys_component_filter_design(working_rate, config.SYS_YC_FILTER_TYPE,
        config.SYS_BANDWIDTH_Y, config.SYS_BANDWIDTH_BR, sigma, taps, kernel_gain);
    if (record == 1)
        FragColor = vec4(sigma, taps);
    else if (record == 2)
        FragColor = vec4(kernel_gain, 0.0);
    else
        FragColor = vec4(0.0);
}
