#version 450

// Filename: sys-yc-luma-filter.slang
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
// System Y/C luma lowpass for the packed DSP sample stream.
// Input and output: luma in R, modulated chroma in G.

#pragma name SysYCLumaFilter
#pragma format R16G16_SFLOAT

#include "common.inc"
#include "lowpass.inc"
#include "filter-taps.inc"
#include "contract.inc"
#include "dsp.inc"

#include "menus/parameters/sys-component.inc"
#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-encode.inc"
#include "menus/parameters/sys-timing.inc"


#include "timing-profiles.inc"
#define TIMING_PROFILE_MODE timingProfileMode

#ifdef OPTION_DEBUG
#pragma parameter DEBUG_SYS_YC_LUMA_FILTER_HEADER " —— Debug Sys YC Luma Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_FILTER_BYPASS "Bypass system YC filter" 0.0 0.0 1.0 1.0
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
    float SVIDEO;

#ifdef OPTION_DEBUG
    float SYS_YC_FILTER_BYPASS;
#endif
} config;

#define SVIDEO config.SVIDEO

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

#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float FilterParam;
layout(location = 2) flat out float FilterGain;
layout(location = 3) flat out float LumaDelay;
layout(location = 5) flat out float DataLength;
layout(location = 6) flat out float Taps;
layout(location = 7) flat out float StorageWidth;
layout(location = 8) flat out float TextureFits;

const float MAX_TAPS = float(SYS_YC_LUMA_FILTER_MAX_TAPS);
const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);

    float fs = contract_working_sample_rate(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))),
        timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ), DSP_WORKING_FS);
    double FrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS, timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))),
        timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ), DSP_WORKING_FS), DSP_WORKING_FS);
    float FrameHeight = contract_frame_height(
        config.OriginalSize.xy, config.OriginalFPS,
        timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE), timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, config.V_FREQ), timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625), timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11)),
        timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE), timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11))), timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE), timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ));
    DataLength = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        global.FrameCount, global.FIELD_ODD, FrameWidth, contract_data_length(FrameWidth, FrameHeight)), 1.0);
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, DataLength, StorageWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;

    float bandwidth = 1.0e6 * config.SYS_BANDWIDTH_Y;
    float attenuation = SYS_COMPONENT_FILTER_ATTENUATION_DB;
    float sigma_seconds = gaussian_sigma(bandwidth, attenuation);
    if (config.SYS_YC_FILTER_TYPE < 0.5) {
        FilterParam = sigma_seconds * fs;
        float support = gaussian_decay_time(sigma_seconds, FILTER_THRESHOLD_ANALOG) * fs;
        Taps = min(2.0 * ceil(support) + 1.0, MAX_TAPS);
    } else {
        float cutoff = butterworth_matched_cutoff(bandwidth, attenuation, sigma_seconds, EPS);
        float K = tan(PI * clamp(cutoff / max(fs, EPS), 0.0, 0.25));
        FilterParam = clamp(butterworth_alpha_from_prewarp(K), 0.0, 1.0 - EPS);
        Taps = clamp(ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(FilterParam, EPS))), 1.0, MAX_TAPS);
    }

    float gain = 0.0;
    float moment = 0.0;
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        float h = config.SYS_YC_FILTER_TYPE < 0.5
            ? gaussian(t, FilterParam)
            : pow(max(FilterParam, EPS), t);
        gain += h;
        moment += t * h;
    }
    FilterGain = max(gain, EPS);
    LumaDelay = config.SYS_YC_FILTER_TYPE < 0.5 ? 0.0 : moment / FilterGain;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float FilterParam;
layout(location = 2) flat in float FilterGain;
layout(location = 3) flat in float LumaDelay;
layout(location = 5) flat in float DataLength;
layout(location = 6) flat in float Taps;
layout(location = 7) flat in float StorageWidth;
layout(location = 8) flat in float TextureFits;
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

    float accum = 0.0;
    for (int k = 0; k < int(Taps); ++k) {
        float t = config.SYS_YC_FILTER_TYPE < 0.5 ? float(k) - (Taps - 1.0) / 2.0 : float(k);
        float h = config.SYS_YC_FILTER_TYPE < 0.5
            ? gaussian(t, FilterParam)
            : pow(max(FilterParam, EPS), t);
        float sample_index = config.SYS_YC_FILTER_TYPE < 0.5
            ? index + t
            : index + LumaDelay - t;
        float y;
        if (config.SYS_YC_FILTER_TYPE < 0.5 || fract(sample_index) == 0.0) {
            y = fetch_input_sample(
                Source, config.SourceSize.xy, sample_index,
                storage_width, ceil(DataLength) - 1.0).r;
        } else {
            float sample_floor = floor(sample_index);
            float y0 = fetch_input_sample(
                Source, config.SourceSize.xy, sample_floor,
                storage_width, ceil(DataLength) - 1.0).r;
            float y1 = fetch_input_sample(
                Source, config.SourceSize.xy, sample_floor + 1.0,
                storage_width, ceil(DataLength) - 1.0).r;
            y = mix(y0, y1, fract(sample_index));
        }
        accum += h * y;
    }

    vec2 original = fetch_input_sample(
        Source, config.SourceSize.xy, index,
        storage_width, ceil(DataLength) - 1.0).rg;
    vec2 yc = vec2(accum / FilterGain, original.y);
    vec2 cv = vec2(yc.r + yc.g, 0.0);
    yc = mix(cv, yc, SVIDEO);
    FragColor = vec4(yc, 0.0, 0.0);
}
