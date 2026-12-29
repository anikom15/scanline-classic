#version 450

// Filename: send-display-rgb-vga-filter-setup.slang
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

#pragma name DisplayRGBVGAFilterSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/ccb-service-rgb-filter.inc"
#include "menus/parameters/zzz-vga-dsp.inc"

#include "include/common.inc"
#include "include/cfetch-timing.inc"
#include "include/display-rgb-filter.inc"
#include "include/cfetch-display-rgb-filter-setup.inc"

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    float DISPLAY_CUTOFF;
    float DISPLAY_STOPBAND;
    float VGA_OUTPUT_FS;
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
    int record = int(vTexCoord.x * config.OutputSize.x);
    KaiserFilter filter_design;
    if (!display_rgb_filter_design_from_timing(Timing, config.TimingSize.xy,
        config.DISPLAY_CUTOFF, config.DISPLAY_STOPBAND, true,
        config.VGA_OUTPUT_FS, record == 1, filter_design)) {
        FragColor = vec4(0.0);
        return;
    }

    if (record == 0)
        FragColor = vec4(CFETCH_DISPLAY_RGB_FILTER_SETUP_VGA_VERSION, 0.0, 0.0, 0.0);
    else if (record == 1)
        FragColor = vec4(filter_design.fc_norm, filter_design.taps, filter_design.beta, filter_design.gain);
    else if (record == 2)
        FragColor = vec4(filter_design.Delta, 0.0, 0.0, 0.0);
    else {
        int tap = record - CFETCH_DISPLAY_RGB_FILTER_SETUP_TAP_START;
        int center = (int(filter_design.taps) - 1) / 2;
        float weight = tap < int(filter_design.taps)
            ? kaiser(float(tap - center), filter_design.taps, filter_design.beta) : 0.0;
        FragColor = vec4(weight, 0.0, 0.0, 0.0);
    }
}
