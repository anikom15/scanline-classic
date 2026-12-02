#version 450

// Filename: sys-yc-chroma-filter.slang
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
// System Y/C chroma filter for the packed DSP sample stream.
// Input and output: luma in R, modulated chroma in G.
// C bandwidth is the baseband prototype bandwidth, i.e. half the bandpass width.
// The sampled sidebands can overlap near DC or Nyquist; kernel support is
// limited by the generated tap cap, including at automatic working rates.

#pragma name SysYCChromaFilter
#pragma format R16G16_SFLOAT

#include "common.inc"
#include "bandpass.inc"
#include "lowpass.inc"
#include "filter-taps.inc"
#include "contract.inc"
#include "dsp.inc"

#include "menus/parameters/sys-component.inc"
#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/sys-yc-chroma-filter.inc"


#include "timing-profiles.inc"
#define TIMING_PROFILE_MODE timingProfileMode

#ifdef OPTION_DEBUG
#pragma parameter DEBUG_SYS_YC_FILTER_HEADER " —— Debug Sys YC Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_FILTER_BYPASS "Bypass system YC filter" 0.0 0.0 1.0 1.0
#pragma parameter SYS_YC_NOTCH_BYPASS "Bypass Y notch filter" 0.0 0.0 1.0 1.0
#pragma parameter SYS_YC_BANDPASS_BYPASS "Bypass Y/C bandpass filtering" 0.0 0.0 1.0 1.0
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
    float SYS_YC_FILTER_TYPE;
    float SYS_BANDWIDTH_Y;
    float SYS_BANDWIDTH_C;
    float SYS_YC_TRAP;
    float SYS_YC_TRAP_WIDTH;
    float SYS_YC_FILTER_TRACKING_E;
    float SYS_YC_TRAP_E;

#ifdef OPTION_DEBUG
    float SYS_YC_FILTER_BYPASS;
    float SYS_YC_NOTCH_BYPASS;
    float SYS_YC_BANDPASS_BYPASS;
#endif
} config;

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
    float SC_FREQ_FRAC11;
    float PIXEL_CLOCK_FRAC6;
    float PIXEL_CLOCK_FRAC11;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float FilterParam;
layout(location = 2) flat out float FilterGain;
layout(location = 3) flat out float ChromaFrequency;
layout(location = 5) flat out float TrapFrequency;
layout(location = 7) flat out float DataLength;
layout(location = 8) flat out float Taps;
layout(location = 9) flat out float ChromaDelay;
layout(location = 10) flat out float StorageWidth;
layout(location = 11) flat out float TextureFits;
layout(location = 12) flat out float TrapFilterParam;
layout(location = 13) flat out float TrapTaps;
layout(location = 14) flat out float CarrierPresent;

const float MAX_TAPS = float(SYS_YC_CHROMA_FILTER_MAX_TAPS);
const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;
const float SYS_YC_TRAP_MIN_WIDTH_MHZ = 0.3;

vec2 sys_yc_filter_carrier_frequencies(
    float carrier_hz, float bandpass_error_percent, float trap_error_percent)
{
    float rounded_carrier_hz = ceil(carrier_hz / 1.0e6) * 1.0e6;
    float max_error_hz = abs(rounded_carrier_hz - carrier_hz);
    float bandpass_error_hz = max_error_hz *
        clamp(bandpass_error_percent, -100.0, 100.0) * 0.01;
    float trap_error_hz = max_error_hz *
        clamp(trap_error_percent, -100.0, 100.0) * 0.01;
    return vec2(carrier_hz + bandpass_error_hz, carrier_hz + trap_error_hz);
}

float sys_yc_trap_prototype_bandwidth(float trap_width_mhz, float bandpass_width_mhz)
{
    return trap_width_mhz <= 0.0
        ? bandpass_width_mhz
        : max(trap_width_mhz, SYS_YC_TRAP_MIN_WIDTH_MHZ);
}

float sys_yc_filter_gaussian_taps(float sigma_seconds, float fs)
{
    float support = gaussian_decay_time(sigma_seconds, FILTER_THRESHOLD_ANALOG) * fs;
    return min(2.0 * ceil(support) + 1.0, MAX_TAPS);
}

