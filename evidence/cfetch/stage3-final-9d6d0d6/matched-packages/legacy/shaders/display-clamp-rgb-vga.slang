#version 450

// Filename: display-clamp-rgb-vga.slang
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
// Correct the independent RGB and sync DC offsets in a pixel-clock field.

#pragma name DisplayClampRGBVGA
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/clamp.inc"
#include "include/clamp-render.inc"
#include "include/timing-selection.inc"

#pragma parameter DEBUG_CLAMP_RGB_HEADER " —— Debug RGB Clamp —— " 0.0 0.0 0.0 0.0
#pragma parameter CLAMP_RGB_BYPASS "Bypass RGB clamp" 0.0 0.0 1.0 1.0
#pragma parameter CLAMP_RGB_HORIZONTAL_SAMPLES "Horizontal samples" 16.0 1.0 32.0 1.0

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
#ifdef OPTION_DEBUG
    float CLAMP_RGB_BYPASS;
    float CLAMP_RGB_HORIZONTAL_SAMPLES;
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

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vTimingMode = timing_profile_select(
        config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE
    );
    vClampState = clamp_state(
        vTimingMode, config.OriginalSize.xy, config.SourceSize.xy,
        config.OutputSize.xy, config.FrameCount, config.FIELD_ODD, 0.0
    );
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in ClampState vClampState;
layout(location = 24) flat in int vTimingMode;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    bool bypass = false;
    float horizontal_count = 16.0;

#ifdef OPTION_DEBUG
    bypass = config.CLAMP_RGB_BYPASS > 0.5;
    horizontal_count = clamp(floor(config.CLAMP_RGB_HORIZONTAL_SAMPLES + 0.5), 1.0, 32.0);
#endif  // OPTION_DEBUG

    FragColor = clamp_sample(
        Source, config.SourceSize.xy,
        vTexCoord * config.OutputSize.xy, vClampState, vTimingMode, config.OriginalSize.xy, config.FrameCount,
        bypass, false, horizontal_count, true
    );
}
