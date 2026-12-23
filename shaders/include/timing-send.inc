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
#include "frame-width-transport.inc"
#include "timing-send-read.inc"

#ifndef TIMING_SEND_INC
#define TIMING_SEND_INC

// Version 1014 uses three floating-point components for the working width.
vec4 timing_send_frameh_record(FrameHState state, vec2 sync_dimensions, ivec2 exception, int record)
{
    if (record == 0)
        return vec4(1014.0, float(state.mode), state.width, state.height);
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

// Encodes a canonical frame width in the existing three-component RGBA32F representation.
//
// Parameters:
//   - `width`: frame width in the supported canonical transport domain
//
// Returns: three packed width components and a zero fourth component
vec4 timing_send_encode_width(P64Width width)
{
    return vec4(p64_width_pack(width), 0.0);
}

// Decodes the three-component RGBA32F representation into a frame width.
//
// Parameters:
//   - `parts`: packed width in xyz; w is ignored
//
// Returns: decoded width in the supported canonical transport domain
P64Width timing_send_decode_width(vec4 parts)
{
    return p64_width_unpack(parts.xyz);
}

// Binary64 compatibility adapter for encoding a frame width.
vec4 timing_send_encode_double(double value)
{
    return timing_send_encode_width(frame_width_from_double(value));
}

// Binary64 compatibility adapter for decoding a frame width.
double timing_send_decode_double(vec4 parts)
{
    return frame_width_to_double(timing_send_decode_width(parts));
}

// Reads the working width from timing texture record 8.
//
// Parameters:
//   - `timing`: timing texture using the unchanged RGBA32F record layout
//
// Returns: decoded working width in the supported canonical transport domain
P64Width timing_send_working_width_p64(sampler2D timing)
{
    return timing_send_decode_width(texelFetch(timing, ivec2(8, 0), 0));
}

// Binary64 compatibility adapter for reading the working width.
double timing_send_working_width(sampler2D timing)
{
    return frame_width_to_double(timing_send_working_width_p64(timing));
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
