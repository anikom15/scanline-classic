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

#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/rf-filter.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/contract.inc"
#include "include/timing-profiles.inc"
#include "include/rf-frame.inc"
#include "include/rf-region.inc"
#include "include/rf-filter.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float IQ_TX_FILTER_MODE;
    float IQ_RF_REGION_MODE;
    float IQ_RF_TRACKING;
    float IQ_RF_UPPER_BANDWIDTH;
    float IQ_RF_VESTIGE_BANDWIDTH;
    float IQ_RF_UPPER_ROLLOFF;
    float IQ_RF_VESTIGE_ROLLOFF;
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

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    RfFrame frame = rf_frame(mode, config.OriginalSize.xy, config.SourceSize.xy,
        config.OutputSize.xy, config.FrameCount, config.FIELD_ODD, true, true);
    CVLength = frame.cv_length;
    IQLength = frame.iq_length;
    CVWidth = frame.cv_width;
    IQWidth = frame.iq_width;
    TextureFits = frame.texture_fits;
    bool vsb = config.IQ_TX_FILTER_MODE > 0.5;
    vec2 upper = iq_rf_upper_parameters(config.OriginalFPS, config.REGION_SELECT_625,
        config.IQ_RF_REGION_MODE, config.IQ_RF_UPPER_BANDWIDTH, config.IQ_RF_UPPER_ROLLOFF);
    if (!rf_filter_design(upper, config.IQ_RF_VESTIGE_BANDWIDTH,
                          config.IQ_RF_VESTIGE_ROLLOFF, config.IQ_RF_TRACKING, true, vsb, RFDesign))
        TextureFits = 0.0;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float CVLength;
layout(location = 2) flat in float IQLength;
layout(location = 3) flat in float CVWidth;
layout(location = 4) flat in float IQWidth;
layout(location = 5) flat in float TextureFits;
layout(location = 6) flat in vec4 RFDesign;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    FragColor = rf_filter_sample(
        Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
        IQWidth, IQLength, TextureFits, RFDesign,
        iq_rf_upper_parameters(
            config.OriginalFPS, config.REGION_SELECT_625, config.IQ_RF_REGION_MODE,
            config.IQ_RF_UPPER_BANDWIDTH, config.IQ_RF_UPPER_ROLLOFF
        ),
        config.IQ_RF_VESTIGE_BANDWIDTH, config.IQ_RF_TRACKING, true
    );
}
