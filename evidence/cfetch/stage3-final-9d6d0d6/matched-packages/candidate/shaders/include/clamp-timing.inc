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
#include "cfetch-timing.inc"
#include "cfetch-display-clamp-setup.inc"
#include "clamp-render.inc"
#include "contract-storage-api.inc"
#include "timing-raster.inc"

#ifndef CLAMP_TIMING_INC
#define CLAMP_TIMING_INC

ClampState clamp_state_from_timing(FrameHState timing, float width, vec3 geometry,
    vec2 sync, float porch_end, float pixel_rate, float guard_clocks)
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
    state.guard_clocks = guard_clocks;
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
    state.valid = 1.0;
    return state;
}

void clamp_state_set_texture_fit(inout ClampState state, vec2 source_size, vec2 output_size)
{
    state.texture_fits = contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
        && contract_pixel_texture_fits(output_size, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.valid = state.valid > 0.5 && state.texture_fits > 0.5 ? 1.0 : 0.0;
}

bool clamp_read_setup(sampler2D setup, vec2 setup_size, vec2 source_size, vec2 output_size,
    out ClampState state, out int mode)
{
    if (!cfetch_display_clamp_setup_valid(setup, setup_size))
        return false;

    vec4 frame = cfetch_display_clamp_setup_frame(setup);
    vec4 dimensions = cfetch_display_clamp_setup_dimensions(setup);
    vec4 active_data = cfetch_display_clamp_setup_active(setup);
    vec4 limits = cfetch_display_clamp_setup_limits(setup);
    vec4 pattern = cfetch_display_clamp_setup_pattern(setup);
    vec4 raster = cfetch_display_clamp_setup_raster(setup);
    vec4 legacy_phase = cfetch_display_clamp_setup_legacy_phase(setup);
    if (!(frame.y >= 0.0 && frame.y < 2147483648.0 && frame.y == floor(frame.y))
        || !(frame.z > 0.0) || !(frame.w > 0.0)
        || !(dimensions.x >= 1.0 && dimensions.x < 2147483648.0)
        || !(dimensions.y > 0.0) || !(dimensions.z > 0.0)
        || any(isnan(frame)) || any(isinf(frame))
        || any(isnan(dimensions)) || any(isinf(dimensions))
        || any(isnan(active_data)) || any(isinf(active_data))
        || any(isnan(limits)) || any(isinf(limits))
        || any(isnan(pattern)) || any(isinf(pattern))
        || any(isnan(raster)) || any(isinf(raster))
        || any(isnan(legacy_phase)) || any(isinf(legacy_phase)))
        return false;

    state.width = frame.z;
    state.base_width = frame.w;
    state.data_length = dimensions.x;
    state.packed_width = dimensions.y;
    state.clock_factor = dimensions.z;
    state.active_left_tracks_line = dimensions.w;
    state.active_left = active_data.x;
    state.active_top = active_data.y;
    state.active_height = active_data.z;
    state.horizontal_sync = active_data.w;
    state.vertical_sync = limits.x;
    state.horizontal_porch_end = limits.y;
    state.maximum_porch_clocks = limits.z;
    state.guard_clocks = limits.w;
    state.texture_fits = 0.0;
    state.valid = 1.0;
    state.legacy_phase = ivec2(legacy_phase.xy);
    state.pattern = pattern;
    state.exceptions = ivec2(raster.xy);
    TIMING_RASTER_EXCEPTIONS[0] = ivec2(raster.zw);
    mode = int(frame.y);
    clamp_state_set_texture_fit(state, source_size, output_size);
    return true;
}

#endif  // CLAMP_TIMING_INC
