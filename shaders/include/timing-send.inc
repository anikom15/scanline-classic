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

// Pack the FrameH state and selected timing metadata into a record.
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

#endif  // TIMING_SEND_INC
