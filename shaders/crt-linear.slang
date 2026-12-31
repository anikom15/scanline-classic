#version 450

// Filename: crt-linear.slang
//
// Copyright (C) 2023 W. M. Martinez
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
// CRT Linear
// -----------
// Input: Normalized RGB signal [0.0, 1.0+)
// Output: Linear RGB luminance (YrYgYb) signal [0.0, 10 000.0]
//
// Linearizes CRT display output using BT.1886 transfer function
// with user-configurable brightness and picture controls.

#pragma name CRTLinear
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/aaa-user-common.inc"
#include "menus/parameters/daa-factory-region.inc"

#include "include/common.inc"
#include "include/gamma.inc"
#include "include/color.inc"

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    uint FrameCount;

    // User settings
    float USER_PICTURE;
    float USER_BRIGHTNESS;
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#define USER_PICTURE config.USER_PICTURE
#define USER_BRIGHTNESS config.USER_BRIGHTNESS


#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out float bt1886_a;
layout(location = 2) out float bt1886_b;
layout(location = 3) out vec3 luma_weights;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;

    // Precompute BT.1886 parameters for linearization
    const float gamma = 2.4;

    float black_level = 2.0 * USER_BRIGHTNESS / 100.0 - 1.0;
    float white_level = 2.0 * USER_PICTURE / 100.0 + black_level;
    bt1886_a = pow(white_level - black_level, gamma);
    bt1886_b = black_level / (white_level - black_level);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in float bt1886_a;
layout(location = 2) in float bt1886_b;
layout(location = 3) in vec3 luma_weights;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    // Linearize input using BT.1886 transfer function
    vec3 color = bt1886_linear(texture(Source, vTexCoord).rgb, bt1886_a, bt1886_b);

    FragColor = vec4(color, 1.0);
}