float sys_yc_filter_butterworth_taps(float alpha)
{
    return clamp(
        ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(alpha, EPS))),
        1.0, MAX_TAPS);
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);

    float fs = contract_working_sample_rate(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))),
        timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ), (DSP_SD_WORKING_FS / 1.0e6));
    double FrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))),
        timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ), (DSP_SD_WORKING_FS / 1.0e6)), (DSP_SD_WORKING_FS / 1.0e6));
    float FrameHeight = contract_frame_height(
        config.OriginalSize.xy, config.OriginalFPS,
        timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE), timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, config.V_FREQ), timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))), timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ));
    DataLength = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        global.FrameCount, global.FIELD_ODD, FrameWidth, contract_data_length(FrameWidth, FrameHeight)), 1.0);
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, DataLength, StorageWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;
    float carrier_hz = contract_subcarrier_freq_hz(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)));
    CarrierPresent = timingProfileMode < 0 || isnan(carrier_hz) || isinf(carrier_hz) || carrier_hz < 0.0
        ? uintBitsToFloat(0x7fc00000u) : (carrier_hz == 0.0 ? 0.0 : 1.0);
    vec2 carrier_frequencies = sys_yc_filter_carrier_frequencies(
        carrier_hz, config.SYS_YC_FILTER_TRACKING_E, config.SYS_YC_TRAP_E);
    ChromaFrequency = 2.0 * PI * carrier_frequencies.x / max(fs, EPS);
    TrapFrequency = 2.0 * PI * carrier_frequencies.y / max(fs, EPS);

    float bandwidth = 1.0e6 * config.SYS_BANDWIDTH_C;
    float attenuation = SYS_COMPONENT_FILTER_ATTENUATION_DB;
    float sigma_seconds = gaussian_sigma(bandwidth, attenuation);
    float trap_bandwidth = 1.0e6 * sys_yc_trap_prototype_bandwidth(
        config.SYS_YC_TRAP_WIDTH, config.SYS_BANDWIDTH_C);
    float trap_sigma_seconds = gaussian_sigma(trap_bandwidth, attenuation);

    if (config.SYS_YC_FILTER_TYPE < 0.5) {
        FilterParam = sigma_seconds * fs;
        Taps = sys_yc_filter_gaussian_taps(sigma_seconds, fs);
        TrapFilterParam = trap_sigma_seconds * fs;
        TrapTaps = sys_yc_filter_gaussian_taps(trap_sigma_seconds, fs);
    } else {
        float cutoff = butterworth_matched_cutoff(bandwidth, attenuation, sigma_seconds, EPS);
        float K = tan(PI * clamp(cutoff / max(fs, EPS), 0.0, 0.25));
        FilterParam = clamp(butterworth_alpha_from_prewarp(K), 0.0, 1.0 - EPS);
        if (attenuation <= 0.0) {
            FilterParam = 0.0;
        }
        Taps = sys_yc_filter_butterworth_taps(FilterParam);
        float trap_cutoff = butterworth_matched_cutoff(
            trap_bandwidth, attenuation, trap_sigma_seconds, EPS);
        float trap_K = tan(PI * clamp(trap_cutoff / max(fs, EPS), 0.0, 0.25));
        TrapFilterParam = clamp(butterworth_alpha_from_prewarp(trap_K), 0.0, 1.0 - EPS);
        if (attenuation <= 0.0) {
            TrapFilterParam = 0.0;
        }
        TrapTaps = sys_yc_filter_butterworth_taps(TrapFilterParam);
    }

    float gain = 0.0;
    vec2 image = vec2(0.0);
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        float h = config.SYS_YC_FILTER_TYPE < 0.5
            ? gaussian(t, FilterParam)
            : pow(max(FilterParam, EPS), t);
        gain += h;
        vec2 image_tap = h * vec2(cos(2.0 * ChromaFrequency * t), sin(2.0 * ChromaFrequency * t));
        image += image_tap;
    }

    vec2 carrier_response = vec2(gain + image.x, image.y);
    if (config.SYS_YC_FILTER_TYPE < 0.5) {
        FilterGain = gaussian_carrier_bandpass_gain(FilterParam, ChromaFrequency, Taps);
    } else {
        FilterGain = max(length(carrier_response) * 0.5, EPS);
    }
    ChromaDelay = config.SYS_YC_FILTER_TYPE < 0.5
        ? 0.0
        : -atan(carrier_response.y, carrier_response.x) / max(ChromaFrequency, EPS);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float FilterParam;
