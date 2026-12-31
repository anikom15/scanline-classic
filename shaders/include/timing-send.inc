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
        return vec4(exception.x > 0 ? 1.0 : 0.0, 11.0, sync_dimensions);
    return vec4(vec2(exception), 0.0, 0.0);
}

// Whether a scalar is neither NaN nor infinite.
//
// Parameters:
//   - `value`: value to test
//
// Returns: true for a finite value
bool timing_send_finite(float value)
{
    return !isnan(value) && !isinf(value);
}

// Whether every component of a vector is finite.
//
// Parameters:
//   - `value`: vector to test
//
// Returns: true when no component is NaN or infinite
bool timing_send_finite(vec2 value)
{
    return !any(isnan(value)) && !any(isinf(value));
}

// Whether every component of a vector is finite.
//
// Parameters:
//   - `value`: vector to test
//
// Returns: true when no component is NaN or infinite
bool timing_send_finite(vec4 value)
{
    return !any(isnan(value)) && !any(isinf(value));
}

// Whether a scalar is a finite number above zero.
//
// Parameters:
//   - `value`: value to test
//
// Returns: true for a finite value greater than zero
bool timing_send_positive(float value)
{
    return value > 0.0 && !isinf(value);
}

// Whether a value is a whole count of at least one and below 2^31. Used for the stored
// lengths, the packed widths and the clock factor. NaN fails.
//
// Parameters:
//   - `value`: count to test
//
// Returns: true for a whole count the consumers accept
bool timing_send_count(float value)
{
    return value >= 1.0 && value < 2147483648.0 && value == floor(value);
}

// The one verdict on the Timing texture. The send publishes every value a consumer reads,
// so the consumers check only the version and the exception layout. A false verdict makes
// the whole texture zero, which fails the version check.
//
// Each rule is the union of the checks the consumers made on the values they read by
// position in the texture. Flags the send publishes as data, such as the texture fit, the
// field-rate validity and the raster exception, are not part of the verdict. A pass that
// does not use a raster exception still renders with an unsupported exception, and a pass
// that does use it checks `exception.x` itself.
//
// Parameters:
//   - `state`: FrameH state of the frame
//   - `working_length`: working-domain storage length before the send's minimum of one
//   - `yc`: record 7: phase, pixel rate, subcarrier rate and PAL selection
//   - `sample_geometry`: record 8: working width, output width, output rate and zero
//   - `working`: record 9: stored length, packed width, working rate and horizontal frequency
//   - `porch_top`: horizontal clamp porch end and active top, record 6
//   - `sync`: horizontal and vertical sync dimensions, record 5
//
// Returns: true when the Timing texture may be published
bool timing_send_valid(FrameHState state, float working_length, vec4 yc, vec4 sample_geometry,
    vec4 working, vec2 porch_top, vec2 sync)
{
    // Mode 0 is not a catalog mode, so it has no catalog timing to send.
    return state.mode > 0
        && timing_send_count(state.width)
        && timing_send_positive(state.height) && state.height < 2147483648.0
        && timing_send_positive(state.full_height)
        && (state.interlaced == 0.0 || state.interlaced == 1.0)
        && (state.field == 0.0 || state.field == 1.0)
        && timing_send_positive(state.clocks) && timing_send_count(state.factor)
        && timing_send_count(state.packed_width)
        && timing_send_count(state.data_length)
        && timing_send_count(working_length)
        && timing_send_finite(state.placement) && timing_send_finite(state.pattern)
        && timing_send_finite(porch_top) && timing_send_finite(sync)
        && timing_send_finite(yc) && yc.y > 0.0 && yc.z >= 0.0
        && timing_send_positive(sample_geometry.x) && sample_geometry.x < 2147483648.0
        && timing_send_positive(sample_geometry.y)
        && timing_send_positive(sample_geometry.z) && sample_geometry.w == 0.0
        && timing_send_count(working.y) && timing_send_positive(working.z)
        && timing_send_positive(working.w);
}

#endif  // TIMING_SEND_INC
