// Filename: noise-txrx-common.inc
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
// General noise injection in the selected sample domain
// --------------------------------------------
// Input: voltage
// Output: voltage
//
// Adds DeltaV-driven feedback and crosstalk to a framed 1D signal.
// Each stage uses a stochastic causal span bounded by 2^LOD. Line-aligned stage
// values are interpolated before their magnitudes are summed.
// Pixel variants run before sys-bandlimit; DSP and IQ variants run after it.

#pragma format R16G16B16A16_SFLOAT

#include "common.inc"
#include "contract.inc"
#include "dsp.inc"

#ifdef TRACE_NOISE
#include "color.inc"
#endif
#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"


#include "timing-profiles.inc"
#include "raster-mapping.inc"
#define TIMING_PROFILE_MODE timingProfileMode

#ifdef OPTION_XTALK_SAMPLE_COUNT
#else
#define OPTION_XTALK_SAMPLE_COUNT 11
#endif

#if OPTION_XTALK_SAMPLE_COUNT < 1 || OPTION_XTALK_SAMPLE_COUNT > 21
#error OPTION_XTALK_SAMPLE_COUNT must be between 1 and 21
#endif

#ifdef OPTION_DEBUG
#ifdef TRACE_NOISE
#pragma parameter DEBUG_TRACE_NOISE_HEADER " —— Debug Trace Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter TRACE_NOISE_BYPASS "Bypass trace noise" 0.0 0.0 1.0 1.0
#pragma parameter TRACE_NOISE_VIEW_MAG_DELTAV "View trace signed DeltaV" 0.0 0.0 1.0 1.0
#pragma parameter TRACE_NOISE_MAG_DELTAV_MIP_LOD "Trace DeltaV stage LOD" 0.0 0.0 20.0 1.0
#pragma parameter TRACE_NOISE_EXP "Trace noise exponent" 1.0 1.0 10.0 0.1
#pragma parameter TRACE_NOISE_SAMPLING "Trace DeltaV shaping (fixed, uniform, triangular)" 0.0 0.0 2.0 1.0
#else
#pragma parameter DEBUG_RGB_NOISE_HEADER " —— Debug Tx/Rx Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter TXRX_NOISE_BYPASS "Bypass Tx/Rx noise" 0.0 0.0 1.0 1.0
#pragma parameter TXRX_NOISE_VIEW_MAG_DELTAV "View signed DeltaV" 0.0 0.0 1.0 1.0
#pragma parameter TXRX_NOISE_MAG_DELTAV_MIP_LOD "DeltaV stage LOD" 0.0 0.0 20.0 1.0
#pragma parameter TXRX_NOISE_GAIN "Tx/Rx Noise Gain" 1.0 1.0 10.0 0.1
#pragma parameter TXRX_NOISE_SAMPLING "DeltaV sampling (fixed, uniform, triangular)" 2.0 0.0 2.0 1.0
#endif
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
    float V_FREQ_MODE;
    float V_FREQ;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float PIXEL_CLOCK_MODE;
    float PIXEL_CLOCK_WHOLE;
    float H_FREQ_MODE;
    float H_FREQ;

#ifdef TRACE_NOISE
    float TRACE_NOISE_FEEDBACK_DB;
    float TRACE_NOISE_XTALK_DB;
#elif defined(SEND_IQ_DOMAIN)
    float RF_TXRX_NOISE_FEEDBACK_DB;
    float RF_TXRX_NOISE_XTALK_DB;
#else
    float TXRX_NOISE_FEEDBACK_DB;
    float TXRX_NOISE_XTALK_DB;
#endif

#ifdef OPTION_DEBUG
#ifdef TRACE_NOISE
    float TRACE_NOISE_BYPASS;
    float TRACE_NOISE_VIEW_MAG_DELTAV;
    float TRACE_NOISE_MAG_DELTAV_MIP_LOD;
    float TRACE_NOISE_EXP;
    float TRACE_NOISE_SAMPLING;
