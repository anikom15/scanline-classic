// Filename: clamp.inc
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

#include "clamp-render.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-sampling.inc"
#include "contract-phase.inc"
#include "timing-raster.inc"

#ifndef CLAMP_INC
#define CLAMP_INC

ClampState clamp_state(int mode, vec2 original_size, vec2 source_size, vec2 output_size,
    uint frame, float field_odd, float working_fs)
{
    ClampState state;
    state.base_width = contract_frame_width(mode);
    float width = contract_working_frame_width_f32(mode, working_fs);
    state.width = width;
    float height = contract_frame_height(mode, original_size.y, frame, field_odd);
    state.data_length = contract_profile_storage_length(mode, original_size.y, frame, field_odd,
        width);
    state.packed_width = contract_pixel_packed_width(state.data_length);
    timing_profile_raster_descriptor(mode, original_size.y, frame, field_odd, state.pattern, state.exceptions);

    state.clock_factor = timing_profile_clock_factor(mode, original_size.x);
    state.active_left_tracks_line = timing_profile_active_left_tracks_line(mode, 0.0);
    int factor = max(int(floor(state.clock_factor + 0.5)), 1);
    state.legacy_phase = ivec2(factor, int(floor(state.base_width + 0.5)) % factor);
    float legacy_left = (state.base_width - original_size.x * state.clock_factor) * 0.5;
    state.active_left = timing_profile_left_blank_cycles(mode, legacy_left);
    state.active_left = timing_profile_active_left(mode, state.base_width, original_size.x,
        state.clock_factor, state.active_left);
    float interlaced = contract_is_interlaced(mode, original_size.y);
    float parity = interlaced > 0.5 ? contract_field_parity(mode, frame, field_odd) : 0.0;
    float active_height = interlaced > 0.5 ? max(floor((original_size.y - parity + 1.0) * 0.5), 0.0) : original_size.y;
    float top = timing_profile_top_blank_lines(mode, floor((ceil(height) - active_height) * 0.5));
    state.active_top = timing_profile_active_top(mode, active_height, top);
    state.active_height = active_height;
    state.vertical_sync = timing_profile_vertical_sync_lines(mode, ceil(height * 0.07));
    state.horizontal_sync = timing_profile_horizontal_sync_cycles(mode, state.base_width * 0.07);
    state.horizontal_porch_end = timing_profile_horizontal_clamp_porch_end(mode, state.base_width);
    float fs_original = contract_fs_original(mode);
    state.maximum_porch_clocks = fs_original * 6.0e-6;
    state.guard_clocks = working_fs > 0.0 ? fs_original * 0.1e-6 : 8.0;
    state.texture_fits = contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
        && contract_pixel_texture_fits(output_size, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.valid = state.texture_fits > 0.5 && width > 0.0
        && state.exceptions.x >= -1 ? 1.0 : 0.0;
    return state;
}

#endif  // CLAMP_INC
