#version 450

// Filename: agc.slang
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
// Normalize RF-demodulated composite gain from the sync-to-porch amplitude.
//
// Input: CV signal
// Output: CV signal

#pragma name AGC
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/clamp.inc"
#include "include/region-select.inc"
#include "include/timing-selection.inc"

#pragma parameter DECODER_SETUP "Setup (auto, off, on)" 0.0 0.0 2.0 1.0
#pragma parameter DEBUG_AGC_HEADER " —— Debug AGC —— " 0.0 0.0 0.0 0.0
#pragma parameter AGC_BYPASS "Bypass RF AGC" 0.0 0.0 1.0 1.0
#pragma parameter AGC_HORIZONTAL_SAMPLES "Horizontal samples" 64.0 1.0 64.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float DECODER_SETUP;
#ifdef OPTION_DEBUG
    float AGC_BYPASS;
    float AGC_HORIZONTAL_SAMPLES;
#endif  // OPTION_DEBUG
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out ClampState vClampState;
layout(location = 24) flat out int vTimingMode;
layout(location = 25) flat out float vSetup;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vTimingMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    vSetup = region_resolve_decoder_setup(config.DECODER_SETUP, config.OriginalFPS, config.REGION_SELECT_525);
    vClampState = clamp_state(vTimingMode, config.OriginalSize.xy, config.SourceSize.xy,
        config.OutputSize.xy, config.FrameCount, config.FIELD_ODD, DSP_SD_WORKING_FS / 1.0e6);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in ClampState vClampState;
layout(location = 24) flat in int vTimingMode;
layout(location = 25) flat in float vSetup;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

vec4 agc_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass,
    float horizontal_count, float setup)
{
    if ((bypass ? state.texture_fits : state.valid) < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    float x = floor(pixel.x);
    float index = floor(pixel.y) * state.packed_width + x;
    if (x >= state.packed_width || index >= state.data_length)
        return vec4(0.0);
    if (bypass)
        return fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);

    vec4 sync;
    vec4 porch;
    if (isnan(setup) || isinf(setup)
        || !clamp_reference(source, source_size, index, state, mode, original_size.x,
            frame, horizontal_count, false, true, sync)
        || !clamp_reference(source, source_size, index, state, mode, original_size.x,
            frame, horizontal_count, false, false, porch))
        return vec4(1.0, 0.0, 1.0, 1.0);
    float measured = sync.r - porch.r;
    if (!(measured < -EPS) || isinf(measured))
        return vec4(1.0, 0.0, 1.0, 1.0);
    float value = fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0).r;
    float output_value = value * (-0.4 - 0.075 * setup) / measured;
    if (isnan(output_value) || isinf(output_value) || abs(output_value) > 65504.0)
        return vec4(1.0, 0.0, 1.0, 1.0);
    return vec4(output_value, 0.0, 0.0, 1.0);
}

void main()
{
    bool bypass = false;
#ifdef OPTION_DEBUG
    bypass = config.AGC_BYPASS > 0.5;
    float horizontal_count = clamp(floor(config.AGC_HORIZONTAL_SAMPLES + 0.5), 1.0, 64.0);
#else
    const float horizontal_count = 64.0;
#endif  // OPTION_DEBUG
    FragColor = agc_sample(Source, config.SourceSize.xy,
        vTexCoord * config.OutputSize.xy, vClampState, vTimingMode, config.OriginalSize.xy, config.FrameCount,
        bypass, horizontal_count, vSetup);
}