#else
    float TXRX_NOISE_BYPASS;
    float TXRX_NOISE_VIEW_MAG_DELTAV;
    float TXRX_NOISE_MAG_DELTAV_MIP_LOD;
    float TXRX_NOISE_GAIN;
    float TXRX_NOISE_SAMPLING;
#endif
#endif  // OPTION_DEBUG
    float PIXEL_CLOCK_FRAC11;
    float PIXEL_CLOCK_FRAC6;
    float SC_FREQ_FRAC11;
} config;

#define V_FREQ_MODE timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE)
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, config.V_FREQ)
#define SC_FREQ_MODE timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625)
#define SC_FREQ timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, config.SC_FREQ_FRAC11))
#define PIXEL_CLOCK_MODE timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE)
#define PIXEL_CLOCK timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, config.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11)))
#define H_FREQ_MODE timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE)
#define H_FREQ timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ)
#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)

#ifdef TRACE_NOISE
#define TXRX_NOISE_FEEDBACK_DB config.TRACE_NOISE_FEEDBACK_DB
#define TXRX_NOISE_XTALK_DB config.TRACE_NOISE_XTALK_DB
#elif defined(SEND_IQ_DOMAIN)
#define TXRX_NOISE_FEEDBACK_DB config.RF_TXRX_NOISE_FEEDBACK_DB
#define TXRX_NOISE_XTALK_DB config.RF_TXRX_NOISE_XTALK_DB
#else
#define TXRX_NOISE_FEEDBACK_DB config.TXRX_NOISE_FEEDBACK_DB
#define TXRX_NOISE_XTALK_DB config.TXRX_NOISE_XTALK_DB
#endif

layout(std140, set = 0, binding = 0) uniform UBO
{
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    uint CurrentSubFrame;
    uint TotalSubFrames;
#ifdef TRACE_NOISE
    float TRACE_LAYOUT;
    float PHASE_ZERO;
    float SHORTEN_ODD_FIELD_TIME;
#endif
} global;

#ifdef OPTION_DEBUG
#ifdef TRACE_NOISE
#define TXRX_NOISE_BYPASS config.TRACE_NOISE_BYPASS
#define TXRX_NOISE_VIEW_MAG_DELTAV config.TRACE_NOISE_VIEW_MAG_DELTAV
#define TXRX_NOISE_MAG_DELTAV_MIP_LOD config.TRACE_NOISE_MAG_DELTAV_MIP_LOD
#define TXRX_NOISE_EXP config.TRACE_NOISE_EXP
#define TXRX_NOISE_SAMPLING config.TRACE_NOISE_SAMPLING
#else
#define TXRX_NOISE_BYPASS config.TXRX_NOISE_BYPASS
#define TXRX_NOISE_VIEW_MAG_DELTAV config.TXRX_NOISE_VIEW_MAG_DELTAV
#define TXRX_NOISE_MAG_DELTAV_MIP_LOD config.TXRX_NOISE_MAG_DELTAV_MIP_LOD
#define TXRX_NOISE_GAIN config.TXRX_NOISE_GAIN
#define TXRX_NOISE_SAMPLING config.TXRX_NOISE_SAMPLING
#endif
#else
#ifdef TRACE_NOISE
#define TXRX_NOISE_EXP 1.0
#define TXRX_NOISE_SAMPLING 0.0
#else
#define TXRX_NOISE_GAIN 1.0
#define TXRX_NOISE_SAMPLING 2.0
#endif  // TRACE_NOISE
#endif  // OPTION_DEBUG

