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

// Computes the clamp reference from the current and previous line windows.
// Reads the source texture only when both lines are accepted.
//
// Parameters:
//   - `source`: packed sample texture
//   - `storage`: packed layout from a validated `clamp_storage`
//   - `state`: validated clamp state
//   - `index`: packed sample index being corrected
//   - `frame`: frame counter for the sample walk
//   - `horizontal_count`: maximum taps per line
//   - `pixel_domain`: the index is a pixel-domain index
//   - `reference`: receives the average of both lines
//
// Returns: true when the reference is valid; the line 0 previous line is line 1
bool clamp_reference(sampler2D source, DSPStorage storage, ClampState state, float index,
    uint frame, float horizontal_count, bool pixel_domain, out vec4 reference)
{
    vec2 raster;
    if (pixel_domain)
        raster = raster_pixel_position(state.base_width, state.pattern, state.exception, index);
    else if (!raster_working_position(state.width, state.pattern, state.exception, index, raster))
        return false;
    float line = raster.y;
    float previous_line = line > 0.0 ? line - 1.0 : 1.0;
    vec2 range;
    vec2 previous_range;
    if (!clamp_sample_range(state, line, pixel_domain, range)
        || !clamp_sample_range(state, previous_line, pixel_domain, previous_range))
        return false;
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

// Removes the clamp reference from the channels selected by a mask.
//
// Parameters:
//   - `source`: packed sample texture
//   - `state`: validated clamp state
//   - `storage`: packed layout from a validated `clamp_storage`
//   - `pixel`: output pixel coordinate
//   - `frame`: frame counter for the sample walk
//   - `offset_mask`: per-channel mask; 1 subtracts the reference
//   - `horizontal_count`: maximum taps per line
//   - `pixel_domain`: the pixel is a pixel-domain coordinate
//
// Returns: corrected sample; `CLAMP_DIAGNOSTIC` when a line is rejected; zero outside the data
vec4 clamp_sample_components(sampler2D source, ClampState state, DSPStorage storage, vec2 pixel,
    uint frame, vec4 offset_mask, float horizontal_count, bool pixel_domain)
{
    int index;
    if (!clamp_output_index(storage, pixel, index))
        return vec4(0.0);
    vec4 offset;
    if (!clamp_reference(source, storage, state, float(index), frame, horizontal_count,
        pixel_domain, offset))
        return CLAMP_DIAGNOSTIC;
    vec4 input_value = fetch_input_sample_new(source, storage, index);
    return input_value - offset * offset_mask;
}

// Removes the DC offset from all four channels.
//
// Parameters: as for `clamp_sample_components`, with the RGBA mask.
//
// Returns: corrected sample with alpha included
vec4 clamp_sample(sampler2D source, ClampState state, DSPStorage storage, vec2 pixel,
    uint frame, float horizontal_count, bool pixel_domain)
{
    return clamp_sample_components(source, state, storage, pixel, frame,
        CLAMP_MASK_RGBA, horizontal_count, pixel_domain);
}

// Removes the DC offset from luma, B-Y and R-Y; alpha passes through.
//
// Parameters: as for `clamp_sample_components`, with the YBR mask.
//
// Returns: corrected sample with alpha unchanged
vec4 clamp_ybr_sample(sampler2D source, ClampState state, DSPStorage storage, vec2 pixel,
    uint frame, float horizontal_count, bool pixel_domain)
{
    return clamp_sample_components(source, state, storage, pixel, frame,
        CLAMP_MASK_YBR, horizontal_count, pixel_domain);
}

#endif  // CLAMP_RENDER_INC
