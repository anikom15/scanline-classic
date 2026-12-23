// Filename: display-component-timing.inc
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

#ifndef DISPLAY_COMPONENT_TIMING_INC
#define DISPLAY_COMPONENT_TIMING_INC

// Returns ceil(clocks * width / base_width) with each extended-precision operation rounded.
//
// Parameters:
//   - `clocks`: exact binary32 clock count or the exact product of binary32 height and base width
//   - `base_width`: binary32 nominal line width
//   - `width`: output width represented by P64Width
//
// Returns: the exact binary64 ceiling before any caller-specific minimum
P64Real display_component_scaled_ceil(P64Real clocks, float base_width, P64Width width)
{
    P64Real scaled = p64_real_mul(clocks, p64_width_to_real(width));
    P64Real samples = p64_real_div(scaled, p64_real_from_f32(base_width));
    return p64_real_ceil(samples);
}

// Computes the output storage length while retaining the typed output width.
//
// Parameters:
//   - `height`: raster height
//   - `base_width`: nominal binary32 clocks per line
//   - `width`: output width represented by P64Width
//   - `pattern`: odd/even/nominal clocks and line count
//   - `exceptions`: raster exception span; x == -1 selects uniform geometry
//
// Returns: max(ceil(raster clocks * width / base width), 1), rounded to binary32
float display_component_output_length(
    float height, float base_width, P64Width width, vec4 pattern, ivec2 exceptions)
{
    P64Real clocks = exceptions.x == -1
        ? p64_real_mul(p64_real_from_f32(height), p64_real_from_f32(base_width))
        : p64_real_from_f32(raster_clock_start(height, pattern, exceptions));
    float length = p64_real_to_f32(display_component_scaled_ceil(clocks, base_width, width));
    return max(length, 1.0);
}

// Binary64 compatibility adapter for output storage length.
float display_component_output_length(
    float height, float base_width, double width, vec4 pattern, ivec2 exceptions)
{
    return display_component_output_length(
        height, base_width, frame_width_from_double(width), pattern, exceptions);
}

float display_component_max_line_clocks(float height, float base_width, vec4 pattern, ivec2 exceptions)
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

bool display_component_presentation_fits(float height, float base_width, P64Width width,
    vec4 pattern, ivec2 exceptions, vec2 texture_size)
{
    if (!p64_width_positive(width) || !(base_width > 0.0) || !(height > 0.0)
        || !(texture_size.y >= ceil(height)))
        return false;
    float maximum = display_component_max_line_clocks(height, base_width, pattern, exceptions);
    if (ceil(height) * maximum <= 16777216.0) {
        P64Real required = display_component_scaled_ceil(
            p64_real_from_f32(maximum), base_width, width);
        return p64_real_le(required, p64_real_from_f32(texture_size.x));
    }
    for (int line = 0; line < int(ceil(height)); ++line) {
        vec2 range = p64_raster_line_range(
            p64_width_from_f32(base_width), pattern, exceptions, float(line));
        P64Real required = display_component_scaled_ceil(
            p64_real_from_f32(range.y), base_width, width);
        if (!p64_real_le(required, p64_real_from_f32(texture_size.x)))
            return false;
    }
    return true;
}

// Binary64 compatibility adapter for the presentation-fit check.
bool display_component_presentation_fits(float height, float base_width, double width,
    vec4 pattern, ivec2 exceptions, vec2 texture_size)
{
    return display_component_presentation_fits(
        height, base_width, frame_width_from_double(width), pattern, exceptions, texture_size);
}

#endif  // DISPLAY_COMPONENT_TIMING_INC
