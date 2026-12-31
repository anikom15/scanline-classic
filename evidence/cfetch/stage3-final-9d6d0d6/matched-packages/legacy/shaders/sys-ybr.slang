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
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/common.inc"
#include "include/gaussian.inc"
#include "include/lowpass.inc"
#include "include/filter-taps.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/timing-properties.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"
#include "include/timing-selection.inc"

#define TIMING_PROFILE_MODE timingProfileMode

#pragma parameter DEBUG_SYS_COMPONENT_HEADER " —— Debug Sys Component —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_COMPONENT_BYPASS "Bypass system component stage" 0.0 0.0 1.0 1.0
#pragma parameter SYS_COMPONENT_FILTER_BYPASS "Bypass system component filter" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    // Per-component analog bandlimit (MHz/dB).
    float SYS_YC_FILTER_TYPE;
    float SYS_BANDWIDTH_Y;
    float SYS_BANDWIDTH_BR;
    float FIELD_ODD;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
#ifdef OPTION_DEBUG
    float SYS_COMPONENT_BYPASS;
    float SYS_COMPONENT_FILTER_BYPASS;
#endif
} config;

#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD, 59.94)

#define SYS_YC_FILTER_TYPE config.SYS_YC_FILTER_TYPE
#define SYS_BANDWIDTH_Y config.SYS_BANDWIDTH_Y
#define SYS_BANDWIDTH_BR config.SYS_BANDWIDTH_BR
layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;

} global;

#ifdef OPTION_DEBUG
#define SYS_COMPONENT_BYPASS config.SYS_COMPONENT_BYPASS
#define SYS_COMPONENT_FILTER_BYPASS config.SYS_COMPONENT_FILTER_BYPASS
#endif  // OPTION_DEBUG

#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out vec3 sigma;
layout(location = 2) flat out vec3 kernelGain;
layout(location = 5) flat out float DataLength;
layout(location = 6) flat out float Taps;
layout(location = 7) flat out float StorageWidth;
layout(location = 8) flat out float TextureFits;

