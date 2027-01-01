// Filename: noise-render.inc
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
#include "noise-frame-data.inc"
#include "noise-trace.inc"
#include "raster-mapping.inc"

#include "diagnostic.inc"

#ifndef NOISE_RENDER_INC
#define NOISE_RENDER_INC

struct NoiseRenderParameters
{
    NoiseFrame frame;
    NoiseTraceSampling trace_state;
    vec2 output_size;
    vec4 raster_pattern;
    ivec2 raster_exception;
    float carrier_present;
    float feedback_db;
    float crosstalk_db;
    float awgn_sigma;
    uint frame_count;
    uint current_subframe;
    uint total_subframes;
    uint stream;
    int sample_count;
    bool pixel_domain;
    bool trace;
    bool iq;
    bool check_carrier;
};

vec4 noise_render_delta(sampler2D source, int index, int lod, int line_start, NoiseRenderParameters p, float sampling)
{
    if (p.trace)
        return sample_trace_delta_v_level(source, index, lod, line_start, sampling, p.trace_state);
    return sample_noise_delta_v_level(source, p.trace_state.source_size, p.frame.storage_width,
        p.frame.data_length, index, lod, line_start, sampling, p.frame_count,
        p.current_subframe, p.total_subframes, p.stream);
}

// A failed noise stage. The stage is shared between RGB and RF pipelines; other encoded
// signals are not distinguished here and take the RGB value.
vec4 noise_render_diagnostic(NoiseRenderParameters p, float alpha)
{
    return p.iq ? diagnostic_rf(alpha) : diagnostic_rgb(alpha);
}

// On failure, sample_signal contains the diagnostic or padding color.
bool noise_render_input(sampler2D source, vec2 tex_coord, NoiseRenderParameters p,
    out vec4 sample_signal, out int sample_index_i)
{
    vec2 uv = tex_coord * p.output_size;
    int output_x_i = int(floor(uv.x));
    int output_y_i = int(floor(uv.y));
    float output_x = float(output_x_i);
    float storage_width = p.frame.storage_width;
    sample_index_i = 0;
    if (p.frame.texture_fits < 0.5) {
        sample_signal = noise_render_diagnostic(p, diagnostic_input_alpha(source, tex_coord * p.output_size));
        return false;
    }
    sample_index_i = output_y_i * int(storage_width) + output_x_i;
    if (output_x >= storage_width || float(sample_index_i) >= p.frame.data_length) {
        sample_signal = vec4(0.0);
        return false;
    }
    float sample_index = float(sample_index_i);
    float input_limit = ceil(p.frame.data_length) - 1.0;
    sample_signal = fetch_input_sample(source, p.trace_state.source_size, sample_index,
        storage_width, input_limit);

    // Carrier presence does not identify the signal format; green may be RGB.
    if (p.check_carrier && (isnan(p.carrier_present) || isinf(p.carrier_present))) {
        sample_signal = noise_render_diagnostic(p, sample_signal.a);
        return false;
    }
    return true;
}

bool noise_render_line_start(int sample_index_i, NoiseRenderParameters p, out int line_start)
{
    line_start = 0;
    if (p.trace && p.trace_state.trace_layout > 1.5 && p.trace_state.fsc > 0.0 &&
        (isnan(p.trace_state.initial_subcarrier_phase_frac) || isinf(p.trace_state.initial_subcarrier_phase_frac)))
        return false;

    vec2 raster;
    if (p.pixel_domain)
        raster = raster_pixel_position(
            p.frame.frame_width, p.raster_pattern, p.raster_exception, float(sample_index_i));
    else if (!raster_working_position(
            p.frame.frame_width, p.raster_pattern, p.raster_exception, float(sample_index_i), raster))
        return false;
    if (isnan(raster.x) || isinf(raster.x))
        return false;
    line_start = sample_index_i - int(raster.x);
    return true;
}

vec4 noise_render_magnitude(sampler2D source, int sample_index_i, int line_start,
    NoiseRenderParameters p, float sampling, float exponent)
{
    vec4 mag_delta = vec4(0.0);
    int max_lod = int(p.frame.max_lod);
    for (int i = 0; i < p.sample_count; ++i) {
        if (i > max_lod)
            break;
        vec4 delta_sample = noise_render_delta(source, sample_index_i, i, line_start, p, sampling);
        if (p.trace)
            mag_delta += abs(delta_sample) / pow(float(i + 1), exponent);
        else
            mag_delta += abs(delta_sample) / float(i + 1);
    }
    return mag_delta;
}

vec4 noise_render_combine(vec4 sample_signal, vec4 mag_delta, NoiseRenderParameters p, float gain,
    int sample_index_i)
{
    vec4 noise_delta = mag_delta;
    float feedback_gain = db_to_linear(p.feedback_db);
    float crosstalk_gain = db_to_linear(p.crosstalk_db);
    if (p.trace)
        return apply_trace_noise(sample_signal, noise_delta, feedback_gain, crosstalk_gain, 1.0);
    vec4 feedback = feedback_gain * noise_delta;
    vec4 crosstalk_drive = vec4(
        dot(noise_delta.gba, vec3(1.0)),
        dot(noise_delta.rba, vec3(1.0)),
        dot(noise_delta.rga, vec3(1.0)),
        dot(noise_delta.rgb, vec3(1.0))
    );
    vec4 crosstalk = crosstalk_gain * crosstalk_drive;
    vec4 out_signal = sample_signal + gain * (feedback + crosstalk);
    uint tick = noise_frame_tick(p.frame_count, p.current_subframe, p.total_subframes);
    out_signal += p.awgn_sigma * gaussian_noise4(uvec2(uint(sample_index_i), 0u), tick,
        p.stream ^ 0xB5297A4Du);
    return out_signal;
}

// Render one packed noise sample. Invalid frame or raster state is shown in magenta.
vec4 noise_render(sampler2D source, vec2 tex_coord, NoiseRenderParameters p)
{
    vec4 sample_signal;
    int sample_index_i;
    if (!noise_render_input(source, tex_coord, p, sample_signal, sample_index_i))
        return sample_signal;
    int line_start;
    if (!noise_render_line_start(sample_index_i, p, line_start))
        return noise_render_diagnostic(p, sample_signal.a);
    float sampling = p.trace ? 0.0 : 2.0;
    vec4 mag_delta = noise_render_magnitude(source, sample_index_i, line_start, p, sampling, 1.0);
    return noise_render_combine(sample_signal, mag_delta, p, 1.0, sample_index_i);
}

#endif  // NOISE_RENDER_INC
