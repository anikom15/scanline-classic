#version 450

// Filename: display-yc-demod.slang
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
// Display-side S-Video decoder I, demodulator
// -------------------------------------------
// Input: Real Y, modulated C voltage
// Output: Real YBR voltage (unfiltered)
//
// Demodulates the chroma channel from a real subcarrier.  The sample rate
// must be high enough to avoid aliasing from mixer images.

#pragma name DisplaySVideoDemod
#pragma format R16G16B16A16_SFLOAT

#include "common.inc"
#include "color.inc"
#include "contract.inc"
#include "dsp.inc"
#include "comb.inc"

#include "menus/parameters/display-yc.inc"
#pragma include_optional "../config/options.cfg"
#include "region-select.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/user-video.inc"


#include "timing-profiles.inc"
#include "raster-mapping.inc"
#include "signal-standard.inc"

#define TIMING_PROFILE_MODE timingProfileMode

#pragma parameter DEBUG_DISPLAY_SVIDEO_DEMOD_HEADER " —— Debug Display S-Video Demodulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_SVIDEO_DEMOD_BYPASS "Bypass display S-Video stage" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0
#pragma parameter CORRELATION "PAL delay-line correlation" 0.5 0.0 1.0 0.01
#pragma parameter COMB_ADJUST_X "PAL delay-line phase adjustment X (samples)" 0.0 -10.0 10.0 0.01
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    float PIXEL_CLOCK_MODE;
    float PIXEL_CLOCK_WHOLE;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float H_FREQ_MODE;
    float H_FREQ;
    float H_BLANK_FUZZ;
    float V_FREQ_MODE;
    float V_FREQ;
    float PHASE_ZERO;
    float SHORTEN_ODD_FIELD_TIME;
    float FIELD_ODD;

    float DECODER_SETUP;
    float PAL_DECODER_MODE;

    float USER_COLOR;
    float USER_TINT;

#ifdef OPTION_DEBUG
    float DISPLAY_SVIDEO_DEMOD_BYPASS;
    float CORRELATION;
    float COMB_ADJUST_X;
#endif  // OPTION_DEBUG

    float PIXEL_CLOCK_FRAC11;
} config;

#define PIXEL_CLOCK_MODE timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE)
#define PIXEL_CLOCK timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11)))
#define SC_FREQ_MODE timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625)
#define SC_FREQ timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11))
#define H_FREQ_MODE timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE)
#define H_FREQ timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ)
#define H_BLANK_FUZZ config.H_BLANK_FUZZ
#define V_FREQ_MODE timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE)
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD, config.V_FREQ)
#define PHASE_ZERO (config.PHASE_ZERO + timing_profile_initial_phase(TIMING_PROFILE_MODE, 0.0))
#define SHORTEN_ODD_FIELD_TIME timing_profile_field_adjustment(TIMING_PROFILE_MODE, config.SHORTEN_ODD_FIELD_TIME)
#define FIELD_ODD config.FIELD_ODD

#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)

#define DECODER_SETUP region_resolve_decoder_setup(config.DECODER_SETUP, config.OriginalFPS, global.REGION_SELECT_525)
#define PAL_DECODER_MODE config.PAL_DECODER_MODE

#define USER_COLOR config.USER_COLOR
#define USER_TINT config.USER_TINT

#ifdef OPTION_DEBUG
#define DISPLAY_SVIDEO_DEMOD_BYPASS config.DISPLAY_SVIDEO_DEMOD_BYPASS
#endif  // OPTION_DEBUG

layout(std140, binding = 0) uniform UBO
{
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;
    float PIXEL_CLOCK_FRAC6;
#ifdef OPTION_DEBUG
    float DEBUG_PAL;
#endif
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out double FrameWidth;
layout(location = 3) flat out float DataLength;
layout(location = 4) flat out float InitialSubcarrierPhaseFrac;
layout(location = 5) flat out float Fs;
layout(location = 6) flat out float Fsc;
layout(location = 7) flat out float HorizontalFrequency;
layout(location = 8) flat out float StorageWidth;
layout(location = 9) flat out float TextureFits;
layout(location = 10) flat out vec4 vRasterPattern;
layout(location = 11) flat out float DecoderPal;
layout(location = 12) flat out ivec2 vRasterExceptions;
layout(location = 13) flat out float ColorLock;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        FIELD_ODD, vRasterPattern, vRasterExceptions);
    float debug_pal = 0.0;
