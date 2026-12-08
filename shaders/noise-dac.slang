#version 450

// Filename: noise-dac.slang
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
// DAC-stage RGB and sync noise injection in the pixel-clock domain
// ------------------------------------------------------
// Input: RGB and sync voltages
// Output: RGB and sync voltages
//
// Covered effects:
//  - broadband AWGN
//  - sample jitter / phase noise

#pragma name NoiseDAC
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/decibel.inc"
#include "include/random.inc"
#include "include/dsp.inc"
#include "include/subframe.inc"

#include "menus/parameters/noise-dac.inc"
#pragma include_optional "../config/options.cfg"
#include "include/contract.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"


#include "include/timing-profiles.inc"
#include "include/raster-mapping.inc"
#define TIMING_PROFILE_MODE timingProfileMode

#pragma parameter DEBUG_DAC_NOISE_HEADER " —— Debug DAC Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter DAC_NOISE_BYPASS "Bypass DAC noise" 0.0 0.0 1.0 1.0
#pragma parameter DAC_NOISE_BLUE "DAC noise (Gaussian, blue)" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float DAC_NOISE_AWGN_DB;
    float DAC_NOISE_JITTER_UI;
    float FIELD_ODD;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
#ifdef OPTION_DEBUG
    float DAC_NOISE_BYPASS;
    float DAC_NOISE_BLUE;
#endif
} config;

#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD, 59.94)
#define CURRENT_SUBFRAME config.CurrentSubFrame
#define TOTAL_SUBFRAMES config.TotalSubFrames

#define DAC_NOISE_AWGN_DB config.DAC_NOISE_AWGN_DB
#define DAC_NOISE_JITTER_UI config.DAC_NOISE_JITTER_UI

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;

} global;

#ifdef OPTION_DEBUG
#define DAC_NOISE_BYPASS config.DAC_NOISE_BYPASS
#endif  // OPTION_DEBUG

struct NoiseDACState {
    float frame_width;
    float frame_height;
    float data_length;
    float packed_width;
    float texture_fits;
};

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out NoiseDACState vNoiseState;
layout(location = 6) flat out vec4 vRasterPattern;
layout(location = 7) flat out ivec2 vRasterExceptions;

// Derive field dimensions and packed storage for the selected timing profile;
// texture_fits indicates whether both source and output have sufficient space.
NoiseDACState compute_noise_state(int timingProfileMode)
{
    NoiseDACState state;

    state.frame_width = contract_frame_width(TIMING_PROFILE_MODE);
    state.frame_height = V_FREQ;
    state.data_length = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, state.frame_width,
        ceil(contract_data_length(state.frame_width, state.frame_height))), 1.0);
    state.packed_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(config.OutputSize.xy, state.data_length, state.packed_width) &&
        contract_pixel_texture_fits(config.SourceSize.xy, state.data_length, state.packed_width) ? 1.0 : 0.0;

    return state;
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        config.FIELD_ODD, vRasterPattern, vRasterExceptions);
    vNoiseState = compute_noise_state(timingProfileMode);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in NoiseDACState vNoiseState;
layout(location = 6) flat in vec4 vRasterPattern;
layout(location = 7) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

// Interpolate the packed signal at a fractional 1D sample index, clamped to
// the field's inclusive data range.
vec4 sample_signal_linear(float sample_index, NoiseDACState state)
{
    float data_limit = max(state.data_length - 1.0, 0.0);
    float clamped_index = clamp(sample_index, 0.0, data_limit);
    float index0 = floor(clamped_index);
    float frac = clamped_index - index0;

    float packed_width = state.packed_width;
    vec4 s0 = fetch_input_sample(Source, config.SourceSize.xy, index0, packed_width, data_limit);
    vec4 s1 = fetch_input_sample(Source, config.SourceSize.xy, min(index0 + 1.0, data_limit), packed_width, data_limit);
    return mix(s0, s1, frac);
}

// Return deterministic jitter in samples for a frame, row and sample index.
// jitter_ui is a percentage; the line and fine noise terms share its variance.
float compute_jitter_samples(float sample_index, int output_y_i, uint frame, float jitter_ui)
{
    // The half-strength TPDF term contributes 1/96 of the line term's variance.
    float jitter_amp = jitter_ui * 0.01 / sqrt(1.0 + 1.0 / 96.0);
    if (jitter_amp <= 0.0)
        return 0.0;

    float line_jitter = gaussian_noise3(
        uvec2(frame ^ 0x6D2B79F5u, uint(output_y_i)),
        frame,
        0x91E10DA5u).x * jitter_amp;
    float fine_jitter = tpdf_blue_noise_1x(vec2(sample_index, float(output_y_i)), frame, 0x3C6EF372u) * jitter_amp;

    return line_jitter + 0.5 * fine_jitter;
}

vec4 compute_dac_noise(uvec2 coord, uint frame)
{
#ifdef OPTION_DEBUG
    if (config.DAC_NOISE_BLUE > 0.5) {
        vec2 position = vec2(coord);
        // The 1D high-pass has variance 1/24 for independent uniform inputs.
        return sqrt(24.0) * vec4(
            tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 0u)),
            tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 1u)),
            tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 2u)),
            tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 3u)));
    }
#endif  // OPTION_DEBUG
    return gaussian_noise4(coord, frame, 0xD3ADB33Fu);
}

void main()
{
    vec2 UV = vTexCoord * config.OutputSize.xy;
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);

    float packed_width = vNoiseState.packed_width;
    if (vNoiseState.texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float sample_index = output_y * packed_width + output_x;
    if (output_x >= packed_width || sample_index >= vNoiseState.data_length) {
        FragColor = vec4(0.0);
        return;
    }

    vec2 raster = raster_position(vRasterPattern, vRasterExceptions, sample_index, vNoiseState.frame_width);
    int raster_y_i = int(raster.y);

#ifdef OPTION_DEBUG
    if (DAC_NOISE_BYPASS > 0.5) {
        FragColor = fetch_input_sample(
            Source,
            config.SourceSize.xy,
            sample_index,
            packed_width,
            vNoiseState.data_length - 1.0);
        return;
    }
#endif  // OPTION_DEBUG

    float awgn_db = DAC_NOISE_AWGN_DB;
    float jitter_ui = DAC_NOISE_JITTER_UI;
    uint frame = temporal_frame_index(
        config.FrameCount,
        CURRENT_SUBFRAME,
        TOTAL_SUBFRAMES);
    float jitter_samples = compute_jitter_samples(sample_index, raster_y_i, frame, jitter_ui);
    float jittered_index = sample_index + jitter_samples;

    vec4 jittered_sample = sample_signal_linear(jittered_index, vNoiseState);

    vec4 awgn_noise = compute_dac_noise(uvec2(uint(raster.x), uint(raster_y_i)), frame);
    float awgn_sigma = db_to_linear(awgn_db);

    vec4 color_sync = jittered_sample + awgn_sigma * awgn_noise;
    FragColor = color_sync;
}
