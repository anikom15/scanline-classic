#version 450

// Filename: display-input-yc.slang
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
// YC input processing
// Handles monitor modes, passes sync channel through
//
// Input: YC signal
// Output: YC signal

#pragma name DisplayInputYC
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/ada-user-input-common.inc"
#include "menus/parameters/add-user-input-yc.inc"

#include "include/display-input.inc"

#pragma parameter DEBUG_INPUT_YC_HEADER " —— Debug YC Input —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_INPUT_YC_BYPASS "Bypass YC input processing" 0.0 0.0 1.0 1.0

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    float BW_ENABLE;
    float BW_MODE;

#ifdef OPTION_DEBUG
    float DEBUG_INPUT_YC_BYPASS;
#endif  // OPTION_DEBUG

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
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
#ifdef OPTION_DEBUG
    if (config.DEBUG_INPUT_YC_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif  // OPTION_DEBUG

    vec2 yc = texture(Source, vTexCoord).rg;
    float y = bw_y_yc(yc, int(config.BW_MODE));
    vec2 color = mix(yc, vec2(y, 0.0), config.BW_ENABLE);

    FragColor = vec4(color, 0.0, 1.0);
}
