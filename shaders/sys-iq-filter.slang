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

#pragma parameter DEBUG_SYS_RF_FILTER_HEADER " —— Debug System RF Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter IQ_TX_CHEBYSHEV "Chebyshev consumer transmitter filter" 0.0 0.0 1.0 1.0

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/contract.inc"
#include "include/timing-profiles.inc"
#include "include/rf-frame.inc"
#include "include/rf-region.inc"
#include "include/rf-filter.inc"
#include "include/rf-chebyshev.inc"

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
    float IQ_RF_TRACKING;
#ifdef OPTION_DEBUG
    float IQ_TX_CHEBYSHEV;
#endif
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
#ifdef OPTION_DEBUG
layout(location = 7) flat out float ChebWhole;
layout(location = 8) flat out vec4 ChebWeightsLow;
layout(location = 9) flat out vec4 ChebWeightsHigh;
layout(location = 10) flat out int ChebSet;
#endif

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
    int set = rf_region_filter_set(config.OriginalFPS, config.REGION_SELECT_625);
    if (!rf_filter_design(set, config.IQ_RF_TRACKING, true, vsb, RFDesign))
        TextureFits = 0.0;
#ifdef OPTION_DEBUG
    ChebSet = -1;
    ChebWhole = 0.0;
    ChebWeightsLow = vec4(0.0, 0.0, 0.0, 1.0);
    ChebWeightsHigh = vec4(0.0);
    if (TextureFits > 0.5 && config.IQ_TX_CHEBYSHEV > 0.5 && !vsb) {
        float sample_rate = 0.5 * contract_working_sample_rate(mode, DSP_SD_WORKING_FS / 1.0e6);
        ChebSet = set;
        if (!rf_cheb_alignment(set, RFDesign.y, contract_subcarrier_freq_hz(mode), sample_rate,
                               ChebWhole, ChebWeightsLow, ChebWeightsHigh))
            TextureFits = 0.0;
    }
#endif
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float CVLength;
layout(location = 2) flat in float IQLength;
layout(location = 3) flat in float CVWidth;
layout(location = 4) flat in float IQWidth;
layout(location = 5) flat in float TextureFits;
layout(location = 6) flat in vec4 RFDesign;
#ifdef OPTION_DEBUG
layout(location = 7) flat in float ChebWhole;
layout(location = 8) flat in vec4 ChebWeightsLow;
layout(location = 9) flat in vec4 ChebWeightsHigh;
layout(location = 10) flat in int ChebSet;
#endif
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
#ifdef OPTION_DEBUG
    if (ChebSet >= 0) {
        FragColor = rf_cheb_consumer_sample(
            Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
            IQWidth, IQLength, TextureFits, ChebSet, RFDesign.y, ChebWhole,
            ChebWeightsLow, ChebWeightsHigh
        );
        return;
    }
#endif
    FragColor = rf_filter_transmit_sample(
        Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
        IQWidth, IQLength, TextureFits, RFDesign
    );
}
