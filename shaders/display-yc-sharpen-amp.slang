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
// Input and output: demodulated, clamped YBR. Luma is in R, B-Y in G and
// R-Y in B; alpha passes through unchanged.
//
// Applies two zero-phase Gaussian bandpass filters to luma. Chroma remains
// aligned with the center luma sample. Display gain and bias are applied to
// all three components after sharpening, with separate B-Y and R-Y controls.

#pragma name DisplayYCSharpenAmp
#pragma format R16G16B16A16_SFLOAT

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

// Debug section header in the parameter menu.
#pragma parameter DEBUG_SHARPEN_HEADER " —— Debug Sharpen —— " 0.0 0.0 0.0 0.0
// Debug bypass: 1 skips sharpening and applies only drive and bias.
#pragma parameter DEBUG_SHARPEN_BYPASS "Bypass sharpener" 0.0 0.0 1.0 1.0

// Push constants: setup sizes, sharpness (%), per-component drive (dB),
// per-component bias (IRE), and the debug bypass when enabled.
layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 DisplaySetupYCSize;

    float USER_SHARPNESS;

    float DISPLAY_GAIN_Y;
    float DISPLAY_GAIN_BY;
    float DISPLAY_GAIN_RY;
    float DISPLAY_BIAS_Y;
    float DISPLAY_BIAS_BY;
    float DISPLAY_BIAS_RY;

#ifdef OPTION_DEBUG
    float DEBUG_SHARPEN_BYPASS;
#endif
} config;

// Uniform block: model-view-projection matrix for the vertex stage.
layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;


#pragma stage vertex
// Vertex position from the quad geometry.
layout(location = 0) in vec4 Position;
// Texture coordinate from the quad geometry.
layout(location = 1) in vec2 TexCoord;
// Texture coordinate passed to the fragment stage.
layout(location = 0) out vec2 vTexCoord;
// Linear drive for (Y, B-Y, R-Y), flat across the primitive.
layout(location = 1) flat out vec3 vComponentGain;
// Linear sharpening gains for the two bandpass filters, minus one.
layout(location = 2) flat out vec2 vBandGain;

// Vertex stage: transforms the quad and computes the per-component gains.
void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vComponentGain = vec3(db_to_linear(config.DISPLAY_GAIN_Y),
        db_to_linear(config.DISPLAY_GAIN_BY), db_to_linear(config.DISPLAY_GAIN_RY));

    // Piecewise-linear dB targets (final response at center frequencies).
    float s = clamp(config.USER_SHARPNESS / 100.0, 0.0, 1.0);
    float t_low = clamp(s / 0.5, 0.0, 1.0);
    float t_high = clamp((s - 0.5) / 0.5, 0.0, 1.0);
    float dB_primary = (s < 0.5) ? mix(-6.0, 3.0, t_low) : mix(3.0, 8.0, t_high);
    float dB_secondary = (s < 0.5) ? mix(-2.0, 3.0, t_low) : mix(3.0, 5.0, t_high);
    vBandGain = vec2(db_to_linear(dB_primary), db_to_linear(dB_secondary)) - 1.0;
}

#pragma stage fragment
// Texture coordinate from the vertex stage.
layout(location = 0) in vec2 vTexCoord;
// Linear drive for (Y, B-Y, R-Y) from the vertex stage.
layout(location = 1) flat in vec3 vComponentGain;
// Linear sharpening gains from the vertex stage.
layout(location = 2) flat in vec2 vBandGain;
// Output: sharpened, amplified YBR; alpha is the input alpha.
layout(location = 0) out vec4 FragColor;
// Input: demodulated, clamped YBR (Y in R, B-Y in G, R-Y in B).
layout(set = 0, binding = 1) uniform sampler2D Source;
// Timing profile texture, read for the sampling geometry.
layout(set = 0, binding = 2) uniform sampler2D Timing;
// Display setup texture: receiver color lock and sharpening filter taps.
layout(set = 0, binding = 3) uniform sampler2D DisplaySetupYC;

// Applies per-component drive and bias to YBR; alpha is unchanged.
//
// Parameters:
//   - `ybr`: input Y, B-Y, R-Y and alpha
//   - `gain`: linear drive for Y, B-Y and R-Y
//
// Returns: amplified YBR with the input alpha
vec4 apply_display_yc_amp(vec4 ybr, vec3 gain)
{
    vec3 bias = vec3(config.DISPLAY_BIAS_Y, config.DISPLAY_BIAS_BY, config.DISPLAY_BIAS_RY);
    ybr.rgb = gain * (ybr.rgb + bias * 0.01);
    return ybr;
}

// Fragment stage: sharpens luma and applies drive and bias to YBR.
void main()
{
    vec2 timing_size = config.TimingSize.xy;
    vec2 setup_size = config.DisplaySetupYCSize.xy;
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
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
    // An unlocked signal has no chroma and no chroma bias.
    vec3 component_gain = vComponentGain * vec3(1.0, color_lock, color_lock);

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
    float luma = center_sample.r;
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
        vec2 weights = cfetch_display_setup_yc_sharpen_tap(DisplaySetupYC, abs(n));
        if (abs(n) <= center1)
            band_luma += weights.x * sample_luma;
        if (abs(n) <= center2)
            band2_luma += weights.y * sample_luma;
    }
    band_luma /= gain1;
    band2_luma /= gain2;

    luma += vBandGain.x * band_luma;
    luma += vBandGain.y * band2_luma;
    FragColor = apply_display_yc_amp(vec4(luma, center_sample.gba), component_gain);
}
