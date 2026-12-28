#version 450

// Filename: display-iq-filter.slang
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

#pragma name DisplayIqFilter
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/eaa-sys-rf.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/rf-frame.inc"
#include "include/contract-timing.inc"
#include "include/contract-sampling.inc"
#include "include/cfetch-timing.inc"

#pragma parameter DEBUG_DISPLAY_IQ_FILTER_HEADER " —— Debug: Display IQ Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_BYPASS_DISPLAY_IQ_FILTER "Bypass Display IQ Filter" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    float OriginalFPS;
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float IQ_TX_FILTER_MODE;
    float IQ_RF_TRACKING;

#ifdef OPTION_DEBUG
    float DEBUG_BYPASS_DISPLAY_IQ_FILTER;
#endif

} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#include "include/rf-region.inc"
#include "include/rf-filter-receive.inc"

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out vec4 RFDesign;
layout(location = 2) flat out float FilterDesignValid;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    FilterDesignValid = 1.0;
    int set = rf_region_filter_set(config.OriginalFPS, config.REGION_SELECT_625);
    if (!rf_filter_design(set, config.IQ_RF_TRACKING, false, 0.0, RFDesign))
        FilterDesignValid = 0.0;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in vec4 RFDesign;
layout(location = 2) flat in float FilterDesignValid;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
#ifdef OPTION_DEBUG
    if (config.DEBUG_BYPASS_DISPLAY_IQ_FILTER > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float cv_length = cfetch_timing_working_geometry(Timing).x;
    RfFrame frame = rf_frame_from_cv_length(
        cv_length, config.SourceSize.xy, config.OutputSize.xy, true, true);
    float texture_fits = min(frame.texture_fits, FilterDesignValid);

    FragColor = rf_filter_receive_sample(
        Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
        frame.iq_width, frame.iq_length, texture_fits, RFDesign
    );
}
