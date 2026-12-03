// Filename: sys-ybr-yc-common.inc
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
// System-level YC modulation
// --------------------------
// SYS_COMPONENT_YC_MODE accepts component video and outputs YC or composite;
// otherwise this shader accepts RGBS and outputs YC.

// lint: allow-stage-template
#include "common.inc"
#include "color.inc"
#include "contract.inc"
#include "dsp.inc"

#pragma include_optional "../config/options.cfg"

#include "region-select.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-encode.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/noise-yc.inc"
#include "menus/parameters/noise-cv.inc"


#include "timing-profiles.inc"
#include "raster-mapping.inc"
#include "signal-standard.inc"

#define TIMING_PROFILE_MODE timingProfileMode

#pragma parameter DEBUG_SYS_COMPONENT_YC_HEADER " —— Debug Sys component to YC Modulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SYS_COMPONENT_YC_BYPASS "Bypass Sys Y/C Modulator" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0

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

    float ENCODER_SETUP;
    float CARRIER_SHAPE;

    float SVIDEO;

    float YC_CARRIER_LEAKAGE;
    float YC_IQ_GAIN_IMBALANCE;
    float YC_IQ_PHASE_IMBALANCE;

#ifdef OPTION_DEBUG
    float DEBUG_SYS_COMPONENT_YC_BYPASS;
#endif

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

#define ENCODER_SETUP region_resolve_encoder_setup(config.ENCODER_SETUP, config.OriginalFPS, global.REGION_SELECT_525)
#define CARRIER_SHAPE config.CARRIER_SHAPE
#ifdef OPTION_DEBUG
#define DEBUG_PAL_VALUE global.DEBUG_PAL
#else
#define DEBUG_PAL_VALUE 0.0
#endif

#define SVIDEO config.SVIDEO

#define YC_CARRIER_LEAKAGE config.YC_CARRIER_LEAKAGE
#define YC_IQ_GAIN_IMBALANCE config.YC_IQ_GAIN_IMBALANCE
#define YC_IQ_PHASE_IMBALANCE config.YC_IQ_PHASE_IMBALANCE

#ifdef OPTION_DEBUG
#define DEBUG_SYS_COMPONENT_YC_BYPASS config.DEBUG_SYS_COMPONENT_YC_BYPASS
#endif

layout(std140, set = 0, binding = 0) uniform UBO
{
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;
    float PIXEL_CLOCK_FRAC6;

    float CV_DIFFERENTIAL_GAIN;
    float CV_DIFFERENTIAL_PHASE;

#ifdef OPTION_DEBUG
    float DEBUG_PAL;
#endif
} global;

struct SysComponentYCState
{
    double frame_width;
    float frame_height;
    float data_length;
    float initial_subcarrier_phase_frac;
    float fs;
    float fsc;
    float carrier_leakage;
    float iq_gain;
    float iq_phase;
};

// Derive field length, carrier phase/rates and encoder imbalance from the
// selected timing profile and uniforms for reuse across the fragment stage.
SysComponentYCState compute_sys_component_yc_state(int timingProfileMode)
{
    SysComponentYCState state;

    state.initial_subcarrier_phase_frac = contract_initial_subcarrier_phase_frac(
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
        timing_profile_first_field_odd(TIMING_PROFILE_MODE, -1.0), vec3(-1.0)
    );

#ifdef SYS_YC_PIXEL_MODE
    state.frame_width = contract_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ
    );
#else
    state.frame_width = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ,
        DSP_WORKING_FS
    ), DSP_WORKING_FS);
#endif

    state.frame_height = contract_frame_height(
        config.OriginalSize.xy, config.OriginalFPS,
        V_FREQ_MODE, V_FREQ,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ
    );

    state.data_length = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, FIELD_ODD, state.frame_width,
        contract_data_length(state.frame_width, state.frame_height)), 1.0);

#ifdef SYS_YC_PIXEL_MODE
    state.fs = contract_fs_original(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK
    );
#else
    state.fs = contract_working_sample_rate(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK,
        H_FREQ_MODE, H_FREQ,
        DSP_WORKING_FS
    );
#endif

    state.fsc = contract_subcarrier_freq_hz(
        config.OriginalFPS,
        SC_FREQ_MODE, SC_FREQ
    );

    state.carrier_leakage = pow(10.0, YC_CARRIER_LEAKAGE / 20.0);
    state.iq_gain = pow(10.0, YC_IQ_GAIN_IMBALANCE / 20.0);
    state.iq_phase = YC_IQ_PHASE_IMBALANCE * PI / 180.0 ;

    return state;
}

