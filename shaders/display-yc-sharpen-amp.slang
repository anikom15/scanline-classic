#version 450

// Filename: display-yc-sharpen-amp.slang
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
// YC sharpness enhancement and display amplification
// --------------------------------------------------
// Input and output: luma in R, modulated chroma in G.
//
// Applies two zero-phase Gaussian bandpass filters to luma. Chroma remains
// aligned with the center luma sample. Display gain and bias are applied to
// both components after sharpening.

#pragma name DisplayYCSharpenAmp
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/aba-user-video.inc"
#include "menus/parameters/cfa-service-yc-amp.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/decibel.inc"
#include "include/gaussian.inc"
#include "include/bandpass.inc"
#include "include/filter-taps.inc"
#include "include/dsp.inc"
#include "include/contract-storage.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-display-setup-yc.inc"
#include "include/contract-storage-api.inc"

#pragma parameter DEBUG_SHARPEN_HEADER " —— Debug Sharpen —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SHARPEN_BYPASS "Bypass sharpener" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 DisplaySetupYCSize;

    float USER_SHARPNESS;

    float DISPLAY_GAIN_Y;
    float DISPLAY_GAIN_C;
    float DISPLAY_BIAS_Y;
    float DISPLAY_BIAS_C;

#ifdef OPTION_DEBUG
    float DEBUG_SHARPEN_BYPASS;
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
layout(set = 0, binding = 3) uniform sampler2D DisplaySetupYC;

vec4 apply_display_yc_amp(vec4 sample_value, vec2 component_gain)
{
    sample_value.r = component_gain.x * (sample_value.r + config.DISPLAY_BIAS_Y * 0.01);
    sample_value.g = component_gain.y * (sample_value.g + config.DISPLAY_BIAS_C * 0.01);
    return sample_value;
}

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    vec2 setup_size = config.DisplaySetupYCSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT
        || !cfetch_display_setup_yc_valid(DisplaySetupYC, setup_size)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 timing_header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 timing_layout = timing_header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, timing_header.x, timing_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec3 geometry = cfetch_timing_working_geometry(Timing).xyz;
    float color_lock = cfetch_display_setup_yc_cv_receiver(DisplaySetupYC).z;
    float data_length = geometry.x;
    float storage_width = geometry.y;
    float fs = geometry.z;
    if (texelFetch(Timing, ivec2(0, 0), 0).y < 0.0
        || !(data_length >= 1.0 && data_length < 2147483648.0)
        || !(storage_width > 0.0) || isinf(storage_width)
        || !(fs > EPS) || isinf(fs)
        || isnan(color_lock) || isinf(color_lock)
        || !contract_pixel_texture_fits(config.SourceSize.xy, data_length, storage_width)
        || !contract_pixel_texture_fits(config.OutputSize.xy, data_length, storage_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    float sample_index = pixel.y * storage_width + pixel.x;
    if (pixel.x >= storage_width || sample_index >= data_length) {
        FragColor = vec4(0.0);
        return;
    }
    float data_limit = ceil(data_length) - 1.0;
    vec4 center_sample = fetch_input_sample(Source, config.SourceSize.xy, sample_index, storage_width, data_limit);
    vec2 component_gain = vec2(db_to_linear(config.DISPLAY_GAIN_Y),
        db_to_linear(config.DISPLAY_GAIN_C) * color_lock);

#ifdef OPTION_DEBUG
    if (config.DEBUG_SHARPEN_BYPASS >= 0.5) {
        FragColor = apply_display_yc_amp(center_sample, component_gain);
        return;
    }
#endif  // OPTION_DEBUG

    vec4 sharpness_filters = cfetch_display_setup_yc_sharpen_filters(DisplaySetupYC);
    vec4 sharpness_params = cfetch_display_setup_yc_sharpen_params(DisplaySetupYC);
    if (any(isnan(sharpness_filters)) || any(isinf(sharpness_filters))
        || any(isnan(sharpness_params)) || any(isinf(sharpness_params))
        || !(sharpness_params.x >= 1.0 && sharpness_params.x <= float(SHARPEN_MAX_TAPS))
        || !(sharpness_params.z >= 1.0 && sharpness_params.z <= float(SHARPEN_MAX_TAPS))
        || floor(sharpness_params.x) != sharpness_params.x
        || floor(sharpness_params.z) != sharpness_params.z
        || !(sharpness_params.y > 0.0 && sharpness_params.w > 0.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float sharpness = config.USER_SHARPNESS / 100.0;
    float luma = center_sample.r;
    float emphasis_center_hz = sharpness_filters.x;
    float emphasis_sigma = sharpness_filters.y;
    float emphasis2_center_hz = sharpness_filters.z;
    float emphasis2_sigma = sharpness_filters.w;

    // Zero-phase bandpass: cosine modulation baked into kernel weights.
    float emphasis_phase_step = 2.0 * PI * emphasis_center_hz / fs;
    float emphasis2_phase_step = 2.0 * PI * emphasis2_center_hz / fs;
    int n_taps1 = int(sharpness_params.x);
    float gain1 = sharpness_params.y;
    int center1 = (n_taps1 - 1) / 2;
    int n_taps2 = int(sharpness_params.z);
    float gain2 = sharpness_params.w;
    int center2 = (n_taps2 - 1) / 2;
    float band_luma = 0.0;
    float band2_luma = 0.0;

    // Sample each horizontal tap once and reuse it for both bandpass accumulators.
    int max_center = max(center1, center2);
    for (int n = -max_center; n <= max_center; ++n) {
        float tap_offset = float(n);
        float sample_luma = (n == 0) ? center_sample.r : fetch_input_sample(
            Source, config.SourceSize.xy, sample_index + tap_offset, storage_width, data_limit).r;
        if (abs(n) <= center1)
            band_luma += gaussian_carrier_kernel(tap_offset, emphasis_sigma, emphasis_phase_step) * sample_luma;
        if (abs(n) <= center2)
            band2_luma += gaussian_carrier_kernel(tap_offset, emphasis2_sigma, emphasis2_phase_step) * sample_luma;
    }
    band_luma /= gain1;
    band2_luma /= gain2;

    // Piecewise-linear dB targets (final response at center frequencies).
    float s = clamp(sharpness, 0.0, 1.0);
    float t_low = clamp(s / 0.5, 0.0, 1.0);
    float t_high = clamp((s - 0.5) / 0.5, 0.0, 1.0);
    float dB_primary = (s < 0.5) ? mix(-6.0, 3.0, t_low) : mix(3.0, 8.0, t_high);
    float dB_secondary = (s < 0.5) ? mix(-2.0, 3.0, t_low) : mix(3.0, 5.0, t_high);
    float bp_primary_gain = db_to_linear(dB_primary) - 1.0;
    float bp_secondary_gain = db_to_linear(dB_secondary) - 1.0;
    luma += bp_primary_gain * band_luma;
    luma += bp_secondary_gain * band2_luma;
    FragColor = apply_display_yc_amp(vec4(luma, center_sample.gba), component_gain);
}
