// Filename: timing-send.inc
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

#include "frameh-state.inc"

#ifndef TIMING_SEND_INC
#define TIMING_SEND_INC

// Version 1009 adds beam's active top placement.
vec4 timing_send_frameh_record(FrameHState state, vec2 sync_dimensions, ivec2 exception, int record)
{
    if (record == 0)
        return vec4(1009.0, float(state.mode), state.width, state.height);
    if (record == 1)
        return vec4(state.interlaced, state.field, state.clocks, state.factor);
    if (record == 2)
        return vec4(state.packed_width, state.data_length, state.texture_fits, state.full_height);
    if (record == 3)
        return state.placement;
    if (record == 4)
        return state.pattern;
    if (record == 5)
        return vec4(vec2(state.exceptions), sync_dimensions);
    return vec4(vec2(exception), 0.0, 0.0);
}

bool timing_send_valid(sampler2D timing, vec2 size)
{
    return size.x == 11.0 && size.y == 1.0
        && texelFetch(timing, ivec2(0, 0), 0).x == 1009.0;
}

// Field and subframe rates followed by their respective validity flags.
vec4 timing_send_field_rates(sampler2D timing)
{
    return texelFetch(timing, ivec2(10, 0), 0);
}

// Four exact 16-bit numeric chunks preserve the binary64 bit pattern in RGBA32F.
vec4 timing_send_encode_double(double value)
{
    uvec2 bits = unpackDouble2x32(value);
    return vec4(float(bits.x & 65535u), float(bits.x >> 16),
        float(bits.y & 65535u), float(bits.y >> 16));
}

double timing_send_decode_double(vec4 chunks)
{
    uvec2 bits = uvec2(uint(chunks.x) | (uint(chunks.y) << 16),
        uint(chunks.z) | (uint(chunks.w) << 16));
    return packDouble2x32(bits);
}

double timing_send_working_width(sampler2D timing)
{
    return timing_send_decode_double(texelFetch(timing, ivec2(8, 0), 0));
}

// Output data length, packed width, and working sample rate.
vec3 timing_send_working_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0).xyz;
}

float timing_send_horizontal_frequency(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0).w;
}

// The caller must first check timing_send_valid.
vec2 timing_send_sync_dimensions(sampler2D timing)
{
    return texelFetch(timing, ivec2(5, 0), 0).zw;
}

// This version carries one exception; callers must reject larger spans.
ivec2 timing_send_raster_exception(sampler2D timing)
{
    return ivec2(texelFetch(timing, ivec2(6, 0), 0).xy);
}

float timing_send_clamp_porch_end(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).z;
}

float timing_send_beam_active_top(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).w;
}

// Phase fraction, pixel rate, subcarrier rate, and profile PAL selection.
vec4 timing_send_yc_signal(sampler2D timing)
{
    return texelFetch(timing, ivec2(7, 0), 0);
}

FrameHState timing_send_read_frameh(sampler2D timing, vec2 size, FrameHState fallback)
{
    FrameHState state = fallback;
    if (!timing_send_valid(timing, size)) {
        state.texture_fits = 0.0;
        return state;
    }
    vec4 header = texelFetch(timing, ivec2(0, 0), 0);
    vec4 geometry = texelFetch(timing, ivec2(1, 0), 0);
    vec4 storage = texelFetch(timing, ivec2(2, 0), 0);
    state.mode = int(header.y);
    state.width = header.z;
    state.height = header.w;
    state.interlaced = geometry.x;
    state.field = geometry.y;
    state.clocks = geometry.z;
    state.factor = geometry.w;
    state.packed_width = storage.x;
    state.data_length = storage.y;
    state.texture_fits = storage.z;
    state.full_height = storage.w;
    state.placement = texelFetch(timing, ivec2(3, 0), 0);
    state.pattern = texelFetch(timing, ivec2(4, 0), 0);
    state.exceptions = ivec2(texelFetch(timing, ivec2(5, 0), 0).xy);
    return state;
}

#endif  // TIMING_SEND_INC