struct NoiseTxRxState {
    double frame_width;
    float data_length; // Number of original-domain samples in the field.
    float storage_width; // Base signal stride; differs from frame_width when packed.
    float texture_fits; // Input and output capacity check.
    float max_lod; // Limited by quality, available levels and field length.
#if !defined(TRACE_NOISE) && !defined(SEND_PIXEL_DOMAIN) && !defined(SEND_IQ_DOMAIN)
    float carrier_present;
#endif
#ifdef TRACE_NOISE
    float fs;
    float fsc;
    float initial_subcarrier_phase_frac;
#endif
};

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out NoiseTxRxState vNoiseState;
layout(location = 11) flat out vec4 vRasterPattern;
layout(location = 12) flat out ivec2 vRasterExceptions;

// timingProfileMode is the selected timing-profile ID consumed by this file's
// profile macros. Returns frame width, data length, packed storage width,
// texture-fit status, and maximum LOD for the compile-time signal domain.
// Texture-fit status must be checked before sampling; no external state is changed.
NoiseTxRxState compute_noise_state(int timingProfileMode)
{
    NoiseTxRxState state;

#ifdef SEND_PIXEL_DOMAIN
    double frame_width = contract_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
#else
    double frame_width = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        DSP_WORKING_FS), DSP_WORKING_FS);
#endif
    state.frame_width = frame_width;
    float frame_height = contract_frame_height(
        config.OriginalSize.xy,
        config.OriginalFPS,
        V_FREQ_MODE,
        V_FREQ,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
    float nominal_data_length = ceil(contract_data_length(frame_width, frame_height));
    state.data_length = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        global.FrameCount, global.FIELD_ODD, frame_width, nominal_data_length), 1.0);
#ifdef SEND_IQ_DOMAIN
    state.data_length = ceil(state.data_length * (DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS));
    state.frame_width *= double(DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS);
#endif
    state.storage_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(config.OutputSize.xy, state.data_length, state.storage_width) &&
        contract_pixel_texture_fits(config.SourceSize.xy, state.data_length, state.storage_width) ? 1.0 : 0.0;
    state.max_lod = float(dyadic_max_lod(int(ceil(state.data_length)), OPTION_XTALK_SAMPLE_COUNT));
#if !defined(TRACE_NOISE) && !defined(SEND_PIXEL_DOMAIN) && !defined(SEND_IQ_DOMAIN)
    float sc_mode = SC_FREQ_MODE;
    float sc_hz = contract_subcarrier_freq_hz(config.OriginalFPS, sc_mode, SC_FREQ);
    state.carrier_present = timingProfileMode < 0 || isnan(sc_mode) || isinf(sc_mode) ||
        (sc_mode != 5.0 && !(sc_hz > 0.0))
        ? uintBitsToFloat(0x7fc00000u) : (sc_mode == 5.0 ? 0.0 : 1.0);
#endif
#ifdef TRACE_NOISE
    state.fs = contract_fs_original(config.OriginalFPS, SC_FREQ_MODE, SC_FREQ, PIXEL_CLOCK_MODE, PIXEL_CLOCK);
    state.fsc = contract_subcarrier_freq_hz(config.OriginalFPS, SC_FREQ_MODE, SC_FREQ);
    state.initial_subcarrier_phase_frac = contract_initial_subcarrier_phase_frac(
        config.OriginalSize.xy, config.OriginalFPS, global.FrameCount,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK, SC_FREQ_MODE, SC_FREQ, H_FREQ_MODE, H_FREQ, V_FREQ_MODE, V_FREQ,
        timing_profile_field_adjustment(TIMING_PROFILE_MODE, global.SHORTEN_ODD_FIELD_TIME),
        global.FIELD_ODD, vec3(config.PIXEL_CLOCK_WHOLE, config.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11),
        vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, config.SC_FREQ_FRAC11),
        timing_profile_pixel_ratio(TIMING_PROFILE_MODE),
        global.PHASE_ZERO + timing_profile_initial_phase(TIMING_PROFILE_MODE, 0.0),
        timing_profile_field_clock_numerators(TIMING_PROFILE_MODE),
        timing_profile_field_clock_denominators(TIMING_PROFILE_MODE),
        timing_profile_first_field_odd(TIMING_PROFILE_MODE, -1.0), vec3(-1.0));
