#version 450

// Filename: legacy-framev.slang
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
//
// Vertical zero-stuffing and interlace expansion
// ----------------------------------------------
// Consumes the already-framed 1D field signal from `frameh.slang` and the
// downstream DSP chain, expands it to the display frame height, and applies
// scanline blanking / interlace placement. No additional cropping or source
// framing is performed here.
//
// Assumes linear color space

#pragma name FrameV
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cba-service-scanraster.inc"
#include "menus/parameters/dba-factory-scanraster.inc"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/framev-render.inc"
#include "include/contract-timing.inc"
#include "include/contract-field-rate.inc"
#include "include/contract-phase.inc"
#include "include/timing-selection.inc"

#pragma parameter DEBUG_FRAMEV_HEADER " —— Debug FrameV —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_ZERO_SCANLINE_BLANK_WEIGHT "Bypass scanlines" 0.0 0.0 1.0 1.0

// Push constants
layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float DOUBLE_REFRESH;
    float SCANLINE_BLANK_WEIGHT;
    float FIELD_ODD;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
#ifdef OPTION_DEBUG
    float DEBUG_ZERO_SCANLINE_BLANK_WEIGHT;
#endif  // OPTION_DEBUG
} config;

#define DOUBLE_REFRESH config.DOUBLE_REFRESH
#ifdef OPTION_DEBUG
#define SCANLINE_BLANK_WEIGHT (config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT > 0.5 ? 0.0 : config.SCANLINE_BLANK_WEIGHT)
#else
#define SCANLINE_BLANK_WEIGHT config.SCANLINE_BLANK_WEIGHT
#endif  // OPTION_DEBUG

// Subframe support
#define CURRENT_SUBFRAME config.CurrentSubFrame
#define TOTAL_SUBFRAMES config.TotalSubFrames
#define HAS_SUBFRAMES (TOTAL_SUBFRAMES > 1u)

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out FrameVState vFrameState;

// timingProfileMode is the selected timing-profile ID. Returns frame/field
// heights, integer vertical scale, field parity, subframe offset, and the
// zero-stuffing period/blank-row layout consumed by the fragment stage.
FrameVState compute_framev_state(int timingProfileMode)
{
    float frame_height = contract_frame_height(timingProfileMode, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD);
    float full_frame_height = contract_full_frame_height_for_field(
        timingProfileMode, config.OriginalSize.y, frame_height);
    float interlaced = contract_is_interlaced(timingProfileMode, config.OriginalSize.y);
    float field = timingProfileMode == 0 ? contract_field(config.FrameCount)
        : contract_field_parity(timingProfileMode, config.FrameCount, config.FIELD_ODD);
    float field_rate = contract_subframe_field_rate(timingProfileMode,
        config.OriginalSize.y, config.FrameCount, config.FIELD_ODD, 1u);
    return framev_state(frame_height, full_frame_height, interlaced, field, field_rate,
        config.OutputSize.y, DOUBLE_REFRESH, CURRENT_SUBFRAME, TOTAL_SUBFRAMES);
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    vFrameState = compute_framev_state(timingProfileMode);
}


#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in FrameVState vFrameState;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D CRTLinearFeedback;

void main()
{
    float output_x = floor(vTexCoord.x * config.OutputSize.x);
    float output_y = floor(vTexCoord.y * config.OutputSize.y);

    vec3 color = framev_sample(Source, CRTLinearFeedback, config.SourceSize, output_x, output_y,
        vFrameState, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT);
    FragColor = vec4(color, framev_average_gain(vFrameState, HAS_SUBFRAMES, SCANLINE_BLANK_WEIGHT));
}
