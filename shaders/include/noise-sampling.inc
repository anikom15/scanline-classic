// Filename: noise-sampling.inc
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
#include "random.inc"

#ifndef NOISE_SAMPLING_INC
#define NOISE_SAMPLING_INC

const uint NOISE_STREAM_IQ = 0x243F6A88u;
const uint NOISE_STREAM_PIXEL = 0x85A308D3u;
const uint NOISE_STREAM_DSP = 0x13198A2Eu;

// RetroArch subframes are one-based; older hosts may leave both uniforms zero.
uint noise_frame_tick(uint frame_count, uint current_subframe, uint total_subframes)
{
    uint total = max(total_subframes, 1u);
    uint subframe = clamp(current_subframe, 1u, total) - 1u;
    return frame_count * total + subframe;
}

// sampling selects fixed, uniform, or shorter-span-biased modes; stream
// separates signal domains. Returns a span in [2^(lod_i-1) + 1, 2^lod_i]
// for stochastic modes, or 2^lod_i when disabled or lod_i is zero.
int stochastic_delta_v_span(
    int sample_index, int lod_i, float sampling, uint frame_count,
    uint current_subframe, uint total_subframes, uint stream
)
{
    int span = 1 << lod_i;
    if (sampling < 0.5 || lod_i == 0)
        return span;

    uint tick = noise_frame_tick(frame_count, current_subframe, total_subframes);
    uint seed = hash_u32(uint(sample_index) ^ hash_u32(uint(lod_i) ^ 0xA511E9B3u) ^
        hash_u32(hash_u32(tick ^ 0x6D2B79F5u) ^ stream));
    float u = float(hash_u32(seed) >> 8) * (1.0 / 16777216.0);
    if (sampling > 1.5) {
        float v = float(hash_u32(seed ^ 0x63D83595u) >> 8) * (1.0 / 16777216.0);
        u = min(u, v);
    }
    int half_span = span >> 1;
    return half_span + 1 + min(int(u * float(half_span)), half_span - 1);
}

// Return the exact mean span for the selected discrete distribution.
float trace_mean_delta_v_span(int lod_i, float sampling)
{
    float span = float(1 << lod_i);
    if (sampling < 0.5 || lod_i == 0)
        return span;

    float half_span = span * 0.5;
    if (sampling < 1.5)
        return (3.0 * half_span + 1.0) * 0.5;

    return half_span + 1.0 +
        ((half_span - 1.0) * (2.0 * half_span - 1.0)) / (6.0 * half_span);
}

// Random polarity keeps the rectified IQ envelope from introducing a DC offset.
float txrx_noise_polarity(int sample_index, uint frame_count, uint current_subframe, uint total_subframes)
{
    uint tick = noise_frame_tick(frame_count, current_subframe, total_subframes);
    uint seed = hash_u32(uint(sample_index) ^ hash_u32(tick ^ 0xD3ADB33Fu));
    return (seed & 1u) == 0u ? -1.0 : 1.0;
}

// Fetch one packed signal sample, clamping look-behind to the field start.
vec4 sample_noise_input(
    sampler2D source, vec2 source_size, int sample_index,
    float storage_width, float data_length
)
{
    int clamped_index = max(sample_index, 0);
    return fetch_input_sample(
        source, source_size, float(clamped_index),
        storage_width, ceil(data_length) - 1.0
    );
}

// Interpolate causal differences on a span grid anchored to the raster line.
vec4 sample_noise_delta_v_level(
    sampler2D source, vec2 source_size, float storage_width,
    float data_length, int sample_index, int lod_i, int line_start, float sampling,
    uint frame_count, uint current_subframe, uint total_subframes, uint stream
)
{
    int span = stochastic_delta_v_span(sample_index, lod_i, sampling,
        frame_count, current_subframe, total_subframes, stream);
    int offset = (sample_index - line_start) % span;
    int anchor = sample_index - offset;
    vec4 anchor_signal = sample_noise_input(source, source_size, anchor, storage_width, data_length);
    vec4 previous = sample_noise_input(source, source_size, anchor - span, storage_width, data_length);
    vec4 earlier = sample_noise_input(source, source_size, anchor - 2 * span, storage_width, data_length);
    return mix(previous - earlier, anchor_signal - previous, float(offset) / float(span));
}

#endif  // NOISE_SAMPLING_INC
