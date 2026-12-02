#version 450

// Filename: dac.slang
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
// Digital-to-Analog Converter (DAC) stage
// ----------------------------------------
// Input: YC (Y in R, modulated C in G)
// Output: YC with bias/gain applied (float format)
//
// Applies system-level bias and gain adjustments to luma and chroma
// channels, simulating DAC-level signal conditioning. Also applies
// encoder setup pedestal to luma if enabled.

#pragma name DAC
#pragma format R16G16B16A16_SFLOAT

#include "common.inc"
#include "digital.inc"
#include "subframe.inc"
#include "contract.inc"

#include "menus/parameters/digital-component.inc"
#pragma include_optional "../config/options.cfg"
#include "region-select.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-encode.inc"
#include "menus/parameters/sys-timing.inc"
#include "timing-profiles.inc"


#ifdef OPTION_DEBUG
#pragma parameter DEBUG_DAC_HEADER " —— Debug DAC —— " 0.0 0.0 0.0 0.0
#pragma parameter DAC_BYPASS "Bypass DAC stage" 0.0 0.0 1.0 1.0
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float OriginalFPS;
    float WORKING_BITS;
    float DAC_BITS;
    float DITHER;
    float ENCODER_SETUP;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float VIDEO_MODE;
    float SYS_BIAS_Y;
    float SYS_BIAS_U;
    float SYS_BIAS_V;
    float SYS_GAIN_Y;
    float SYS_GAIN_U;
    float SYS_GAIN_V;
    float DEBUG_DITHER;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;

#ifdef OPTION_DEBUG
    float DAC_BYPASS;
#endif  // OPTION_DEBUG

} config;

#ifdef OPTION_DEBUG
#define DAC_BYPASS config.DAC_BYPASS
#endif  // OPTION_DEBUG

#define WORKING_BITS config.WORKING_BITS
#define DAC_BITS config.DAC_BITS
#define DITHER config.DITHER
#define ENCODER_SETUP region_resolve_encoder_setup(config.ENCODER_SETUP, config.OriginalFPS, config.REGION_SELECT_525)
#define VIDEO_MODE config.VIDEO_MODE
#define SYS_BIAS_Y config.SYS_BIAS_Y
#define SYS_BIAS_U config.SYS_BIAS_U
#define SYS_BIAS_V config.SYS_BIAS_V
#define SYS_GAIN_Y config.SYS_GAIN_Y
#define SYS_GAIN_U config.SYS_GAIN_U
#define SYS_GAIN_V config.SYS_GAIN_V
#define DEBUG_DITHER config.DEBUG_DITHER

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
    vec4 OriginalSize;
    float TIMING_PROFILE;
    float TIMING_MODE;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec3 gain;
layout(location = 2) out vec3 bias;
layout(location = 3) flat out float CarrierPresent;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    // Convert dB gain controls into linear amplitudes.
    float gain_y = db_to_linear(SYS_GAIN_Y);
    float gain_u = db_to_linear(SYS_GAIN_U);
    float gain_v = db_to_linear(SYS_GAIN_V);

    gain = vec3(gain_y, gain_u, gain_v);

    // Convert IRE to voltage: bias = IRE * 10e-3
    float bias_y = SYS_BIAS_Y * 10e-3;
    float bias_u = SYS_BIAS_U * 10e-3;
    float bias_v = SYS_BIAS_V * 10e-3;

    bias = vec3(bias_y, bias_u, bias_v);
    int mode = timing_profile_select(global.TIMING_PROFILE, global.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, global.TIMING_MODE);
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
layout(location = 1) in vec3 gain;
layout(location = 2) in vec3 bias;
layout(location = 3) flat in float CarrierPresent;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    vec3 color = texture(Source, vTexCoord).rgb;
    if (VIDEO_MODE <= 1.5 && (isnan(CarrierPresent) || isinf(CarrierPresent))) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }

#ifdef OPTION_DEBUG
    if (DAC_BYPASS > 0.5) {
        FragColor = vec4(color, 1.0);
        return;
    }
#endif  // OPTION_DEBUG

    int bits = int(DAC_BITS + 0.5);
    int working_bits = int(WORKING_BITS + 0.5);

    if (VIDEO_MODE > 1.5) {
        // Component mode: adjust Pb/Pr separately
        vec3 ycbcr = color;

        // Apply dithering before quantization
        if (DITHER > 0.5) {
            vec2 screen_coord = vTexCoord.xy * config.OutputSize.xy;
            uint frame = temporal_frame_index(
                config.FrameCount,
                config.CurrentSubFrame,
                config.TotalSubFrames);
            ycbcr = apply_dither(ycbcr, working_bits, bits, screen_coord, frame, 0xB7E15163u);
        }

        // Quantize to output bit depth
        if (bits == 6) {
            ycbcr = quantize_6bit(ycbcr);
        } else if (bits == 8) {
            ycbcr = quantize_8bit(ycbcr);
        } else if (bits == 10) {
            ycbcr = quantize_10bit(ycbcr);
        } else {
            ycbcr = quantize(ycbcr, bits);
        }

        // Restore full-range PbPr from limited range
        vec3 ypbpr = unlimit_ycbcr(ycbcr, bits);

        // Apply bias and gain
        ypbpr = gain * (ypbpr + bias);

        FragColor = vec4(ypbpr, 1.0);
        return;
    }

    float y = color.r;
    float c = color.g;

    // Apply dithering before quantization
    if (DITHER > 0.5) {
        vec2 screen_coord = vTexCoord.xy * config.OutputSize.xy;
        uint frame = temporal_frame_index(
            config.FrameCount,
            config.CurrentSubFrame,
            config.TotalSubFrames);
        y = apply_dither(y, working_bits, bits, screen_coord, frame, 0xB7E15163u);
        c = apply_dither(c, working_bits, bits, screen_coord, frame, 0x8AED2A6Bu);
    }

    // Quantize to output bit depth
    if (bits == 6) {
        y = quantize_6bit(y);
        c = quantize_6bit(c);
    } else if (bits == 8) {
        y = quantize_8bit(y);
        c = quantize_8bit(c);
    } else if (bits == 10){
        y = quantize_10bit(y);
        c = quantize_10bit(c);
    } else {
        y = quantize(y, bits);
        c = quantize(c, bits);
    }

    const float INV_SQRT2 = 0.70710678;

    c = (c - 0.5) / INV_SQRT2;  // Remove offset and restore gain

    // Apply encoder setup to luma if enabled
    if (ENCODER_SETUP > 0.5) {
        y = 0.925 * (y + 0.075);
    }

    // Apply bias and gain
    y = gain.x * (y + bias.x);
    c = gain.y * (c + bias.y);
    if (CarrierPresent < 0.5)
        c = 0.0;

    if (VIDEO_MODE < 0.5) {
        // Composite mode: sum chroma into luma
        y += c;
        c = 0.0;
    }

    FragColor = vec4(y, c, 0.0, 1.0);
}