#endif
    return state;
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, global.FrameCount,
        global.FIELD_ODD, vRasterPattern, vRasterExceptions);
    vNoiseState = compute_noise_state(timingProfileMode);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in NoiseTxRxState vNoiseState;
layout(location = 11) flat in vec4 vRasterPattern;
layout(location = 12) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
const int XTALK_SAMPLE_COUNT = OPTION_XTALK_SAMPLE_COUNT;

#ifdef TRACE_NOISE
// Match the distorted quadrature carrier used by the system YC encoder.
float trace_subcarrier(float sample_index, NoiseTxRxState state)
{
    if (state.fsc <= 0.0)
        return 0.0;
    float carrier = cos(2.0 * PI * carrier_phase(sample_index, state.fsc, state.fs, state.initial_subcarrier_phase_frac));
    for (int i = 1; i < 49; ++i) {
        float n = float(2 * i + 1);
        if (n * state.fsc > state.fs * 0.5)
            break;
        carrier += cos(2.0 * PI * carrier_phase(sample_index, n * state.fsc, state.fs, state.initial_subcarrier_phase_frac)) / n;
    }
    return carrier;
}

vec3 trace_crosstalk_drive(vec4 mag_delta)
{
    return vec3(
        mag_delta.g + 0.5 * mag_delta.b + mag_delta.a / 3.0,
        mag_delta.r + mag_delta.b + 0.5 * mag_delta.a,
        0.5 * mag_delta.r + mag_delta.g + mag_delta.a
    );
}

vec4 apply_trace_noise(vec4 signal, vec4 mag_delta, float feedback_gain, float crosstalk_gain, float gain)
{
    vec3 noise = feedback_gain * mag_delta.rgb + crosstalk_gain * trace_crosstalk_drive(mag_delta);
    return vec4(signal.rgb + gain * noise, signal.a);
}
#endif

// sample_index is a packed sample coordinate; state must describe the same
// frame layout. Negative indices are clamped to zero before the fetch.
vec4 sample_noise_signal(int sample_index, NoiseTxRxState state)
{
    int clamped_index = max(sample_index, 0);
    vec4 signal = fetch_input_sample(Source, config.SourceSize.xy, float(clamped_index),
        state.storage_width, ceil(state.data_length) - 1.0);
#ifdef TRACE_NOISE
    if (global.TRACE_LAYOUT > 1.5)
        signal.a = trace_subcarrier(float(clamped_index), state);
    else if (global.TRACE_LAYOUT > 0.5)
        signal.a = rgb_to_luma_chroma(signal.rgb).r;
    else
        signal.a = 0.0;
#endif
    return signal;
}

#ifdef TRACE_NOISE
vec4 sample_noise_signal(float sample_index, NoiseTxRxState state)
{
    float data_limit = max(ceil(state.data_length) - 1.0, 0.0);
    float clamped_index = clamp(sample_index, 0.0, data_limit);
    float index0 = floor(clamped_index);
    float index1 = min(index0 + 1.0, data_limit);
    float fraction = clamped_index - index0;
    vec4 signal = mix(
        sample_noise_signal(int(index0), state),
        sample_noise_signal(int(index1), state),
        fraction);
    if (global.TRACE_LAYOUT > 1.5)
        signal.a = trace_subcarrier(clamped_index, state);
    return signal;
}
#endif

