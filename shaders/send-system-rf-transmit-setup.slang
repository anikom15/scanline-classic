#version 450

// Filename: send-system-rf-transmit-setup.slang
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

#pragma name SystemRFTransmitSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/eaa-sys-rf.inc"

#include "include/timing-properties.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-rf-transmit-setup.inc"
#include "include/rf-region.inc"
#include "include/rf-cheb-filter.inc"

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    float REGION_SELECT_625;
    float IQ_TX_FILTER_MODE;
    float IQ_RF_TRACKING;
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
    vec2 size = config.TimingSize.xy;
    if (size.x < CFETCH_TIMING_MIN_WIDTH || size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 layout_record = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(size, header.x, layout_record)) {
        FragColor = vec4(0.0);
        return;
    }

    int channel = rf_region_filter_set(
        timing_profile_line_standard(int(header.y)), config.REGION_SELECT_625);
    vec4 design;
    if (!rf_filter_design(channel, config.IQ_RF_TRACKING, true, config.IQ_TX_FILTER_MODE, design)) {
        FragColor = vec4(0.0);
        return;
    }

    float whole = 0.0;
    vec4 weights_low = vec4(0.0, 0.0, 0.0, 1.0);
    vec4 weights_high = vec4(0.0);
    if (design.w >= 0.0 &&
        !rf_cheb_alignment(channel, design.y, cfetch_timing_yc_signal(Timing).z,
            0.5 * cfetch_timing_working_geometry(Timing).z, whole, weights_low, weights_high)) {
        FragColor = vec4(0.0);
        return;
    }

    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record == 0)
        FragColor = vec4(CFETCH_SYSTEM_RF_TRANSMIT_SETUP_VERSION, whole, 0.0, 0.0);
    else if (record == 1)
        FragColor = design;
    else if (record == 2)
        FragColor = weights_low;
    else
        FragColor = weights_high;
}