#ifdef OPTION_DEBUG
    debug_pal = global.DEBUG_PAL;
#endif
    DecoderPal = region_display_pal(signal_pal(TIMING_PROFILE_MODE, config.OriginalFPS, debug_pal),
        config.OriginalFPS, global.REGION_SELECT_525);
    float display_carrier_mode = region_display_carrier_mode(
        config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625);
    vec3 display_carrier_parts = display_carrier_mode < 0.0 ? vec3(-1.0)
        : display_carrier_mode == 3.0 ? PAL_M_FSC_PARTS
        : display_carrier_mode == 6.0 ? PAL_N_FSC_PARTS : vec3(display_carrier_mode);

    InitialSubcarrierPhaseFrac = contract_initial_subcarrier_phase_frac(
        config.OriginalSize.xy, config.OriginalFPS, config.FrameCount,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        SC_FREQ_MODE, SC_FREQ,
        H_FREQ_MODE, H_FREQ,
        V_FREQ_MODE, V_FREQ,
        SHORTEN_ODD_FIELD_TIME,
        FIELD_ODD,
        vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11),
        vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11),
        timing_profile_pixel_ratio(TIMING_PROFILE_MODE),
        PHASE_ZERO,
        timing_profile_field_clock_numerators(TIMING_PROFILE_MODE),
        timing_profile_field_clock_denominators(TIMING_PROFILE_MODE),
        timing_profile_first_field_odd(TIMING_PROFILE_MODE, -1.0), display_carrier_parts
    );

    FrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ,
        DSP_WORKING_FS
    ), DSP_WORKING_FS);

    float FrameHeight = contract_frame_height(
        config.OriginalSize.xy, config.OriginalFPS,
        V_FREQ_MODE, V_FREQ,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ
    );

    DataLength = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, FIELD_ODD, FrameWidth, contract_data_length(FrameWidth, FrameHeight)), 1.0);
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;

    Fs = contract_working_sample_rate(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ,
        DSP_WORKING_FS
    );

    Fsc = contract_subcarrier_freq_hz(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ
    );
    ColorLock = timingProfileMode < 0 ? uintBitsToFloat(0x7fc00000u)
        : region_color_lock(Fsc, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625);
    Fsc = compute_receiver_subcarrier_freq(display_carrier_mode, Fsc, config.OriginalFPS);

    HorizontalFrequency = contract_h_frequency(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ
    );
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in double FrameWidth;
layout(location = 3) flat in float DataLength;
layout(location = 4) flat in float InitialSubcarrierPhaseFrac;
layout(location = 5) flat in float Fs;
layout(location = 6) flat in float Fsc;
layout(location = 7) flat in float HorizontalFrequency;
layout(location = 8) flat in float StorageWidth;
layout(location = 9) flat in float TextureFits;
layout(location = 10) flat in vec4 vRasterPattern;
layout(location = 11) flat in float DecoderPal;
layout(location = 12) flat in ivec2 vRasterExceptions;
layout(location = 13) flat in float ColorLock;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

#ifdef OPTION_DEBUG
#define CORRELATION config.CORRELATION
#define COMB_ADJUST_X config.COMB_ADJUST_X
#else
const float CORRELATION = 0.5;
const float COMB_ADJUST_X = 0.0;
#endif  // OPTION_DEBUG