#ifndef TRACE_NOISE
// Select a dyadic span for this sample and LOD. Stochastic modes hash the
// frame and zero-based subframe; mode > 1.5 biases toward shorter spans.
// Returns a span in [2^(lod_i-1) + 1, 2^lod_i] for stochastic modes, or
// exactly 2^lod_i when stochastic sampling is disabled or lod_i is zero.
int stochastic_delta_v_span(int sample_index, int lod_i)
{
    int span = 1 << lod_i;
    if (TXRX_NOISE_SAMPLING < 0.5 || lod_i == 0) {
        return span;
    }

    // RetroArch subframes are one-based; older hosts may leave both uniforms zero.
    uint total = max(global.TotalSubFrames, 1u);
    uint subframe = clamp(global.CurrentSubFrame, 1u, total) - 1u;
    uint tick = global.FrameCount * total + subframe;
    // The CV and RF variants can both appear in a single pipeline.
#ifdef SEND_IQ_DOMAIN
    const uint stream = 0x243F6A88u;
#elif defined(SEND_PIXEL_DOMAIN)
    const uint stream = 0x85A308D3u;
#else
    const uint stream = 0x13198A2Eu;
#endif
    uint seed = hash_u32(uint(sample_index) ^ hash_u32(uint(lod_i) ^ 0xA511E9B3u) ^
        hash_u32(hash_u32(tick ^ 0x6D2B79F5u) ^ stream));
    float u = float(hash_u32(seed) >> 8) * (1.0 / 16777216.0);
    if (TXRX_NOISE_SAMPLING > 1.5) {
        float v = float(hash_u32(seed ^ 0x63D83595u) >> 8) * (1.0 / 16777216.0);
        u = min(u, v);
    }
    int half_span = span >> 1;
    return half_span + 1 + min(int(u * float(half_span)), half_span - 1);
}
#else
// Return the exact mean span for the selected discrete distribution.
float trace_mean_delta_v_span(int lod_i)
{
    float span = float(1 << lod_i);
    if (TXRX_NOISE_SAMPLING < 0.5 || lod_i == 0)
        return span;

    float half_span = span * 0.5;
    if (TXRX_NOISE_SAMPLING < 1.5)
        return (3.0 * half_span + 1.0) * 0.5;

    return half_span + 1.0 +
        ((half_span - 1.0) * (2.0 * half_span - 1.0)) / (6.0 * half_span);
}
#endif

#ifdef SEND_IQ_DOMAIN
// Rectified DeltaV magnitudes form a nonnegative envelope; random polarity
// keeps that envelope from introducing a positive DC offset on the RF path.
float txrx_noise_polarity(int sample_index)
{
    uint total = max(global.TotalSubFrames, 1u);
    uint subframe = clamp(global.CurrentSubFrame, 1u, total) - 1u;
    uint tick = global.FrameCount * total + subframe;
    uint seed = hash_u32(uint(sample_index) ^ hash_u32(tick ^ 0xD3ADB33Fu));
    return (seed & 1u) == 0u ? -1.0 : 1.0;
}
#endif

// sample_index is within the field, lod_i selects the dyadic difference scale,
// and line_start anchors the span grid to the current raster line. state must
// match the sampled frame. Returns the interpolated vec4 delta; look-behind
// fetches before field start clamp to sample zero.
vec4 sample_delta_v_level(int sample_index, int lod_i, int line_start, NoiseTxRxState state)
{
#ifdef TRACE_NOISE
    float span = trace_mean_delta_v_span(lod_i);
    float offset = mod(float(sample_index - line_start), span);
    float anchor = float(sample_index) - offset;
#else
    int span = stochastic_delta_v_span(sample_index, lod_i);
    int offset = (sample_index - line_start) % span;
    int anchor = sample_index - offset;
#endif
    vec4 anchor_signal = sample_noise_signal(anchor, state);
    vec4 previous = sample_noise_signal(anchor - span, state);
    vec4 earlier = sample_noise_signal(anchor - 2 * span, state);
    return mix(previous - earlier, anchor_signal - previous, float(offset) / float(span));
}

