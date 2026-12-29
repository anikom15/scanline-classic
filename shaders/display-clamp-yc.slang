#version 450

// Filename: display-clamp-yc.slang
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
// Clamp luma and its embedded sync without changing modulated chroma.

#pragma name DisplayClampYC
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#define FRAMEH_STATE_DATA_ONLY
#include "include/clamp-timing.inc"
#include "include/clamp-render.inc"

#pragma parameter DEBUG_CLAMP_YC_HEADER " —— Debug Y/C Clamp —— " 0.0 0.0 0.0 0.0
#pragma parameter CLAMP_YC_BYPASS "Bypass Y/C clamp" 0.0 0.0 1.0 1.0
#pragma parameter CLAMP_YC_HORIZONTAL_SAMPLES "Horizontal samples" 16.0 1.0 32.0 1.0

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 ClampInputSize;
    vec4 OutputSize;
    vec4 DisplayClampSetupSize;
    uint FrameCount;

#ifdef OPTION_DEBUG
    float CLAMP_YC_BYPASS;
    float CLAMP_YC_HORIZONTAL_SAMPLES;
#endif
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
layout(set = 0, binding = 1) uniform sampler2D ClampInput;
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;

void main()
{
    ClampState state;
    int mode;
    if (!clamp_read_setup(DisplayClampSetup, config.DisplayClampSetupSize.xy,
        config.ClampInputSize.xy, config.OutputSize.xy, state, mode)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    bool bypass = false;
    float horizontal_count = 16.0;
#ifdef OPTION_DEBUG
    bypass = config.CLAMP_YC_BYPASS > 0.5;
    horizontal_count = clamp(floor(config.CLAMP_YC_HORIZONTAL_SAMPLES + 0.5), 1.0, 32.0);
#endif
    FragColor = clamp_sample(
        ClampInput, config.ClampInputSize.xy, vTexCoord * config.OutputSize.xy,
        state, mode, vec2(0.0), config.FrameCount, bypass, true, horizontal_count, false
    );
}