// Encode component Y and color differences into Y/C at sample_index and line
// sample_y. fsc/fs are Hz, initial phase is in cycles, imbalance phase and
// dphase are radians and degrees respectively; PAL alternates V by line.
// Differential gain/phase apply only to composite, not S-video.
vec2 modulate_sys_component_yc(
    vec3 component,
    float sample_index,
    float sample_y,
    float fsc,
    float fs,
    float initial_subcarrier_phase_frac,
    float carrier_leakage,
    float iq_imbalance_gain,
    float iq_imbalance_phase,
    float dgain,
    float dphase,
    float pal)
{
    if (fsc == 0.0)
        return vec2(mix(component.r, 0.925 * (component.r + 0.075), ENCODER_SETUP), 0.0);

    component.g *= 0.492111;
    component.b *= 0.877283;

    float phase = 2.0 * PI * carrier_phase(
        sample_index,
        fsc, fs, initial_subcarrier_phase_frac
    );

    float gdiff;
    float pdiff;
    // Differential gain and phase apply to composite signal
    if (SVIDEO > 0.5) {
        gdiff = 1.0;
        pdiff = 0.0;
    } else {
        gdiff = 1.0 - dgain * pow(component.r, 2.0);
        pdiff = (PI / 180.0) * dphase * pow(component.r, 2.0);
    }

    vec2 carrier = vec2(sin(phase + iq_imbalance_phase + pdiff), cos(phase + pdiff));

    if (CARRIER_SHAPE > 0.5) {
        // Generate carrier harmonics up to Nyquist frequency
        const int MAX_I = 49;

        for (int i = 1; i < MAX_I; ++i) {
            float n = float(2 * i + 1);  // Odd harmonics

            if (n * fsc > fs * 0.5)
                break;

            // Add the harmonic to the carrier
            carrier += vec2(
                sin(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_subcarrier_phase_frac) + iq_imbalance_phase + pdiff) / n,
                cos(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_subcarrier_phase_frac) + pdiff) / n
            );
        }
    }

    float pal_v_sign = 1.0 - 2.0 * floor(mod(sample_y, 2.0)) * pal;

    component.g /= sqrt(iq_imbalance_gain);
    component.b *= sqrt(iq_imbalance_gain);

    vec2 yc = vec2(
        mix(component.r, 0.925 * (component.r + 0.075), ENCODER_SETUP),
        gdiff * dot(mix(1.0, 0.925, ENCODER_SETUP) * component.gb,
            vec2(carrier.x, pal_v_sign * carrier.y))
    );

    yc.g += carrier_leakage * carrier.y;
    return yc;
}

#ifdef SYS_YC_PIXEL_MODE
vec3 modulate_sys_component_yc3(
    vec3 component,
    float sample_index,
    float sample_y,
    float fsc,
    float fs,
    float initial_subcarrier_phase_frac,
    float carrier_leakage,
    float iq_imbalance_gain,
    float iq_imbalance_phase,
    float dgain,
    float dphase,
    float pal)
{
    float luma = mix(component.r, 0.925 * (component.r + 0.075), ENCODER_SETUP);
    if (fsc == 0.0)
        return vec3(luma, 0.0, 0.0);

    component.g *= 0.492111 / sqrt(iq_imbalance_gain);
    component.b *= 0.877283 * sqrt(iq_imbalance_gain);

    float phase = 2.0 * PI * carrier_phase(
        sample_index, fsc, fs, initial_subcarrier_phase_frac);
    float gdiff;
    float pdiff;
    if (SVIDEO > 0.5) {
        gdiff = 1.0;
        pdiff = 0.0;
    } else {
        gdiff = 1.0 - dgain * pow(component.r, 2.0);
        pdiff = (PI / 180.0) * dphase * pow(component.r, 2.0);
    }

    vec2 carrier = vec2(sin(phase + iq_imbalance_phase + pdiff), cos(phase + pdiff));
    if (CARRIER_SHAPE > 0.5) {
        const int MAX_I = 49;
        for (int i = 1; i < MAX_I; ++i) {
            float n = float(2 * i + 1);
            if (n * fsc > fs * 0.5)
                break;

            carrier += vec2(
                sin(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_subcarrier_phase_frac)
                    + iq_imbalance_phase + pdiff) / n,
                cos(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_subcarrier_phase_frac)
                    + pdiff) / n
            );
        }
    }

    float pal_v_sign = 1.0 - 2.0 * floor(mod(sample_y, 2.0)) * pal;
    float chroma_scale = gdiff * mix(1.0, 0.925, ENCODER_SETUP);
    float chroma_i = chroma_scale * component.g * carrier.x;
    float chroma_q = chroma_scale * component.b * pal_v_sign * carrier.y
        + carrier_leakage * carrier.y;

    return vec3(luma, chroma_i, chroma_q);
}
#endif

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out double FrameWidth;
layout(location = 3) flat out float DataLength;
layout(location = 4) flat out float InitialSubcarrierPhaseFrac;
layout(location = 5) flat out float Fs;
layout(location = 6) flat out float Fsc;
layout(location = 7) flat out float c_leakage;
layout(location = 8) flat out float g_iq;
layout(location = 9) flat out float p_iq;
layout(location = 10) flat out float StorageWidth;
layout(location = 11) flat out float TextureFits;
layout(location = 12) flat out vec4 vRasterPattern;
layout(location = 13) flat out float PalMode;
layout(location = 14) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        FIELD_ODD, vRasterPattern, vRasterExceptions);
    PalMode = signal_pal(TIMING_PROFILE_MODE, config.OriginalFPS, DEBUG_PAL_VALUE);
    SysComponentYCState state = compute_sys_component_yc_state(timingProfileMode);
    FrameWidth = state.frame_width;
    DataLength = state.data_length;
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;
    InitialSubcarrierPhaseFrac = state.initial_subcarrier_phase_frac;
    Fs = state.fs;
    Fsc = state.fsc;
    c_leakage = state.carrier_leakage;
    g_iq = state.iq_gain;
    p_iq = state.iq_phase;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in double FrameWidth;
