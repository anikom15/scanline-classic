#version 450

// Filename: sys-ybr.slang
//
// Copyright (C) 2025-2026 W. M. Martinez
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
// System-level component amplifier and filter
// -------------------------------------------
// Input: Real RGB voltage with optional sync in alpha
// Output: Real YBR (Y, B-Y, R-Y) voltage with sync on luma
//
// Encodes RGB into unscaled YBR (Y, B-Y, R-Y) and filters each component.

#pragma name SysComponent
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/fbb-sys-encode-filter.inc"

#include "include/common.inc"
#include "include/filter-taps.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-component-setup.inc"

#pragma parameter DEBUG_SYS_COMPONENT_HEADER " —— Debug Sys Component —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_COMPONENT_BYPASS "Bypass system component stage" 0.0 0.0 1.0 1.0
#pragma parameter SYS_COMPONENT_FILTER_BYPASS "Bypass system component filter" 0.0 0.0 1.0 1.0
layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemComponentSetupSize;
#ifdef OPTION_DEBUG
    float SYS_COMPONENT_BYPASS;
    float SYS_COMPONENT_FILTER_BYPASS;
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
layout(set = 0, binding = 3) uniform sampler2D SystemComponentSetup;

void main()
{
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
    if (!cfetch_system_component_setup_valid(
            SystemComponentSetup, config.SystemComponentSetupSize.xy)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 working = cfetch_timing_working_geometry(Timing);
    if (!(working.x >= 1.0) || !(working.y > 0.0)
        || !(working.z > 0.0) || isinf(working.z)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float storage_width = working.y;
    float data_length = working.x;
    float texture_fits = contract_pixel_texture_fits(
        config.SourceSize.xy, data_length, storage_width)
        && contract_pixel_texture_fits(config.OutputSize.xy, data_length, storage_width) ? 1.0 : 0.0;
    if (texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 UV = vTexCoord * config.OutputSize.xy;
    float output_x = floor(UV.x);
    float output_y = floor(UV.y);
    float output_index = output_y * storage_width + output_x;
    if (output_x >= storage_width || output_index >= data_length) {
        FragColor = vec4(0.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (config.SYS_COMPONENT_BYPASS >= 1.0) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif  // OPTION_DEBUG

    vec4 filter_design = cfetch_system_component_filter_design(SystemComponentSetup);
    float taps = filter_design.w;
    vec3 kernel_gain = cfetch_system_component_filter_gain(SystemComponentSetup);
    float filter_type = cfetch_system_component_filter_type(SystemComponentSetup);
#ifdef OPTION_DEBUG
    if (config.SYS_COMPONENT_FILTER_BYPASS >= 1.0) {
        vec4 source_sample = texture(Source, vTexCoord);
        vec3 ybr = rgb_to_luma_chroma(source_sample.rgb);
        ybr.r += source_sample.a;
        FragColor = vec4(ybr, 0.0);
        return;
    }
#endif  // OPTION_DEBUG

    if (!(taps >= 0.0 && taps <= float(SYS_COMPONENT_MAX_TAPS))
        || taps > config.SystemComponentSetupSize.x - float(CFETCH_SYSTEM_COMPONENT_SETUP_TAP_START)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec3 normalization = cfetch_system_component_filter_normalization(SystemComponentSetup);
    int n_taps = int(taps);
    vec3 outybr = vec3(0.0);

    if (filter_type < 0.5) {
        vec3 accum = vec3(0.0);
        int center = (n_taps - 1) / 2;

        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = k - center;
            float dt = float(tap_offset);
            vec3 coeff = cfetch_system_component_filter_tap(SystemComponentSetup, k);
            vec4 rgbs = fetch_input_sample(Source, config.SourceSize.xy, output_index + dt, storage_width, ceil(data_length) - 1.0);

            vec3 ybr = rgb_to_luma_chroma(rgbs.rgb);
            ybr.r += rgbs.a;

            accum += coeff * ybr;
        }
        outybr = accum / normalization;
    } else {
        vec3 accum = vec3(0.0);
        ivec3 centroid_offset = ivec3(int(kernel_gain.x + 0.5), int(kernel_gain.y + 0.5), int(kernel_gain.z + 0.5));
        ivec3 output_indices = ivec3(int(output_index + 0.5), int(output_index + 0.5), int(output_index + 0.5));

        output_indices -= centroid_offset - (n_taps - 1) / 2;
        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = n_taps - 1 - k;
            float dt = float(tap_offset);
            vec3 coeff = cfetch_system_component_filter_tap(SystemComponentSetup, k);
            vec4 rgbs = vec4(
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.x) - dt, storage_width, ceil(data_length) - 1.0).r,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.y) - dt, storage_width, ceil(data_length) - 1.0).g,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.z) - dt, storage_width, ceil(data_length) - 1.0).b,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.x) - dt, storage_width, ceil(data_length) - 1.0).a
                );

            vec3 ybr = rgb_to_luma_chroma(rgbs.rgb);
            ybr.r += rgbs.a;

            accum += coeff * ybr;
        }
        outybr = accum / normalization;
    }
    FragColor = vec4(outybr, 0.0);
}
