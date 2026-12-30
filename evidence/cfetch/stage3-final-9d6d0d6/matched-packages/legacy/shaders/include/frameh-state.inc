// Filename: frameh-state.inc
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

#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-phase.inc"
#include "timing-raster.inc"

#ifndef FRAMEH_STATE_INC
#define FRAMEH_STATE_INC

struct FrameHState {
    float width;
    float height;
    float full_height;
    float interlaced;
    float field;
    float clocks;
    float factor;
    float packed_width;
    float data_length;
    float texture_fits;
    vec4 placement;
    int mode;
    vec4 pattern;
    ivec2 exceptions;
};

// Legacy profile-based computation, also used to produce the initial send.
#ifndef FRAMEH_STATE_DATA_ONLY
FrameHState frameh_legacy_state(int mode, vec2 original_size,
    uint frame_count, float field_odd)
{
    FrameHState state;
    state.mode = mode;
    timing_profile_raster_descriptor(mode, original_size.y, frame_count,
        field_odd, state.pattern, state.exceptions);
    state.width = 1.0;
    state.height = 1.0;
    state.full_height = 1.0;
    state.interlaced = 0.0;
    state.field = 0.0;
    state.clocks = 1.0;
    state.factor = 1.0;
    state.packed_width = 1.0;
    state.data_length = 1.0;
    state.texture_fits = 0.0;
    state.placement = vec4(0.0);
    if (mode < 0)
        return state;

    state.clocks = contract_clocks_per_line(mode);
    state.factor = timing_profile_clock_factor(mode, original_size.x);
    state.width = state.clocks;
    state.height = contract_frame_height(mode, original_size.y, frame_count, field_odd);
    state.full_height = contract_full_frame_height_for_field(
        mode, original_size.y, state.height);
    state.interlaced = contract_is_interlaced(mode, original_size.y);
    state.field = contract_field_parity(mode, frame_count, field_odd);
    state.data_length = contract_profile_storage_length(mode, original_size.y, frame_count,
        field_odd, state.width);
    state.packed_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = 1.0;

    float parity = state.interlaced > 0.5 ? state.field : 0.0;
    float active_height = state.interlaced > 0.5
        ? max(floor((original_size.y - parity + 1.0) * 0.5), 0.0) : original_size.y;
    float factor = float(max(int(floor(state.factor + 0.5)), 1));
    float centered_overscan = timing_profile_centered_overscan(mode, 0.0);
    float left = timing_profile_left_blank_cycles(mode, (state.width - original_size.x * factor) * 0.5);
    float top = timing_profile_top_blank_lines(mode, floor((ceil(state.height) - active_height) * 0.5));
    top = timing_profile_active_top(mode, active_height, top);
    if (centered_overscan > 0.5)
        left = timing_profile_active_left(mode, state.width, original_size.x, factor, left);
    state.placement = vec4(left, top, active_height, timing_profile_active_left_tracks_line(mode, 0.0));

    if (mode > 0 && centered_overscan < 0.5) {
        float height = state.interlaced > 0.5
            ? floor((original_size.y - state.field + 1.0) * 0.5) : original_size.y;
        if (timing_profile_left_blank_cycles(mode, 0.0) + original_size.x * state.factor > state.width
            || timing_profile_top_blank_lines(mode, 0.0) + height > state.height)
            state.texture_fits = 0.0;
    }
    return state;
}
#endif  // FRAMEH_STATE_DATA_ONLY

#endif  // FRAMEH_STATE_INC
