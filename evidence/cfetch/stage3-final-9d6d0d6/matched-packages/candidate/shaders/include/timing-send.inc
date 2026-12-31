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

// DEPRECATED: This compatibility include is superseded by cfetch-timing.inc.
// It remains only for send-aware migration consumers and baseline regressions.
// Do not add new timing_send_* consumers or payload layouts. Remove this include
// and all of its helpers after Stage 3 migration and Stage 4 validation.

#include "frameh-state.inc"
#include "timing-send-read.inc"

#ifndef TIMING_SEND_INC
#define TIMING_SEND_INC

// DEPRECATED: Migrated producers and consumers must use cfetch-timing.inc.
// Version 1016 carries scalar working/output widths and the output rate.
vec4 timing_send_frameh_record(FrameHState state, vec2 sync_dimensions, ivec2 exception, int record)
{
    if (record == 0)
        return vec4(1016.0, float(state.mode), state.width, state.height);
    if (record == 1)
        return vec4(state.interlaced, state.field, state.clocks, state.factor);
    if (record == 2)
        return vec4(state.packed_width, state.data_length, state.texture_fits, state.full_height);
    if (record == 3)
        return state.placement;
    if (record == 4)
        return state.pattern;
    if (record == 5)
        return vec4(float(max(state.exceptions.y, 0)), 11.0, sync_dimensions);
    return vec4(vec2(exception), 0.0, 0.0);
}

// DEPRECATED: Use cfetch_timing_sync_dimensions() for new consumers.
// The caller must first check timing_send_valid.
vec2 timing_send_sync_dimensions(sampler2D timing)
{
    return texelFetch(timing, ivec2(5, 0), 0).zw;
}

// DEPRECATED: Use cfetch_timing_exception() or cfetch_timing_raster_exception()
// for new consumers.
ivec2 timing_send_raster_exception(sampler2D timing)
{
    float version = texelFetch(timing, ivec2(0, 0), 0).x;
    if (version == 1016.0) {
        vec4 exception_header = texelFetch(timing, ivec2(5, 0), 0);
        if (exception_header.x < 1.0)
            return ivec2(0);
        return ivec2(texelFetch(timing, ivec2(int(exception_header.y), 0), 0).xy);
    }
    return ivec2(texelFetch(timing, ivec2(6, 0), 0).xy);
}

// DEPRECATED: Use cfetch_timing_clamp_porch_end() for new consumers.
float timing_send_clamp_porch_end(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).z;
}

// DEPRECATED: Use cfetch_timing_beam_active_top() for new consumers.
float timing_send_beam_active_top(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).w;
}

// DEPRECATED: Use cfetch_timing_frameh_state() or a focused cfetch accessor
// for new consumers.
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
    if (header.x == 1016.0)
        state.exceptions = ivec2(0, int(texelFetch(timing, ivec2(5, 0), 0).x));
    else
        state.exceptions = ivec2(texelFetch(timing, ivec2(5, 0), 0).xy);
    return state;
}

#endif  // TIMING_SEND_INC
