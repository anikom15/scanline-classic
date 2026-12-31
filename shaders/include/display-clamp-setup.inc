// Filename: display-clamp-setup.inc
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

#include "clamp-timing.inc"

#ifndef DISPLAY_CLAMP_SETUP_INC
#define DISPLAY_CLAMP_SETUP_INC

// Boundary: clamp state from the Timing texture, for the setup send.
//
// Parameters:
//   - `timing_texture`, `timing_size`: Timing texture and its size
//   - `native_pixel_domain`: true for the native pixel domain, false for the working domain
//   - `state`: receives the clamp state when Timing is valid
//
// Returns: false when Timing is invalid; `state` is then unset
bool display_clamp_setup_from_timing(sampler2D timing_texture, vec2 timing_size,
    bool native_pixel_domain, out ClampState state)
{
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return false;
    vec4 header = texelFetch(timing_texture, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(timing_texture, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)
        || !(header.y >= 0.0 && header.y < 2147483648.0 && header.y == floor(header.y)))
        return false;

    vec4 geometry = cfetch_timing_frame_geometry(timing_texture);
    vec4 storage = cfetch_timing_frame_storage(timing_texture);
    vec4 placement = cfetch_timing_active_placement(timing_texture);
    vec4 pattern = cfetch_timing_raster_pattern(timing_texture);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, geometry,
        storage, placement, pattern, exception_layout, cfetch_timing_raster_record(timing_texture));

    vec4 signal = cfetch_timing_yc_signal(timing_texture);
    float width = native_pixel_domain ? header.z : cfetch_timing_working_width(timing_texture);
    vec3 domain_geometry = native_pixel_domain
        ? vec3(storage.y, storage.x, signal.y)
        : cfetch_timing_working_geometry(timing_texture).xyz;
    float guard_clocks = native_pixel_domain ? 8.0 : signal.y * 0.1e-6;
    return clamp_state_from_timing(timing, width, domain_geometry,
        cfetch_timing_sync_dimensions(timing_texture),
        cfetch_timing_clamp_porch_end(timing_texture), signal.y, guard_clocks, state);
}

// Packs one setup record from a validated clamp state.
//
// Parameters:
//   - `state`: validated clamp state
//   - `record`: record index 0 to 6
//
// Returns: the record's four values; zero for an index past the last record
vec4 display_clamp_setup_record(ClampState state, int record)
{
    if (record == 0)
        return vec4(CFETCH_DISPLAY_CLAMP_SETUP_VERSION, float(state.mode),
            state.width, state.base_width);
    if (record == 1)
        return vec4(state.data_length, state.packed_width,
            state.clock_factor, state.active_left_tracks_line);
    if (record == 2)
        return vec4(state.active_left, state.active_top,
            state.active_height, state.horizontal_sync);
    if (record == 3)
        return vec4(state.vertical_sync, state.horizontal_porch_end,
            state.maximum_porch_clocks, state.guard_clocks);
    if (record == 4)
        return state.pattern;
    if (record == 5)
        return vec4(vec2(state.exception), 0.0, 0.0);
    if (record == 6)
        return vec4(vec2(state.horizontal_phase), 0.0, 0.0);
    return vec4(0.0);
}

// Procedure: the setup send's texel for one record, shared by both clamp setup sends.
// Reads the Timing texture. This is the boundary for the setup texture: consumers trust
// any record whose payload carries the setup version.
//
// Parameters:
//   - `timing_texture`, `timing_size`: Timing texture and its size
//   - `native_pixel_domain`: true for the native pixel domain, false for the working domain
//   - `u`: horizontal texture coordinate of the texel, in [0, 1]
//
// Returns: the record `int(u * CFETCH_DISPLAY_CLAMP_SETUP_WIDTH)`; zero when Timing is invalid
vec4 display_clamp_setup_render(sampler2D timing_texture, vec2 timing_size,
    bool native_pixel_domain, float u)
{
    ClampState state;
    if (!display_clamp_setup_from_timing(timing_texture, timing_size, native_pixel_domain, state))
        return vec4(0.0);
    return display_clamp_setup_record(state, int(u * CFETCH_DISPLAY_CLAMP_SETUP_WIDTH));
}

#endif  // DISPLAY_CLAMP_SETUP_INC
