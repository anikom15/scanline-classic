// Filename: noise-trace.inc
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

#include "common.inc"
#include "dsp.inc"
#include "color.inc"
#include "noise-sampling.inc"

#ifndef NOISE_TRACE_INC
#define NOISE_TRACE_INC

struct NoiseTraceSampling
{
    vec2 source_size;
    float storage_width;
    float data_length;
    float trace_layout;
    float fs;
    float fsc;
    float initial_subcarrier_phase_frac;
};

// Match the distorted quadrature carrier used by the system YC encoder.
float trace_subcarrier(float sample_index, float fsc, float fs, float initial_phase)
{
    if (fsc <= 0.0)
        return 0.0;
    float carrier = cos(2.0 * PI * carrier_phase(sample_index, fsc, fs, initial_phase));
    for (int i = 1; i < 49; ++i) {
        float n = float(2 * i + 1);
        if (n * fsc > fs * 0.5)
            break;
        carrier += cos(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_phase)) / n;
    }
    return carrier;
}

vec3 trace_crosstalk_drive(vec4 mag_delta)
{
    return vec3(
        mag_delta.g + 0.5 * mag_delta.b + mag_delta.a / 3.0,
        mag_delta.r + mag_delta.b + 0.5 * mag_delta.a,
        0.5 * mag_delta.r + mag_delta.g + mag_delta.a
    );
}

vec4 apply_trace_noise(vec4 signal, vec4 mag_delta, float feedback_gain, float crosstalk_gain, float gain)
{
    vec3 noise = feedback_gain * mag_delta.rgb + crosstalk_gain * trace_crosstalk_drive(mag_delta);
    return vec4(signal.rgb + gain * noise, signal.a);
}

vec4 sample_trace_noise_signal(sampler2D source, int sample_index, NoiseTraceSampling state)
{
    int clamped_index = max(sample_index, 0);
    vec4 signal = sample_noise_input(source, state.source_size, clamped_index,
        state.storage_width, state.data_length);
    if (state.trace_layout > 1.5)
        signal.a = trace_subcarrier(float(clamped_index), state.fsc, state.fs, state.initial_subcarrier_phase_frac);
    else if (state.trace_layout > 0.5)
        signal.a = rgb_to_luma_chroma(signal.rgb).r;
    else
        signal.a = 0.0;
    return signal;
}

vec4 sample_trace_noise_signal(sampler2D source, float sample_index, NoiseTraceSampling state)
{
    float data_limit = max(ceil(state.data_length) - 1.0, 0.0);
    float clamped_index = clamp(sample_index, 0.0, data_limit);
    float index0 = floor(clamped_index);
    float index1 = min(index0 + 1.0, data_limit);
    float fraction = clamped_index - index0;
    vec4 signal = mix(
        sample_trace_noise_signal(source, int(index0), state),
        sample_trace_noise_signal(source, int(index1), state),
        fraction);
    if (state.trace_layout > 1.5)
        signal.a = trace_subcarrier(clamped_index, state.fsc, state.fs, state.initial_subcarrier_phase_frac);
    return signal;
}

// Use the mean trace span and a line-anchored causal difference grid.
vec4 sample_trace_delta_v_level(sampler2D source, int sample_index, int lod_i,
    int line_start, float sampling, NoiseTraceSampling state)
{
    float span = trace_mean_delta_v_span(lod_i, sampling);
    float offset = mod(float(sample_index - line_start), span);
    float anchor = float(sample_index) - offset;
    vec4 anchor_signal = sample_trace_noise_signal(source, anchor, state);
    vec4 previous = sample_trace_noise_signal(source, anchor - span, state);
    vec4 earlier = sample_trace_noise_signal(source, anchor - 2 * span, state);
    return mix(previous - earlier, anchor_signal - previous, float(offset) / float(span));
}

#endif  // NOISE_TRACE_INC
