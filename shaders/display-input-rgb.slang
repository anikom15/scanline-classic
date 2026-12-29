#version 450

// Filename: display-input-rgb.slang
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
// RGB input processing
// Handles monitor modes, passes sync channel through
//
// Input: RGBS signal
// Output: RGBS signal

#pragma name DisplayInputRGB
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/ada-user-input-common.inc"
#include "menus/parameters/adb-user-input-rgb.inc"

#include "include/display-input.inc"

#pragma parameter DEBUG_INPUT_RGB_HEADER " —— Debug RGB Input —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_INPUT_RGB_BYPASS "Bypass RGB input processing" 0.0 0.0 1.0 1.0

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    float BW_ENABLE;
    float BW_MODE;

#ifdef OPTION_DEBUG
    float DEBUG_INPUT_RGB_BYPASS;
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
    if (config.DEBUG_INPUT_RGB_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif  // OPTION_DEBUG

    vec4 rgbs = texture(Source, vTexCoord);
    float y = bw_y_rgbs(rgbs, int(config.BW_MODE));
    vec4 color = mix(rgbs, vec4(y, 0.0, 0.0, rgbs.a), config.BW_ENABLE);

    FragColor = color;
}