void main()
{
    float storage_width = StorageWidth;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (DISPLAY_SVIDEO_DEMOD_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif  // OPTION_DEBUG

    if (isnan(InitialSubcarrierPhaseFrac) || isinf(InitialSubcarrierPhaseFrac) ||
        isnan(ColorLock) || isinf(ColorLock)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }

    vec2 UV = vTexCoord * config.OutputSize.xy;
    float sample_x = floor(UV.x);
    float sample_y = floor(UV.y);

    if (sample_x >= storage_width) {
        FragColor = vec4(0.0);
        return;
    }

    float sample_index = sample_y * storage_width + sample_x;
    if (sample_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }

    vec2 yc = fetch_input_sample(Source, config.OutputSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0).rg;

    if (ColorLock < 0.5) {
        float y = mix(yc.r, (yc.r - 0.075) / 0.925, DECODER_SETUP);
        FragColor = vec4(y, 0.0, 0.0, 1.0);
        return;
    }

    // Demodulate chroma from real subcarrier
    float phase = 2.0 * PI * carrier_phase(
        sample_index,
        Fsc, Fs, InitialSubcarrierPhaseFrac
    );

    // PAL V-axis alternation is applied after delay-line component separation.
    vec2 raster = raster_position(vRasterPattern, vRasterExceptions, sample_index, FrameWidth);
    float decoder_pal = DecoderPal;
    float pal_v_sign = 1.0 - 2.0 * floor(mod(raster.y, 2.0)) * decoder_pal;

    float c_gain = 0.01 * (2.0 * USER_COLOR);
    float c_phase = PI * USER_TINT / 180.0;
    float phase_with_hue = phase + c_phase;
    vec2 simple_components = vec2(
        2.0 * yc.g * sin(phase_with_hue),
        pal_v_sign * 2.0 * yc.g * cos(phase_with_hue));
    vec2 chroma_components = simple_components;

    if (decoder_pal > 0.5 && PAL_DECODER_MODE > 0.5 &&
        Fsc > 0.0 && Fs > 0.0 && HorizontalFrequency > 0.0) {
        float phase_inc_per_sample = 2.0 * PI * Fsc / Fs;
        float previous_y = max(raster.y - 1.0, 0.0);
        vec2 previous_range = raster_line_range(vRasterPattern, vRasterExceptions, previous_y, FrameWidth);
        float system_phase_shift = comb_system_phase_shift(Fsc, HorizontalFrequency);
        if (vRasterExceptions.x >= 0)
            system_phase_shift = comb_system_phase_shift(Fsc, Fs / previous_range.y);
        float phase_offset = comb_phase_offset(0.0, system_phase_shift, phase_inc_per_sample);
        phase_offset += COMB_ADJUST_X;

        float pal_delay = fetch_comb_line_sample(
            Source, config.OutputSize.xy, raster.x - phase_offset, previous_range,
            storage_width, ceil(DataLength), 1);
        vec2 delay_components = vec2(
            (yc.g + pal_delay) * sin(phase_with_hue),
            pal_v_sign * (yc.g - pal_delay) * cos(phase_with_hue));

        if (PAL_DECODER_MODE > 1.5) {
            float previous_phase = 2.0 * PI * carrier_phase(
                sample_index - previous_range.y,
                Fsc, Fs, InitialSubcarrierPhaseFrac);
            float actual_phase_shift = normalize_phase(phase - previous_phase);
            float phase_error = normalize_phase(actual_phase_shift - system_phase_shift);
            float phase_blend = smoothstep(0.017453, 0.087266, abs(phase_error));

            float correlation = comb_point_correlation(yc.g, pal_delay);
            float correlation_weight = smoothstep(
                CORRELATION - 0.05, CORRELATION + 0.05, correlation);
            chroma_components = mix(
                simple_components, delay_components,
                max(phase_blend, correlation_weight));
        } else {
            chroma_components = delay_components;
        }
    }

    float setup_gain = mix(1.0, 1.0 / 0.925, DECODER_SETUP);
    vec3 component = vec3(
        mix(yc.r, (yc.r - 0.075) / 0.925, DECODER_SETUP),
        setup_gain * chroma_components * c_gain
    );

    FragColor = vec4(yuv_to_ybr(component), 1.0);
}
