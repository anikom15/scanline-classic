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

#include "include/common.inc"
#include "include/decibel.inc"
#include "include/contract.inc"

#include "menus/parameters/sys-yc-amp.inc"
#include "menus/parameters/noise-txrx.inc"

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "include/timing-profiles.inc"

#pragma parameter DEBUG_SYS_YC_AMP_HEADER " —— Debug Sys YC Amp —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_AMP_BYPASS "Bypass YC Amplifier" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    float OriginalFPS;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;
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
    int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    float sc_mode = timing_profile_sc_mode(mode, config.SC_FREQ_MODE, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625);
    float sc_hz = contract_subcarrier_freq_hz(config.OriginalFPS, sc_mode,
        timing_decimal_value(vec3(config.SC_FREQ_WHOLE, config.SC_FREQ_FRAC6, config.SC_FREQ_FRAC11)));
    CarrierPresent = mode < 0 || isnan(sc_mode) || isinf(sc_mode) ||
        (sc_mode != 5.0 && !(sc_hz > 0.0))
        ? uintBitsToFloat(0x7fc00000u) : (sc_mode == 5.0 ? 0.0 : 1.0);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec2 gain;
layout(location = 2) in vec2 bias;
layout(location = 3) flat in float CarrierPresent;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    vec2 v = texture(Source, vTexCoord).rg;
    if (isnan(CarrierPresent) || isinf(CarrierPresent)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }

#ifdef OPTION_DEBUG
    if (SYS_YC_AMP_BYPASS > 0.5) {
        FragColor = vec4(v, 0.0, 1.0);
        return;
    }
#endif  // OPTION_DEBUG

    v = gain * v + bias;
    if (CarrierPresent < 0.5)
        v.g = 0.0;
    FragColor = vec4(v, 0.0, 1.0);
}
