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
#include "display-output-width.inc"

#ifndef DISPLAY_COMPONENT_TIMING_INC
#define DISPLAY_COMPONENT_TIMING_INC

float display_component_output_length(float height, float base_width, double width,
    vec4 pattern, ivec2 exceptions)
{
    double clocks = exceptions.x == -1 ? double(height) * double(base_width)
        : double(raster_clock_start(height, pattern, exceptions));
    return max(float(ceil(clocks * width / double(base_width))), 1.0);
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

bool display_component_presentation_fits(float height, float base_width, double width,
    vec4 pattern, ivec2 exceptions, vec2 texture_size)
{
    if (!(width > 0.0lf) || !(base_width > 0.0) || !(height > 0.0)
        || !(texture_size.y >= ceil(height)))
        return false;
    float maximum = display_component_max_line_clocks(height, base_width, pattern, exceptions);
    if (ceil(height) * maximum <= 16777216.0)
        return double(texture_size.x) >= ceil(double(maximum) * width / double(base_width));
    for (int line = 0; line < int(ceil(height)); ++line) {
        vec2 range = raster_line_range(pattern, exceptions, float(line), double(base_width));
        if (!(double(texture_size.x) >= ceil(double(range.y) * width / double(base_width))))
            return false;
    }
    return true;
}

#endif  // DISPLAY_COMPONENT_TIMING_INC
