// Filename: noise-dac-render.inc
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

#include "decibel.inc"
#include "dsp.inc"
#include "random.inc"
#include "raster-mapping.inc"
#include "subframe.inc"

#include "diagnostic.inc"

#ifndef NOISE_DAC_RENDER_INC
#define NOISE_DAC_RENDER_INC

struct NoiseDACRenderParameters {
    vec2 source_size;
    vec2 output_size;
    float frame_width;
    float data_length;
    float packed_width;
    float texture_fits;
    vec4 raster_pattern;
    ivec2 raster_exception;
    uint frame_count;
    uint current_subframe;
    uint total_subframes;
    float noise_db;
    float jitter_ui;
    bool bypass;
};

// Interpolate the packed signal at a fractional 1D sample index, clamped to
// the field's inclusive data range.
vec4 sample_signal_linear(sampler2D source, float sample_index, NoiseDACRenderParameters p)
{
    float data_limit = max(p.data_length - 1.0, 0.0);
    float clamped_index = clamp(sample_index, 0.0, data_limit);
    float index0 = floor(clamped_index);
    float frac = clamped_index - index0;

    float packed_width = p.packed_width;
    vec4 s0 = fetch_input_sample(source, p.source_size, index0, packed_width, data_limit);
    vec4 s1 = fetch_input_sample(source, p.source_size, min(index0 + 1.0, data_limit), packed_width, data_limit);
    return mix(s0, s1, frac);
}

// The half-strength TPDF term contributes 1/96 of the line term's variance, so
// this amplitude makes the two together meet jitter_ui, a percentage.
float jitter_amplitude(float jitter_ui)
{
    return max(jitter_ui, 0.0) * 0.01 / sqrt(1.0 + 1.0 / 96.0);
}

// Return the deterministic per-sample part of the jitter, in samples.
float compute_fine_jitter_samples(float sample_index, int output_y_i, uint frame, float jitter_ui)
{
    return 0.5 * jitter_amplitude(jitter_ui)
        * tpdf_blue_noise_1x(vec2(sample_index, float(output_y_i)), frame, 0x3C6EF372u);
}

// Return deterministic jitter in samples for a frame, row and sample index:
// a shift shared by the whole line plus the per-sample part.
float compute_jitter_samples(float sample_index, int output_y_i, uint frame, float jitter_ui)
{
    float line_jitter = gaussian_noise3(
        uvec2(frame ^ 0x6D2B79F5u, uint(output_y_i)),
        frame,
        0x91E10DA5u).x * jitter_amplitude(jitter_ui);
    return line_jitter + compute_fine_jitter_samples(sample_index, output_y_i, frame, jitter_ui);
}

vec4 compute_dac_noise(uvec2 coord, uint frame)
{
    vec2 position = vec2(coord);
    // The 1D high-pass has variance 1/24 for independent uniform inputs.
    return sqrt(24.0) * vec4(
        tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 0u)),
        tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 1u)),
        tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 2u)),
        tpdf_blue_noise_1x(position, frame, hash_u32(0xD3ADB33Fu ^ 3u)));
}

vec4 noise_dac_render(sampler2D source, vec2 tex_coord, NoiseDACRenderParameters p)
{
    vec2 UV = tex_coord * p.output_size;
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);

    float packed_width = p.packed_width;
    if (p.texture_fits < 0.5)
        return diagnostic_rgb(diagnostic_input_alpha(source, UV));
    float sample_index = output_y * packed_width + output_x;
    if (output_x >= packed_width || sample_index >= p.data_length)
        return vec4(0.0);

    vec2 raster = raster_pixel_position(
        p.frame_width, p.raster_pattern, p.raster_exception, sample_index);
    int raster_y_i = int(raster.y);

    if (p.bypass)
        return fetch_input_sample(
            source,
            p.source_size,
            sample_index,
            packed_width,
            p.data_length - 1.0);

    uint frame = temporal_frame_index(
        p.frame_count,
        p.current_subframe,
        p.total_subframes);
    float jitter_samples = compute_jitter_samples(sample_index, raster_y_i, frame, p.jitter_ui);
    float jittered_index = sample_index + jitter_samples;

    vec4 jittered_sample = sample_signal_linear(source, jittered_index, p);

    vec4 noise = compute_dac_noise(uvec2(uint(raster.x), uint(raster_y_i)), frame);
    float noise_sigma = db_to_linear(p.noise_db);

    vec4 color_sync = jittered_sample + noise_sigma * noise;
    return color_sync;
}

// DAC stage for a composite voltage in the red channel. Only the per-sample
// jitter applies: a whole-line shift would rotate the hue against the decoder
// carrier.
vec4 noise_dac_cv_render(sampler2D source, vec2 tex_coord, NoiseDACRenderParameters p)
{
    vec2 UV = tex_coord * p.output_size;
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));

    if (p.texture_fits < 0.5)
        return diagnostic_luma(1.0);
    float sample_index = float(output_y_i) * p.packed_width + float(output_x_i);
    if (float(output_x_i) >= p.packed_width || sample_index >= p.data_length)
        return vec4(0.0);

    if (p.bypass)
        return fetch_input_sample(
            source, p.source_size, sample_index, p.packed_width, p.data_length - 1.0);

    vec2 raster = raster_pixel_position(
        p.frame_width, p.raster_pattern, p.raster_exception, sample_index);
    int raster_y_i = int(raster.y);
    uint frame = temporal_frame_index(
        p.frame_count,
        p.current_subframe,
        p.total_subframes);
    float jittered_index = sample_index
        + compute_fine_jitter_samples(sample_index, raster_y_i, frame, p.jitter_ui);
    float voltage = sample_signal_linear(source, jittered_index, p).r;
    float noise = sqrt(24.0) * tpdf_blue_noise_1x(
        vec2(uvec2(uint(raster.x), uint(raster_y_i))), frame, hash_u32(0xD3ADB33Fu));

    return vec4(voltage + db_to_linear(p.noise_db) * noise, 0.0, 0.0, 1.0);
}

#endif  // NOISE_DAC_RENDER_INC
