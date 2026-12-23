// Filename: raster-mapping.inc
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
//
// Selected line pattern: odd clocks, even clocks, nominal clocks, field lines.
// The exception span indexes one-based line numbers and clock deltas.

#ifndef RASTER_MAPPING_INC
#define RASTER_MAPPING_INC

// line is a zero-based raster boundary. pattern stores odd-line clocks, even-line
// clocks, nominal clocks, and field line count; exception_span indexes entries
// (one-based line, signed clock delta). Returns cumulative clocks before line,
// including every exception whose line number is at or before that boundary.
float raster_clock_start(float line, vec4 pattern, ivec2 exception_span)
{
    float pairs = floor(line * 0.5);
    float clocks = pattern.x == pattern.y ? line * pattern.x
        : pairs * (pattern.x + pattern.y) + (line - pairs * 2.0) * pattern.x;
    for (int i = 0; i < exception_span.y; ++i) {
        ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x + i];
        if (line >= float(exception.x))
            clocks += float(exception.y);
    }
    return clocks;
}

#endif  // RASTER_MAPPING_INC
