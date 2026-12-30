// Filename: clamp-timing.inc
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

#include "contract-storage.inc"
#include "timing-send.inc"
#include "timing-send-raster.inc"
#include "clamp-render.inc"
#include "contract-storage-api.inc"
#include "timing-raster.inc"

#ifndef CLAMP_TIMING_INC
#define CLAMP_TIMING_INC

ClampState clamp_state_from_timing(FrameHState timing, float width, vec3 geometry,
    vec2 sync, float porch_end, float pixel_rate, vec2 source_size, vec2 output_size)
{
    ClampState state;
    state.width = width;
    state.base_width = timing.width;
    state.data_length = geometry.x;
    state.packed_width = geometry.y;
    state.clock_factor = timing.factor;
    state.active_left_tracks_line = timing.placement.w;
    state.active_left = timing.placement.x;
    state.active_top = timing.placement.y;
    state.active_height = timing.placement.z;
    state.horizontal_sync = timing.mode == 0 ? state.base_width * 0.07 : sync.x;
    state.vertical_sync = timing.mode == 0 ? ceil(timing.height * 0.07) : sync.y;
    state.horizontal_porch_end = porch_end;
    state.maximum_porch_clocks = pixel_rate * 6.0e-6;
    state.guard_clocks = pixel_rate * 0.1e-6;
    state.pattern = timing.pattern;
    state.exceptions = timing.exceptions;
    state.texture_fits = 0.0;
    state.valid = 0.0;

    if (timing.mode < 0 || !(width > 0.0) || isinf(width)
        || !(state.base_width > 0.0 && state.base_width < 2147483648.0)
        || !(geometry.x >= 1.0 && geometry.x < 2147483648.0)
        || !(geometry.y > 0.0) || isinf(geometry.y)
        || !(geometry.z > 0.0) || isinf(geometry.z)
        || !(pixel_rate > 0.0) || isinf(pixel_rate)
        || any(isnan(timing.placement)) || any(isinf(timing.placement))
        || any(isnan(sync)) || any(isinf(sync)) || isnan(porch_end) || isinf(porch_end)
        || !(timing.factor >= 1.0 && timing.factor < 2147483648.0)
        || timing.exceptions.x < -1 || timing.exceptions.y < 0 || timing.exceptions.y > 1
        || (timing.exceptions.y > 0 && timing.exceptions.x < 0))
        return state;

    int factor = max(int(floor(state.clock_factor + 0.5)), 1);
    state.legacy_phase = ivec2(factor, int(floor(state.base_width + 0.5)) % factor);
    state.texture_fits = contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
        && contract_pixel_texture_fits(output_size, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.valid = state.texture_fits;
    return state;
}

bool clamp_read_timing(sampler2D timing_texture, vec2 source_size, vec2 output_size,
    out ClampState state, out int mode)
{
    vec2 timing_size = vec2(textureSize(timing_texture, 0));
    if (!timing_send_valid(timing_texture, timing_size))
        return false;
    vec4 header = texelFetch(timing_texture, ivec2(0, 0), 0);
    if (!(header.y >= 0.0 && header.y < 2147483648.0))
        return false;
    FrameHState empty = FrameHState(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        vec4(0.0), 0, vec4(0.0), ivec2(0));
    FrameHState timing = timing_send_read_frameh(timing_texture, timing_size, empty);
    if (timing.exceptions.y == 1 && timing.exceptions.x >= 0) {
        TIMING_RASTER_EXCEPTIONS[0] = timing_send_raster_exception(timing_texture);
        timing.exceptions.x = 0;
    }
    state = clamp_state_from_timing(timing, timing_send_working_width(timing_texture),
        timing_send_working_geometry(timing_texture), timing_send_sync_dimensions(timing_texture),
        timing_send_clamp_porch_end(timing_texture), timing_send_yc_signal(timing_texture).y,
        source_size, output_size);
    mode = timing.mode;
    return true;
}

#endif  // CLAMP_TIMING_INC
