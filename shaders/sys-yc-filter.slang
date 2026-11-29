#version 450

// Filename: sys-yc-filter.slang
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
// System Y/C filter for the packed DSP sample stream.
// Input and output: luma in R, modulated chroma in G.
// C bandwidth is the baseband prototype bandwidth, i.e. half the bandpass width.
// The sampled sidebands can overlap near DC or Nyquist; kernel support is
// limited by the generated tap cap, including at automatic working rates.

#pragma name SysYCFilter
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
#include "menus/parameters/sys-encode.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/sys-yc-filter.inc"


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
    float SYS_CUTOFF_ATTEN_Y;
    float SYS_CUTOFF_ATTEN_C;
    float SVIDEO;
    float SYS_YC_TRAP;

#ifdef OPTION_DEBUG
    float SYS_YC_FILTER_BYPASS;
    float SYS_YC_NOTCH_BYPASS;
    float SYS_YC_BANDPASS_BYPASS;
#endif
} config;

#define SVIDEO config.SVIDEO

layout(std140, set = 0, binding = 0) uniform UBO
{
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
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
layout(location = 1) flat out vec2 FilterParam;
layout(location = 2) flat out vec2 FilterGain;
layout(location = 3) flat out float ChromaFrequency;
layout(location = 4) flat out float LumaDelay;
layout(location = 7) flat out float DataLength;
layout(location = 8) flat out float Taps;
layout(location = 9) flat out float ChromaDelay;
layout(location = 10) flat out float StorageWidth;
layout(location = 11) flat out float TextureFits;

const float MAX_TAPS = float(SYS_YC_FILTER_MAX_TAPS);

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625);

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
    ChromaFrequency = 2.0 * PI * contract_subcarrier_freq_hz(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11))) / max(fs, EPS);

    vec2 bandwidth = 1.0e6 * vec2(config.SYS_BANDWIDTH_Y, config.SYS_BANDWIDTH_C);
    vec2 attenuation = vec2(config.SYS_CUTOFF_ATTEN_Y, config.SYS_CUTOFF_ATTEN_C);
    vec2 sigma_seconds = vec2(
        gaussian_sigma(bandwidth.x, attenuation.x),
        gaussian_sigma(bandwidth.y, attenuation.y));

    if (config.SYS_YC_FILTER_TYPE < 0.5) {
        FilterParam = sigma_seconds * fs;
        float support = gaussian_decay_time(max(sigma_seconds.x, sigma_seconds.y), FILTER_THRESHOLD_ANALOG) * fs;
        Taps = min(2.0 * ceil(support) + 1.0, MAX_TAPS);
    } else {
        vec2 cutoff = vec2(
            butterworth_matched_cutoff(bandwidth.x, attenuation.x, sigma_seconds.x, EPS),
            butterworth_matched_cutoff(bandwidth.y, attenuation.y, sigma_seconds.y, EPS));
        vec2 K = tan(PI * clamp(cutoff / max(fs, EPS), vec2(0.0), vec2(0.25)));
        FilterParam = clamp(butterworth_alpha_from_prewarp(K), vec2(0.0), vec2(1.0 - EPS));
        if (attenuation.x <= 0.0) {
            FilterParam.x = 0.0;
        }
        if (attenuation.y <= 0.0) {
            FilterParam.y = 0.0;
        }
        float alpha_max = max(FilterParam.x, FilterParam.y);
        Taps = clamp(ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(alpha_max, EPS))), 1.0, MAX_TAPS);
    }

    vec2 gain = vec2(0.0);
    vec2 moment = vec2(0.0);
    vec2 image = vec2(0.0);
    vec2 image_moment = vec2(0.0);
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        vec2 h;
        if (config.SYS_YC_FILTER_TYPE < 0.5) {
            h = vec2(gaussian(t, FilterParam.x), gaussian(t, FilterParam.y));
        } else {
            h = pow(max(FilterParam, vec2(EPS)), vec2(t));
        }
        gain += h;
        moment += t * h;
        vec2 image_tap = h.y * vec2(cos(2.0 * ChromaFrequency * t), sin(2.0 * ChromaFrequency * t));
        image += image_tap;
        image_moment += t * image_tap;
    }

    vec2 carrier_response = vec2(gain.y + image.x, image.y);
    if (config.SYS_YC_FILTER_TYPE < 0.5) {
        FilterGain = vec2(
            max(gain.x, EPS),
            gaussian_carrier_bandpass_gain(FilterParam.y, ChromaFrequency, Taps));
    } else {
        FilterGain = vec2(max(gain.x, EPS), max(length(carrier_response) * 0.5, EPS));
    }
    float chroma_delay = dot(vec2(moment.y + image_moment.x, image_moment.y), carrier_response)
        / max(dot(carrier_response, carrier_response), EPS);
    if (attenuation.y <= 0.0) {
        chroma_delay = 0.0;
    }
    ChromaDelay = config.SYS_YC_FILTER_TYPE < 0.5
        ? 0.0
        : -atan(carrier_response.y, carrier_response.x) / max(ChromaFrequency, EPS);
    LumaDelay = config.SYS_YC_FILTER_TYPE < 0.5 ? 0.0 : chroma_delay - moment.x / max(gain.x, EPS);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in vec2 FilterParam;