void main()
{
    vec2 uv = vTexCoord * config.OutputSize.xy;
    int output_x_i = int(floor(uv.x));
    int output_y_i = int(floor(uv.y));
    float output_x = float(output_x_i);

    float storage_width = vNoiseState.storage_width;
    if (vNoiseState.texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    int sample_index_i = output_y_i * int(storage_width) + output_x_i;
    if (output_x >= storage_width || float(sample_index_i) >= vNoiseState.data_length) {
        FragColor = vec4(0.0);
        return;
    }
    float sample_index = float(sample_index_i);
    float input_limit = ceil(vNoiseState.data_length) - 1.0;

    vec4 sample_signal = fetch_input_sample(
        Source,
        config.SourceSize.xy,
        sample_index,
        storage_width,
        input_limit);

#if !defined(TRACE_NOISE) && !defined(SEND_PIXEL_DOMAIN) && !defined(SEND_IQ_DOMAIN)
    if (isnan(vNoiseState.carrier_present) || isinf(vNoiseState.carrier_present)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (vNoiseState.carrier_present < 0.5)
        sample_signal.g = 0.0;
#endif
#ifdef OPTION_DEBUG
    if (TXRX_NOISE_BYPASS > 0.5) {
        FragColor = sample_signal;
        return;
    }
#endif
#ifdef TRACE_NOISE
    if (global.TRACE_LAYOUT > 1.5 && vNoiseState.fsc > 0.0 &&
        (isnan(vNoiseState.initial_subcarrier_phase_frac) || isinf(vNoiseState.initial_subcarrier_phase_frac))) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#endif
    vec2 raster = raster_position(vRasterPattern, vRasterExceptions, sample_index, vNoiseState.frame_width);
    if (isnan(raster.x) || isinf(raster.x)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    int line_start = sample_index_i - int(raster.x);

#ifdef OPTION_DEBUG
    if (TXRX_NOISE_VIEW_MAG_DELTAV > 0.5) {
        int debug_lod = int(floor(clamp(TXRX_NOISE_MAG_DELTAV_MIP_LOD, 0.0, vNoiseState.max_lod)));
        vec4 debug_delta_v = sample_delta_v_level(sample_index_i, debug_lod, line_start, vNoiseState);
        FragColor = debug_delta_v;
        return;
    }
#endif  // OPTION_DEBUG

    vec4 mag_delta = vec4(0.0);
    int max_lod = int(vNoiseState.max_lod);

    int i = 0;
    for (i = 0; i < XTALK_SAMPLE_COUNT; ++i) {
        if (i > max_lod)
            break;

        vec4 delta_sample = sample_delta_v_level(sample_index_i, i, line_start, vNoiseState);
#ifdef TRACE_NOISE
        mag_delta += abs(delta_sample) / pow(float(i+1), TXRX_NOISE_EXP);
#else
        mag_delta += abs(delta_sample) / float(i+1);
#endif
    }

#ifdef SEND_IQ_DOMAIN
    vec4 noise_delta = mag_delta * txrx_noise_polarity(sample_index_i);
#else
    vec4 noise_delta = mag_delta;
#endif
    float feedback_gain = db_to_linear(TXRX_NOISE_FEEDBACK_DB);
    float crosstalk_gain = db_to_linear(TXRX_NOISE_XTALK_DB);
#ifdef TRACE_NOISE
    FragColor = apply_trace_noise(sample_signal, noise_delta, feedback_gain, crosstalk_gain, 1.0);
#else
    vec4 feedback = feedback_gain * noise_delta;
    vec4 crosstalk_drive = vec4(
        dot(noise_delta.gba, vec3(1.0)),
        dot(noise_delta.rba, vec3(1.0)),
        dot(noise_delta.rga, vec3(1.0)),
        dot(noise_delta.rgb, vec3(1.0))
    );
    vec4 crosstalk = crosstalk_gain * crosstalk_drive;

    vec4 out_signal = sample_signal + TXRX_NOISE_GAIN * (feedback + crosstalk);

#if !defined(SEND_PIXEL_DOMAIN) && !defined(SEND_IQ_DOMAIN)
    if (vNoiseState.carrier_present < 0.5)
        out_signal.g = 0.0;
#endif
    FragColor = out_signal;
#endif
}
