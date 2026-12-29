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

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/fba-sys-encode.inc"

#include "include/common.inc"
#include "include/gaussian.inc"
#include "include/filter-taps.inc"
#include "include/dsp.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-yc-filter-setup.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"

#pragma parameter DEBUG_SYS_YC_LUMA_FILTER_HEADER " —— Debug Sys YC Luma Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_YC_FILTER_BYPASS "Bypass system YC filter" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemYCFilterSetupSize;
    float SVIDEO;

#ifdef OPTION_DEBUG
    float SYS_YC_FILTER_BYPASS;
#endif
} config;

#define SVIDEO config.SVIDEO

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
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 working = cfetch_timing_working_geometry(Timing);
    if (!(working.x >= 1.0) || !(working.y > 0.0)
        || !(working.z > 0.0) || isinf(working.z)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float data_length = working.x;
    float storage_width = working.y;
    float filter_type = cfetch_system_yc_filter_type(SystemYCFilterSetup);
    vec4 design = cfetch_system_yc_luma_filter_design(SystemYCFilterSetup);
    if (!(filter_type == 0.0 || filter_type == 1.0)
        || any(isnan(design)) || any(isinf(design))
        || !(design.y >= 1.0 && design.y <= float(SYS_YC_LUMA_FILTER_MAX_TAPS))
        || !(design.z > 0.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (!contract_pixel_texture_fits(config.SourceSize.xy, data_length, storage_width)
        || !contract_pixel_texture_fits(config.OutputSize.xy, data_length, storage_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float taps = design.y;
    if (taps > config.SystemYCFilterSetupSize.x - float(CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float filter_gain = design.z;
    float luma_delay = design.w;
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

    float accum = 0.0;
    for (int k = 0; k < int(taps); ++k) {
        float t = filter_type < 0.5 ? float(k) - (taps - 1.0) / 2.0 : float(k);
        float h = cfetch_system_yc_filter_tap(SystemYCFilterSetup, k).x;
        float sample_index = filter_type < 0.5
            ? index + t
            : index + luma_delay - t;
        float y;
        if (filter_type < 0.5 || fract(sample_index) == 0.0) {
            y = fetch_input_sample(
                Source, config.SourceSize.xy, sample_index,
                storage_width, ceil(data_length) - 1.0).r;
        } else {
            float sample_floor = floor(sample_index);
            float y0 = fetch_input_sample(
                Source, config.SourceSize.xy, sample_floor,
                storage_width, ceil(data_length) - 1.0).r;
            float y1 = fetch_input_sample(
                Source, config.SourceSize.xy, sample_floor + 1.0,
                storage_width, ceil(data_length) - 1.0).r;
            y = mix(y0, y1, fract(sample_index));
        }
        accum += h * y;
    }

    vec2 original = fetch_input_sample(
        Source, config.SourceSize.xy, index,
        storage_width, ceil(data_length) - 1.0).rg;
    vec2 yc = vec2(accum / filter_gain, original.y);
    vec2 cv = vec2(yc.r + yc.g, 0.0);
    yc = mix(cv, yc, SVIDEO);
    FragColor = vec4(yc, 0.0, 0.0);
}
