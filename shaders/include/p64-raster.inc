// Filename: p64-raster.inc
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

#include "p64-width.inc"

#ifndef P64_RASTER_INC
#define P64_RASTER_INC

// Returns cumulative binary32 clock boundaries for a raster line.
float raster_clock_start(float line, vec4 pattern, ivec2 exception_span);

// Computes ceil-rounded sample boundaries for one raster line.
//
// Parameters:
//   - `width`: exact frame width in the P64 semantic type
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//   - `line`: zero-based raster line
//
// Returns: (sample start, sample count) rounded to binary32; invalid negative
//   exception spans return NaNs
vec2 p64_raster_line_range(
    P64Width width, vec4 pattern, ivec2 exception_span, float line)
{
    P64Real width_value = p64_width_to_real(width);
    if (exception_span.x == -1) {
        float next_line = line + 1.0;
        P64Real start_value = p64_real_ceil(p64_real_mul(
            p64_real_from_f32(line), width_value));
        P64Real end_value = p64_real_ceil(p64_real_mul(
            p64_real_from_f32(next_line), width_value));
        float start = p64_real_to_f32(start_value);
        float end = p64_real_to_f32(end_value);
        return vec2(start, end - start);
    }
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));

    float clock_start = raster_clock_start(line, pattern, exception_span);
    float clock_end = raster_clock_start(line + 1.0, pattern, exception_span);
    P64Real nominal = p64_real_from_f32(pattern.z);
    P64Real start_value = p64_real_ceil(p64_real_div(
        p64_real_mul(p64_real_from_f32(clock_start), width_value), nominal));
    P64Real end_value = p64_real_ceil(p64_real_div(
        p64_real_mul(p64_real_from_f32(clock_end), width_value), nominal));
    float start = p64_real_to_f32(start_value);
    float end = p64_real_to_f32(end_value);
    return vec2(start, end - start);
}

#endif  // P64_RASTER_INC
