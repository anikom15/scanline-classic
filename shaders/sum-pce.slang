#version 450

// Filename: sum-pce.slang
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
// Sum 4-channel data to 1 channel.

#pragma name Sum
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/gaa-sum.inc"
#include "menus/parameters/naa-special-pce.inc"

#include "include/common.inc"

#pragma parameter DEBUG_SUM_HEADER " —— Debug Sum —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SUM_BYPASS "Bypass summing" 0.0 0.0 1.0 1.0

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    float SUM_RW;
    float SUM_GW;
    float SUM_BW;
    float SUM_AW;

    float SPECIAL_PCE_INPUT_TYPE;

#ifdef OPTION_DEBUG
    float DEBUG_SUM_BYPASS;
#endif
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#define SUM_RW config.SUM_RW
#define SUM_GW config.SUM_GW
#define SUM_BW config.SUM_BW
#define SUM_AW config.SUM_AW
#define SPECIAL_PCE_INPUT_TYPE config.SPECIAL_PCE_INPUT_TYPE

#ifdef OPTION_DEBUG
#define DEBUG_SUM_BYPASS config.DEBUG_SUM_BYPASS
#endif


#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec4 vWeights;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;
    if (SPECIAL_PCE_INPUT_TYPE > 0.5) {
        vWeights = vec4(1.0);
    } else {
        vWeights = vec4(SUM_RW, SUM_GW, SUM_BW, SUM_AW);
    }
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(location = 1) in vec4 vWeights;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    vec4 channels = texture(Source, vTexCoord);
#ifdef OPTION_DEBUG
    if (DEBUG_SUM_BYPASS > 0.5) {
        FragColor = vec4(channels.r, 0.0, 0.0, 0.0);
        return;
    }
#endif
    float sum = dot(channels, vWeights);
    FragColor = vec4(sum, 0.0, 0.0, 0.0);
}
