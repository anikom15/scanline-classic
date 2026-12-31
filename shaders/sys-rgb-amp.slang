#version 450

// Filename: sys-rgb-amp.slang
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
// System-level amplifier
// ------------------------
// Input: Voltage
// Output: Voltage
//
// Can be used to alter channel level, e.g. to compensate an emulator's
// output being too dark or too bright

#pragma name RGBAmplifier
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/decibel.inc"
#include "menus/parameters/fac-sys-rgb-amp.inc"

#pragma include_optional "../config/options.cfg"

#pragma parameter DEBUG_SYS_RGB_AMP_HEADER " —— Debug Sys RGB Amp —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_RGB_AMP_BYPASS "Bypass RGB Amplifier" 0 0 1 1
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    float SYS_BIAS_R;
    float SYS_BIAS_G;
    float SYS_BIAS_B;
    float SYS_GAIN_R;
    float SYS_GAIN_G;
    float SYS_GAIN_B;

#ifdef OPTION_DEBUG
    float SYS_RGB_AMP_BYPASS;
#endif  // OPTION_DEBUG

#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#ifdef OPTION_DEBUG
#define SYS_RGB_AMP_BYPASS config.SYS_RGB_AMP_BYPASS
#endif  // OPTION_DEBUG

#define SYS_BIAS_R config.SYS_BIAS_R
#define SYS_BIAS_G config.SYS_BIAS_G
#define SYS_BIAS_B config.SYS_BIAS_B

#define SYS_GAIN_R config.SYS_GAIN_R
#define SYS_GAIN_G config.SYS_GAIN_G
#define SYS_GAIN_B config.SYS_GAIN_B


#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec4 gain;
layout(location = 2) out vec4 bias;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;

    gain = vec4(
        db_to_linear(SYS_GAIN_R),
        db_to_linear(SYS_GAIN_G),
        db_to_linear(SYS_GAIN_B),
        1.0);

    bias = vec4(
        SYS_BIAS_R * 10e-3,
        SYS_BIAS_G * 10e-3,
        SYS_BIAS_B * 10e-3,
        0.0);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec4 gain;
layout(location = 2) in vec4 bias;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    vec4 v = texture(Source, vTexCoord);

#ifdef OPTION_DEBUG
    if (SYS_RGB_AMP_BYPASS > 0.5) {
        FragColor = v;
        return;
    }
#endif  // OPTION_DEBUG

    v = gain * v + bias;
    FragColor = v;
}
