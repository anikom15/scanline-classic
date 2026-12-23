// Filename: display-ybr-timing.inc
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
#include "p64-raster.inc"
#include "display-output-width.inc"

#ifndef DISPLAY_YBR_TIMING_INC
#define DISPLAY_YBR_TIMING_INC

// Computes the output storage length using binary32 arithmetic.
//
// Parameters:
//   - `height`: raster height
//   - `base_width`: nominal binary32 clocks per line
//   - `width`: output width rounded to binary32
//   - `pattern`: odd/even/nominal clocks and line count
//   - `exceptions`: raster exception span; x == -1 selects uniform geometry
//
// Returns: max(ceil(raster clocks * width / base width), 1), rounded to binary32
float display_ybr_output_length(
    float height, float base_width, float width, vec4 pattern, ivec2 exceptions)
{
    precise float clocks = exceptions.x == -1
        ? height * base_width : raster_clock_start(height, pattern, exceptions);
    precise float product = clocks * width;
    precise float samples = product / base_width;
    return max(ceil(samples), 1.0);
}

float display_ybr_max_line_clocks(float height, float base_width, vec4 pattern, ivec2 exceptions)
{
    if (exceptions.x == -1)
        return base_width;
    // At most one line is exceptional; count the remaining odd/even lines.
    float lines = ceil(height);
    float odd_count = ceil(lines * 0.5);
    float even_count = floor(lines * 0.5);
    float exception_width = 0.0;
    if (exceptions.y == 1) {
        ivec2 exception = TIMING_RASTER_EXCEPTIONS[exceptions.x];
        if (exception.x >= 1 && float(exception.x) <= lines) {
            bool odd = (exception.x % 2) != 0;
            exception_width = (odd ? pattern.x : pattern.y) + float(exception.y);
            if (odd)
                odd_count -= 1.0;
            else
                even_count -= 1.0;
        }
    }
    return max(exception_width, max(odd_count > 0.0 ? pattern.x : 0.0,
        even_count > 0.0 ? pattern.y : 0.0));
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
// Returns: true when the texture contains the complete output geometry
bool display_ybr_presentation_fits(float height, float base_width, float width,
    vec4 pattern, ivec2 exceptions, vec2 texture_size)
{
    if (!(width > 0.0) || !(base_width > 0.0) || !(height > 0.0)
        || !(texture_size.y >= ceil(height)))
        return false;
    float maximum = display_ybr_max_line_clocks(height, base_width, pattern, exceptions);
    if (ceil(height) * maximum <= 16777216.0) {
        precise float product = maximum * width;
        precise float samples = product / base_width;
        return ceil(samples) <= texture_size.x;
    }
    for (int line = 0; line < int(ceil(height)); ++line) {
        vec2 range = p64_raster_line_range(
            p64_width_from_f32(base_width), pattern, exceptions, float(line));
        precise float product = range.y * width;
        precise float samples = product / base_width;
        if (!(ceil(samples) <= texture_size.x))
            return false;
    }
    return true;
}

#endif  // DISPLAY_YBR_TIMING_INC
