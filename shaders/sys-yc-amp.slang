#version 450

// Filename: sys-yc-amp.slang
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

#pragma name YCAmplifier
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/fab-sys-yc-amp.inc"

#include "include/common.inc"
#include "include/decibel.inc"
#include "include/contract-timing.inc"
#include "include/cfetch-timing.inc"
#include "include/timing-selection.inc"

#pragma parameter DEBUG_SYS_YC_AMP_HEADER " —— Debug Sys YC Amp —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_AMP_BYPASS "Bypass YC Amplifier" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 TimingSize;
    float OriginalFPS;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float SYS_BIAS_Y;
    float SYS_BIAS_C;
    float SYS_GAIN_Y;
    float SYS_GAIN_C;

#ifdef OPTION_DEBUG
    float SYS_YC_AMP_BYPASS;
#endif  // OPTION_DEBUG

} config;

#ifdef OPTION_DEBUG
#define SYS_YC_AMP_BYPASS config.SYS_YC_AMP_BYPASS
#endif  // OPTION_DEBUG

#define SYS_BIAS_Y config.SYS_BIAS_Y
#define SYS_BIAS_C config.SYS_BIAS_C

#define SYS_GAIN_Y config.SYS_GAIN_Y
#define SYS_GAIN_C config.SYS_GAIN_C

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec2 gain;
layout(location = 2) out vec2 bias;
layout(location = 3) flat out float CarrierPresent;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    gain = vec2(
        db_to_linear(SYS_GAIN_Y),
        db_to_linear(SYS_GAIN_C)
    );

    bias = vec2(
        SYS_BIAS_Y * 10e-3,
        SYS_BIAS_C * 10e-3
    );
    CarrierPresent = 0.0;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec2 gain;
layout(location = 2) in vec2 bias;
layout(location = 3) flat in float CarrierPresent;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float sc_hz = cfetch_timing_yc_signal(Timing).z;
    float carrier_present = header.y < 0.0 || isnan(sc_hz) || isinf(sc_hz) || sc_hz < 0.0
        ? uintBitsToFloat(0x7fc00000u) : (sc_hz == 0.0 ? 0.0 : 1.0);
    if (isnan(carrier_present) || isinf(carrier_present)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 v = texture(Source, vTexCoord).rg;

#ifdef OPTION_DEBUG
    if (SYS_YC_AMP_BYPASS > 0.5) {
        FragColor = vec4(v, 0.0, 1.0);
        return;
    }
#endif  // OPTION_DEBUG

    v = gain * v + bias;
    if (carrier_present < 0.5)
        v.g = 0.0;
    FragColor = vec4(v, 0.0, 1.0);
}