layout(location = 2) flat in vec2 FilterGain;
layout(location = 3) flat in float ChromaFrequency;
layout(location = 4) flat in float LumaDelay;
layout(location = 7) flat in float DataLength;
layout(location = 8) flat in float Taps;
layout(location = 9) flat in float ChromaDelay;
layout(location = 10) flat in float StorageWidth;
layout(location = 11) flat in float TextureFits;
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

    vec2 accum = vec2(0.0);
    float luma_band_accum = 0.0;
    float luma_band_gain = 0.0;
    float luma_band_cos_sum = 0.0;
    float luma_band_weight_sum = 0.0;
    float luma_dc_accum = 0.0;
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        vec2 h;
        float sample_index;
        if (config.SYS_YC_FILTER_TYPE < 0.5) {
            h = vec2(gaussian(t, FilterParam.x), gaussian(t, FilterParam.y));
            sample_index = index + t;
        } else {
            h = pow(max(FilterParam, vec2(EPS)), vec2(t));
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
        float y = sample_yc.x;
        if (LumaDelay != 0.0) {
            float y_index = sample_index - LumaDelay;
            float y_floor = floor(y_index);
            float y0 = fetch_input_sample(Source, config.SourceSize.xy, y_floor, storage_width, ceil(DataLength) - 1.0).r;
            float y1 = fetch_input_sample(Source, config.SourceSize.xy, y_floor + 1.0, storage_width, ceil(DataLength) - 1.0).r;
            y = mix(y0, y1, fract(y_index));
        }
        accum.x += h.x * y;
        if (config.SYS_YC_FILTER_TYPE < 0.5) {
            accum.y += gaussian_carrier_kernel(t, FilterParam.y, ChromaFrequency) * chroma;
        } else {
            accum.y += h.y * cos(ChromaFrequency * t) * chroma;
        }

        if (config.SYS_YC_TRAP > 0.5 &&
            config.SYS_CUTOFF_ATTEN_C > 0.0 &&
            ChromaFrequency > 0.0) {
            float carrier = cos(ChromaFrequency * t);
            luma_band_accum += h.y * carrier * y;
            luma_band_gain += h.y * carrier * carrier;
            luma_band_cos_sum += h.y * carrier;
            luma_band_weight_sum += h.y;
            luma_dc_accum += h.y * y;
        }
    }

    vec2 yc = accum / FilterGain;
#ifdef OPTION_DEBUG
    if (config.SYS_YC_BANDPASS_BYPASS > 0.5) {
        vec2 original = fetch_input_sample(
            Source, config.SourceSize.xy, index,
            storage_width, ceil(DataLength) - 1.0).rg;
        yc = original;
    }
#endif

    if (
#ifdef OPTION_DEBUG
        config.SYS_YC_NOTCH_BYPASS < 0.5 &&
#endif
        config.SYS_YC_TRAP > 0.5 &&
        config.SYS_CUTOFF_ATTEN_C > 0.0 &&
        ChromaFrequency > 0.0) {
        float luma_band = gaussian_dc_orthogonal_notch(
            luma_band_accum,
            luma_dc_accum,
            luma_band_weight_sum,
            luma_band_cos_sum,
            luma_band_gain);
        if (luma_band != 0.0)
            yc.x -= luma_band;
    }

    if (config.SYS_CUTOFF_ATTEN_C <= 0.0) {
        yc.y = fetch_input_sample(Source, config.SourceSize.xy, index, storage_width, ceil(DataLength) - 1.0).g;
    }
    vec2 cv = vec2(yc.r + yc.g, 0.0);
    yc = mix(cv, yc, SVIDEO);
    FragColor = vec4(yc, 0.0, 0.0);
}
