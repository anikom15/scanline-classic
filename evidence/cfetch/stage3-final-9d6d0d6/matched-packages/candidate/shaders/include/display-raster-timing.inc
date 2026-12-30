// Filename: display-raster-timing.inc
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

#include "timing-send-raster.inc"
#include "raster-mapping.inc"

#ifndef DISPLAY_RASTER_TIMING_INC
#define DISPLAY_RASTER_TIMING_INC

// Computes output storage length using binary32 arithmetic.
//
// Parameters:
//   - `height`: raster height
//   - `base_width`: nominal binary32 clocks per line
//   - `width`: output width rounded to binary32
//   - `pattern`: odd/even/nominal clocks and line count
//   - `exceptions`: raster exception span; x == -1 selects uniform geometry
//
// Returns: max(ceil(raster clocks * width / base width), 1), rounded to binary32.
float display_raster_output_length(
    float height, float base_width, float width, vec4 pattern, ivec2 exceptions)
{
    precise float clocks = exceptions.x == -1
        ? height * base_width : raster_clock_start(height, pattern, exceptions);
    precise float product = clocks * width;
    precise float samples = product / base_width;
    return max(ceil(samples), 1.0);
}

// Returns the maximum line width in clocks for the selected raster descriptor.
//
// Parameters:
//   - `height`: raster height
//   - `base_width`: nominal clocks per line
//   - `pattern`: odd/even/nominal clocks and line count
//   - `exceptions`: raster exception span; x == -1 selects uniform geometry
//
// Returns: maximum clocks across the raster's lines.
float display_raster_max_line_clocks(
    float height, float base_width, vec4 pattern, ivec2 exceptions)
{
    return raster_max_line_clocks(height, base_width, pattern, exceptions);
}

// Checks whether the output texture fits each line using binary32 scaling.
//
// Parameters:
//   - `height`: raster field height
//   - `base_width`: nominal clocks per line
//   - `width`: output width rounded to binary32
//   - `pattern`: odd/even/nominal clocks and line count
//   - `exceptions`: raster exception span; x == -1 selects uniform geometry
//   - `texture_size`: available texture dimensions in samples
//
// Returns: true when the texture contains the complete output geometry.
bool display_raster_presentation_fits(float height, float base_width, float width,
    vec4 pattern, ivec2 exceptions, vec2 texture_size)
{
    if (!(width > 0.0) || !(base_width > 0.0) || !(height > 0.0)
        || !(texture_size.y >= ceil(height)))
        return false;
    float maximum = display_raster_max_line_clocks(height, base_width, pattern, exceptions);
    if (ceil(height) * maximum <= 16777216.0) {
        float samples;
        return fp32x_ceil_scaled(maximum, width, base_width, samples)
            && samples <= texture_size.x;
    }
    for (int line = 0; line < int(ceil(height)); ++line) {
        vec2 range = raster_pixel_line_range(base_width, pattern, exceptions, float(line));
        float samples;
        if (!fp32x_ceil_scaled(range.y, width, base_width, samples)
            || !(samples <= texture_size.x))
            return false;
    }
    return true;
}

#endif  // DISPLAY_RASTER_TIMING_INC
