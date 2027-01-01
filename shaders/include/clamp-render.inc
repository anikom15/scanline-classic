// Filename: clamp-render.inc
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

#include "clamp-math.inc"
#include "dsp.inc"

#ifndef CLAMP_RENDER_INC
// Include guard for the clamp renderer.
// Its dependencies are included above the guard.
#define CLAMP_RENDER_INC

// Averages consecutive stored samples. Reads the source texture.
//
// Parameters:
//   - `source`: packed sample texture
//   - `storage`: packed layout from a validated `clamp_storage`
//   - `taps`: vec2(first sample, count); every sample lies inside the stored data
//
// Returns: mean of the tapped samples
vec4 clamp_read_samples(sampler2D source, DSPStorage storage, vec2 taps)
{
    vec4 sum = vec4(0.0);
    for (int i = 0; i < int(taps.y); ++i)
        sum += fetch_input_sample_new(source, storage, int(taps.x) + i);
    return sum * (1.0 / taps.y);
}

// Mean of the taps on a line and on the line above it. Reads the source texture only
// when both lines are accepted.
//
// Parameters:
//   - `source`: packed sample texture
//   - `storage`: packed layout from a validated `clamp_storage`
//   - `state`: validated clamp state
//   - `line`, `range`: current raster line and its sample range
//   - `previous_line`, `previous_range`: the line above and its sample range
//   - `frame`: frame counter for the sample walk
//   - `horizontal_count`: maximum taps per line
//   - `reference`: receives the average of both lines when both are accepted
//
// Returns: false when either line's window is rejected; `reference` is then unset
bool clamp_line_pair_reference(sampler2D source, DSPStorage storage, ClampState state,
    float line, vec2 range, float previous_line, vec2 previous_range, uint frame,
    float horizontal_count, out vec4 reference)
{
    vec2 window;
    vec2 taps;
    vec2 previous_window;
    vec2 previous_taps;
    if (!clamp_line_taps(state, line, range, frame, horizontal_count, window, taps)
        || !clamp_line_taps(state, previous_line, previous_range, frame, horizontal_count,
            previous_window, previous_taps))
        return false;
    vec4 horizontal = clamp_read_samples(source, storage, taps);
    vec4 horizontal_previous = clamp_read_samples(source, storage, previous_taps);
    reference = (horizontal + horizontal_previous) * 0.5;
    return true;
}

// Corrected sample in the working domain. Reads the source texture.
//
// Parameters:
//   - `source`: packed sample texture
//   - `storage`: packed layout from a validated `clamp_storage`
//   - `state`: validated clamp state
//   - `index`: packed sample index inside the stored data, from `clamp_output_index`
//   - `frame`: frame counter for the sample walk
//   - `horizontal_count`: maximum taps per line
//   - `mask`: per-channel mask; 1 subtracts the reference
//
// Returns: corrected sample; `clamp_diagnostic` when the position, a line range or a line
// window is rejected, in which case only the alpha is read
vec4 clamp_render_working(sampler2D source, DSPStorage storage, ClampState state, int index,
    uint frame, float horizontal_count, vec4 mask)
{
    vec2 raster;
    if (!raster_working_position(state.width, state.pattern, state.exception, float(index), raster))
        return clamp_diagnostic(fetch_input_sample_new(source, storage, index).a);
    float line = raster.y;
    float previous_line = clamp_previous_line(line);
    vec2 range;
    vec2 previous_range;
    if (!clamp_working_line_range(state, line, range)
        || !clamp_working_line_range(state, previous_line, previous_range))
        return clamp_diagnostic(fetch_input_sample_new(source, storage, index).a);
    vec4 offset;
    if (!clamp_line_pair_reference(source, storage, state, line, range, previous_line,
        previous_range, frame, horizontal_count, offset))
        return clamp_diagnostic(fetch_input_sample_new(source, storage, index).a);
    return fetch_input_sample_new(source, storage, index) - offset * mask;
}

// Corrected sample in the native pixel domain. Reads the source texture.
//
// Parameters: as for `clamp_render_working`.
//
// Returns: corrected sample; `clamp_diagnostic` when a line window is rejected, in which
// case only the alpha is read
vec4 clamp_render_pixel(sampler2D source, DSPStorage storage, ClampState state, int index,
    uint frame, float horizontal_count, vec4 mask)
{
    float line = raster_pixel_position(state.base_width, state.pattern, state.exception,
        float(index)).y;
    float previous_line = clamp_previous_line(line);
    vec4 offset;
    if (!clamp_line_pair_reference(source, storage, state, line,
        clamp_pixel_line_range(state, line), previous_line,
        clamp_pixel_line_range(state, previous_line), frame, horizontal_count, offset))
        return clamp_diagnostic(fetch_input_sample_new(source, storage, index).a);
    return fetch_input_sample_new(source, storage, index) - offset * mask;
}

#endif  // CLAMP_RENDER_INC