const float MAX_TAPS = float(SYS_COMPONENT_MAX_TAPS);
const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);

    float fs_current = contract_working_sample_rate(TIMING_PROFILE_MODE, DSP_WORKING_FS);

    float FrameWidth = contract_working_frame_width_f32(TIMING_PROFILE_MODE, DSP_WORKING_FS);
    DataLength = max(contract_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, FrameWidth), 1.0);
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, DataLength, StorageWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;

    // Filter design
    if (SYS_YC_FILTER_TYPE < 0.5) {
        // Normalize the analog Gaussian design into working-sample units before
        // evaluating the discrete kernel on the current DSP sample grid.
        vec3 sigma_seconds = vec3(
            gaussian_sigma(SYS_BANDWIDTH_Y * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(SYS_BANDWIDTH_BR * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(SYS_BANDWIDTH_BR * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB));

        float sigma_max_seconds = max(sigma_seconds.x, max(sigma_seconds.y, sigma_seconds.z));
        float t_support_seconds = gaussian_decay_time(sigma_max_seconds, FILTER_THRESHOLD_ANALOG);

        sigma = sigma_seconds * fs_current;
        Taps = max(1.0, min(2.0 * ceil(t_support_seconds * fs_current) + 1.0, MAX_TAPS));

        kernelGain = gaussian_lowpass_gain(sigma, Taps);
    } else {
        // First-order Butterworth filter
        vec2 gaussian_cutoff_freq = 1e6 * vec2(SYS_BANDWIDTH_Y, SYS_BANDWIDTH_BR);
        vec2 sigma_seconds = vec2(
            gaussian_sigma(gaussian_cutoff_freq.x, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(gaussian_cutoff_freq.y, SYS_COMPONENT_FILTER_ATTENUATION_DB));
        vec2 butterworth_cutoff_freq = vec2(
            butterworth_matched_cutoff(gaussian_cutoff_freq.x, SYS_COMPONENT_FILTER_ATTENUATION_DB, sigma_seconds.x, EPS),
            butterworth_matched_cutoff(gaussian_cutoff_freq.y, SYS_COMPONENT_FILTER_ATTENUATION_DB, sigma_seconds.y, EPS));

        vec2 K = tan(PI * butterworth_cutoff_freq / fs_current);
        vec2 alpha = butterworth_alpha_from_prewarp(K);

        sigma = vec3(alpha.x, alpha.y, alpha.y);
        Taps = min(ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(max(alpha.x, alpha.y), EPS))), MAX_TAPS);

        // Calculate the centroid of the impulse response
        vec2 num = vec2(0.0);
        vec2 denom = vec2(0.0);

        for (int k = 0; k < int(Taps); ++k) {
            vec2 h = (1.0 - alpha) * pow(alpha, vec2(float(k)));
            num += float(k) * h;
            denom += h;
        }

        vec2 centroid_offset = num / vec2(max(denom.x, EPS), max(denom.y, EPS));

        kernelGain = vec3(max(max(centroid_offset.x, centroid_offset.y), centroid_offset.y));
    }
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in vec3 sigma;
layout(location = 2) flat in vec3 kernelGain;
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
    vec2 UV = vTexCoord * config.OutputSize.xy;
    float output_x = floor(UV.x);
    float output_y = floor(UV.y);
    float output_index = output_y * storage_width + output_x;
    if (output_x >= storage_width || output_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (SYS_COMPONENT_BYPASS >= 1.0) {
        FragColor = texture(Source, vTexCoord);
        return;
    }

    if (SYS_COMPONENT_FILTER_BYPASS >= 1.0) {
        vec4 source_sample = texture(Source, vTexCoord);
        vec3 ybr = rgb_to_luma_chroma(source_sample.rgb);
        ybr.r += source_sample.a;
        FragColor = vec4(ybr, 0.0);
        return;
    }
#endif  // OPTION_DEBUG

    int n_taps = int(Taps);
    vec3 outybr = vec3(0.0);

    if (SYS_YC_FILTER_TYPE < 0.5) {
        vec3 accum = vec3(0.0);
        int center = (n_taps - 1) / 2;

        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = k - center;
            float dt = float(tap_offset);
            vec3 coeff = vec3(
                gaussian(dt, sigma.x),
                gaussian(dt, sigma.y),
                gaussian(dt, sigma.z));
            vec4 rgbs = fetch_input_sample(Source, config.SourceSize.xy, output_index + dt, storage_width, ceil(DataLength) - 1.0);

            vec3 ybr = rgb_to_luma_chroma(rgbs.rgb);
            ybr.r += rgbs.a;

            accum += coeff * ybr;
        }
        outybr = accum / kernelGain;
    } else {
        vec3 filter_gain = vec3(0.0);
        vec3 accum = vec3(0.0);
        vec3 alpha = sigma;
        ivec3 centroid_offset = ivec3(int(kernelGain.x + 0.5), int(kernelGain.y + 0.5), int(kernelGain.z + 0.5));
        ivec3 output_indices = ivec3(int(output_index + 0.5), int(output_index + 0.5), int(output_index + 0.5));

        output_indices -= centroid_offset - (n_taps - 1) / 2;
        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = n_taps - 1 - k;
            float dt = float(tap_offset);
            vec3 coeff = (1.0 - alpha) * pow(alpha, vec3(dt));
            vec4 rgbs = vec4(
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.x) - dt, storage_width, ceil(DataLength) - 1.0).r,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.y) - dt, storage_width, ceil(DataLength) - 1.0).g,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.z) - dt, storage_width, ceil(DataLength) - 1.0).b,
                fetch_input_sample(Source, config.SourceSize.xy, float(output_indices.x) - dt, storage_width, ceil(DataLength) - 1.0).a
                );

            vec3 ybr = rgb_to_luma_chroma(rgbs.rgb);
            ybr.r += rgbs.a;

            accum += coeff * ybr;
            filter_gain += coeff;
        }
        outybr = accum / vec3(max(filter_gain.x, EPS), max(filter_gain.y, EPS), max(filter_gain.z, EPS));
    }
    FragColor = vec4(outybr, 0.0);
}
