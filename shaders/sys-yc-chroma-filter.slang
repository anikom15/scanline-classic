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

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/fbc-sys-encode-bandpass.inc"

#include "include/common.inc"
#include "include/gaussian.inc"
#include "include/bandpass.inc"
#include "include/filter-taps.inc"
#include "include/dsp.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-yc-filter-setup.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"

#pragma parameter DEBUG_SYS_YC_FILTER_HEADER " —— Debug Sys YC Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_FILTER_BYPASS "Bypass system YC filter" 0.0 0.0 1.0 1.0
#pragma parameter SYS_YC_NOTCH_BYPASS "Bypass Y notch filter" 0.0 0.0 1.0 1.0
#pragma parameter SYS_YC_BANDPASS_BYPASS "Bypass Y/C bandpass filtering" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemYCFilterSetupSize;
    float SYS_YC_TRAP;

#ifdef OPTION_DEBUG
    float SYS_YC_FILTER_BYPASS;
    float SYS_YC_NOTCH_BYPASS;
    float SYS_YC_BANDPASS_BYPASS;
#endif
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D SystemYCFilterSetup;

struct SysYCFilterState
{
    float filter_param;
    float filter_gain;
    float chroma_frequency;
    float trap_frequency;
    float taps;
    float chroma_delay;
    float trap_filter_param;
    float trap_taps;
};

void main()
{
    if (!cfetch_system_yc_filter_setup_valid(
        SystemYCFilterSetup, config.SystemYCFilterSetupSize.xy)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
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
    vec4 working = cfetch_timing_working_geometry(Timing);
    float carrier_hz = cfetch_timing_yc_signal(Timing).z;
    if (!(working.x >= 1.0) || !(working.y > 0.0)
        || !(working.z > 0.0) || isinf(working.z)
        || isnan(carrier_hz) || isinf(carrier_hz) || carrier_hz < 0.0) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float data_length = working.x;
    float storage_width = working.y;
    if (!contract_pixel_texture_fits(config.SourceSize.xy, data_length, storage_width)
        || !contract_pixel_texture_fits(config.OutputSize.xy, data_length, storage_width)) {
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
    if (pixel.x >= storage_width || index >= data_length) {
        FragColor = vec4(0.0);
        return;
    }

    if (carrier_hz == 0.0) {
        float y = fetch_input_sample(Source, config.SourceSize.xy, index,
            storage_width, ceil(data_length) - 1.0).r;
        FragColor = vec4(y, 0.0, 0.0, 0.0);
        return;
    }

    float filter_type = cfetch_system_yc_filter_type(SystemYCFilterSetup);
    vec4 filter_design = cfetch_system_yc_chroma_filter_design(SystemYCFilterSetup);
    vec4 filter_timing = cfetch_system_yc_chroma_filter_timing(SystemYCFilterSetup);
    if (!(filter_type == 0.0 || filter_type == 1.0)
        || any(isnan(filter_design)) || any(isinf(filter_design))
        || any(isnan(filter_timing)) || any(isinf(filter_timing))
        || !(filter_design.y > 0.0)
        || !(filter_design.z > 0.0)
        || !(filter_timing.x >= 1.0
            && filter_timing.x <= float(SYS_YC_CHROMA_FILTER_MAX_TAPS))
        || (config.SYS_YC_TRAP > 0.5
            && !(filter_timing.w >= 1.0
                && filter_timing.w <= float(SYS_YC_CHROMA_FILTER_MAX_TAPS)))) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    SysYCFilterState filter_state;
    filter_state.filter_param = filter_design.x;
    filter_state.filter_gain = filter_design.y;
    filter_state.chroma_frequency = filter_design.z;
    filter_state.trap_frequency = filter_design.w;
    filter_state.taps = filter_timing.x;
    filter_state.chroma_delay = filter_timing.y;
    filter_state.trap_filter_param = filter_timing.z;
    filter_state.trap_taps = filter_timing.w;
    float accum = 0.0;
    float luma_band_accum = 0.0;
    float luma_band_gain = 0.0;
    float luma_band_cos_sum = 0.0;
    float luma_band_weight_sum = 0.0;
    float luma_dc_accum = 0.0;
    for (int k = 0; k < int(filter_state.taps); ++k) {
        float t = filter_type < 0.5
            ? float(k) - (filter_state.taps - 1.0) / 2.0 : float(k);
        float h;
        float sample_index;
        if (filter_type < 0.5) {
            h = gaussian(t, filter_state.filter_param);
            sample_index = index + t;
        } else {
            h = pow(max(filter_state.filter_param, EPS), t);
            sample_index = index - t;
        }

        vec2 sample_yc = fetch_input_sample(Source, config.SourceSize.xy,
            sample_index, storage_width, ceil(data_length) - 1.0).rg;
        float chroma = sample_yc.y;
        if (filter_state.chroma_delay != 0.0) {
            float chroma_index = sample_index - filter_state.chroma_delay;
            float chroma_floor = floor(chroma_index);
            float c0 = fetch_input_sample(Source, config.SourceSize.xy,
                chroma_floor, storage_width, ceil(data_length) - 1.0).g;
            float c1 = fetch_input_sample(Source, config.SourceSize.xy,
                chroma_floor + 1.0, storage_width, ceil(data_length) - 1.0).g;
            chroma = mix(c0, c1, fract(chroma_index));
        }

        if (filter_type < 0.5) {
            accum += gaussian_carrier_kernel(
                t, filter_state.filter_param, filter_state.chroma_frequency) * chroma;
        } else {
            accum += h * cos(filter_state.chroma_frequency * t) * chroma;
        }

    }

    if (config.SYS_YC_TRAP > 0.5 && filter_state.trap_frequency > 0.0) {
        for (int k = 0; k < int(filter_state.trap_taps); ++k) {
            float t = filter_type < 0.5
                ? float(k) - (filter_state.trap_taps - 1.0) / 2.0
                : float(k);
            float h = filter_type < 0.5
                ? gaussian(t, filter_state.trap_filter_param)
                : pow(max(filter_state.trap_filter_param, EPS), t);
            float sample_index = filter_type < 0.5
                ? index + t
                : index - t;
            float y = fetch_input_sample(
                Source, config.SourceSize.xy, sample_index,
                storage_width, ceil(data_length) - 1.0).r;
            float carrier = cos(filter_state.trap_frequency * t);
            luma_band_accum += h * carrier * y;
            luma_band_gain += h * carrier * carrier;
            luma_band_cos_sum += h * carrier;
            luma_band_weight_sum += h;
            luma_dc_accum += h * y;
        }
    }

    vec2 original = fetch_input_sample(
        Source, config.SourceSize.xy, index,
        storage_width, ceil(data_length) - 1.0).rg;
    vec2 yc = vec2(original.x, accum / filter_state.filter_gain);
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
        filter_state.trap_frequency > 0.0) {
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