layout(location = 2) flat in float FilterGain;
layout(location = 3) flat in float ChromaFrequency;
layout(location = 5) flat in float TrapFrequency;
layout(location = 7) flat in float DataLength;
layout(location = 8) flat in float Taps;
layout(location = 9) flat in float ChromaDelay;
layout(location = 10) flat in float StorageWidth;
layout(location = 11) flat in float TextureFits;
layout(location = 12) flat in float TrapFilterParam;
layout(location = 13) flat in float TrapTaps;
layout(location = 14) flat in float CarrierPresent;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    float storage_width = StorageWidth;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (isnan(CarrierPresent) || isinf(CarrierPresent)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (config.SYS_YC_FILTER_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    float index = pixel.y * storage_width + pixel.x;
    if (pixel.x >= storage_width || index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }

    if (CarrierPresent < 0.5) {
        float y = fetch_input_sample(Source, config.SourceSize.xy, index,
            storage_width, ceil(DataLength) - 1.0).r;
        FragColor = vec4(y, 0.0, 0.0, 0.0);
        return;
    }

    float accum = 0.0;
    float luma_band_accum = 0.0;
    float luma_band_gain = 0.0;
    float luma_band_cos_sum = 0.0;
    float luma_band_weight_sum = 0.0;
    float luma_dc_accum = 0.0;
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        float h;
        float sample_index;
        if (config.SYS_YC_FILTER_TYPE < 0.5) {
            h = gaussian(t, FilterParam);
            sample_index = index + t;
        } else {
            h = pow(max(FilterParam, EPS), t);
            sample_index = index - t;
        }

        vec2 sample_yc = fetch_input_sample(Source, config.SourceSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0).rg;
        float chroma = sample_yc.y;
        if (ChromaDelay != 0.0) {
            float chroma_index = sample_index - ChromaDelay;
            float chroma_floor = floor(chroma_index);
            float c0 = fetch_input_sample(Source, config.SourceSize.xy, chroma_floor, storage_width, ceil(DataLength) - 1.0).g;
            float c1 = fetch_input_sample(Source, config.SourceSize.xy, chroma_floor + 1.0, storage_width, ceil(DataLength) - 1.0).g;
            chroma = mix(c0, c1, fract(chroma_index));
        }

        if (config.SYS_YC_FILTER_TYPE < 0.5) {
            accum += gaussian_carrier_kernel(t, FilterParam, ChromaFrequency) * chroma;
        } else {
            accum += h * cos(ChromaFrequency * t) * chroma;
        }

    }

    if (config.SYS_YC_TRAP > 0.5 && TrapFrequency > 0.0) {
        for (int k = 0; k < int(TrapTaps); ++k) {
            float t = config.SYS_YC_FILTER_TYPE < 0.5
                ? float(k) - (TrapTaps - 1.0) / 2.0
                : float(k);
            float h = config.SYS_YC_FILTER_TYPE < 0.5
                ? gaussian(t, TrapFilterParam)
                : pow(max(TrapFilterParam, EPS), t);
            float sample_index = config.SYS_YC_FILTER_TYPE < 0.5
                ? index + t
                : index - t;
            float y = fetch_input_sample(
                Source, config.SourceSize.xy, sample_index,
                storage_width, ceil(DataLength) - 1.0).r;
            float carrier = cos(TrapFrequency * t);
            luma_band_accum += h * carrier * y;
            luma_band_gain += h * carrier * carrier;
            luma_band_cos_sum += h * carrier;
            luma_band_weight_sum += h;
            luma_dc_accum += h * y;
        }
    }

    vec2 original = fetch_input_sample(
        Source, config.SourceSize.xy, index,
        storage_width, ceil(DataLength) - 1.0).rg;
    vec2 yc = vec2(original.x, accum / FilterGain);
#ifdef OPTION_DEBUG
    if (config.SYS_YC_BANDPASS_BYPASS > 0.5) {
        yc.y = original.y;
    }
#endif

    if (
#ifdef OPTION_DEBUG
        config.SYS_YC_NOTCH_BYPASS < 0.5 &&
#endif
        config.SYS_YC_TRAP > 0.5 &&
        TrapFrequency > 0.0) {
        float luma_band = gaussian_dc_orthogonal_notch(
            luma_band_accum,
            luma_dc_accum,
            luma_band_weight_sum,
            luma_band_cos_sum,
            luma_band_gain);
        if (luma_band != 0.0)
            yc.x -= luma_band;
    }

    FragColor = vec4(yc, 0.0, 0.0);
}
