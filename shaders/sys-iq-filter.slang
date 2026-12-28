#version 450

// Filename: sys-iq-filter.slang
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

#pragma name SysIqFilter
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/eaa-sys-rf.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/rf-frame.inc"
#include "include/rf-region.inc"
#include "include/rf-filter-transmit.inc"
#include "include/rf-cheb-filter.inc"
#include "include/contract-timing.inc"
#include "include/contract-sampling.inc"
#include "include/timing-selection.inc"
#include "include/cfetch-timing.inc"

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
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float CVLength;
layout(location = 2) flat out float IQLength;
layout(location = 3) flat out float CVWidth;
layout(location = 4) flat out float IQWidth;
layout(location = 5) flat out float TextureFits;
layout(location = 6) flat out vec4 RFDesign;
layout(location = 7) flat out float ChebWhole;
layout(location = 8) flat out vec4 ChebWeightsLow;
layout(location = 9) flat out vec4 ChebWeightsHigh;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    CVLength = 0.0;
    IQLength = 1.0;
    CVWidth = 1.0;
    IQWidth = 1.0;
    TextureFits = 1.0;
    RFDesign = vec4(0.0);
    ChebWhole = 0.0;
    ChebWeightsLow = vec4(0.0, 0.0, 0.0, 1.0);
    ChebWeightsHigh = vec4(0.0);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float CVLength;
layout(location = 2) flat in float IQLength;
layout(location = 3) flat in float CVWidth;
layout(location = 4) flat in float IQWidth;
layout(location = 5) flat in float TextureFits;
layout(location = 6) flat in vec4 RFDesign;
layout(location = 7) flat in float ChebWhole;
layout(location = 8) flat in vec4 ChebWeightsLow;
layout(location = 9) flat in vec4 ChebWeightsHigh;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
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
    vec3 working_geometry = cfetch_timing_working_geometry(Timing).xyz;
    RfFrame frame = rf_frame_from_cv_length(
        working_geometry.x, config.SourceSize.xy, config.OutputSize.xy, true, true);
    float texture_fits = frame.texture_fits;
    vec4 rf_design;
    int set = rf_region_filter_set(config.OriginalFPS, config.REGION_SELECT_625);
    if (!rf_filter_design(set, config.IQ_RF_TRACKING, true, config.IQ_TX_FILTER_MODE, rf_design))
        texture_fits = 0.0;
    float cheb_whole = 0.0;
    vec4 cheb_low = vec4(0.0, 0.0, 0.0, 1.0);
    vec4 cheb_high = vec4(0.0);
    if (texture_fits > 0.5 && rf_design.w >= 0.0) {
        float sample_rate = 0.5 * working_geometry.z;
        float carrier_hz = cfetch_timing_yc_signal(Timing).z;
        if (!rf_cheb_alignment(set, rf_design.y, carrier_hz, sample_rate,
                               cheb_whole, cheb_low, cheb_high))
            texture_fits = 0.0;
    }
    if (rf_design.w >= 0.0) {
        FragColor = rf_cheb_consumer_sample(
            Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
            frame.iq_width, frame.iq_length, texture_fits, int(rf_design.w), rf_design.y, cheb_whole,
            cheb_low, cheb_high
        );
        return;
    }
    FragColor = rf_filter_transmit_sample(
        Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
        frame.iq_width, frame.iq_length, texture_fits, rf_design
    );
}