layout(location = 3) flat in float DataLength;
layout(location = 4) flat in float InitialSubcarrierPhaseFrac;
layout(location = 5) flat in float Fs;
layout(location = 6) flat in float Fsc;
layout(location = 7) flat in float c_leakage;
layout(location = 8) flat in float g_iq;
layout(location = 9) flat in float p_iq;
layout(location = 10) flat in float StorageWidth;
layout(location = 11) flat in float TextureFits;
layout(location = 12) flat in vec4 vRasterPattern;
layout(location = 13) flat in float PalMode;
layout(location = 14) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    float storage_width = StorageWidth;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (DEBUG_SYS_COMPONENT_YC_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    if (isnan(InitialSubcarrierPhaseFrac) || isinf(InitialSubcarrierPhaseFrac)) {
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

#ifdef SYS_YC_PIXEL_MODE
    vec4 rgbs = fetch_input_sample(Source, config.OutputSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0);
    float sync = rgbs.a;
#ifdef SYS_COMPONENT_YC_MODE
    vec3 component = rgbs.rgb;
#else
    vec3 component = rgb_to_luma_chroma(rgbs.rgb);
#endif
#else
#ifdef SYS_COMPONENT_YC_MODE
    vec3 component = fetch_input_sample(Source, config.OutputSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0).rgb;
#else
    vec4 rgbs = fetch_input_sample(Source, config.OutputSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0);
    vec3 component = rgb_to_luma_chroma(rgbs.rgb);
    component.r += rgbs.a;
#endif
#endif

    vec2 raster = raster_position(vRasterPattern, vRasterExceptions, sample_index, FrameWidth);
#ifdef SYS_YC_PIXEL_MODE
    vec3 yc3 = modulate_sys_component_yc3(
        component, sample_index, raster.y,
        Fsc, Fs, InitialSubcarrierPhaseFrac,
        c_leakage, g_iq, p_iq,
        global.CV_DIFFERENTIAL_GAIN / 100.0, global.CV_DIFFERENTIAL_PHASE,
        PalMode
    );
    FragColor = vec4(yc3, sync);
#else
    vec2 yc = modulate_sys_component_yc(
        component, sample_index, raster.y,
        Fsc, Fs, InitialSubcarrierPhaseFrac,
        c_leakage, g_iq, p_iq,
        global.CV_DIFFERENTIAL_GAIN / 100.0, global.CV_DIFFERENTIAL_PHASE,
        PalMode
    );

#ifdef SYS_COMPONENT_YC_MODE
    vec2 cv = vec2(yc.r + yc.g, 0.0);
    FragColor = vec4(mix(cv, yc, SVIDEO), 0.0, 0.0);
#else
    FragColor = vec4(yc, 0.0, 0.0);
#endif  // SYS_COMPONENT_YC_MODE
#endif  // SYS_YC_PIXEL_MODE
}
