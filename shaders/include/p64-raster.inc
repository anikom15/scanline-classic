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

#include "raster-mapping.inc"
#include "p64-width.inc"
#include "timing-raster.inc"

#ifndef P64_RASTER_INC
#define P64_RASTER_INC

// Computes the cumulative binary32 clock boundary at a raster line.
//
// Parameters:
//   - `line`: zero-based line boundary
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//
// Returns: cumulative clock count at the requested line boundary
float raster_clock_start(float line, vec4 pattern, ivec2 exception_span);

// Converts a signed 32-bit exception delta exactly to binary64.
//
// Parameters:
//   - `value`: signed integer delta
//
// Returns: the exact binary64 representation of `value`
P64Real p64_raster_from_i32(int value)
{
    uint magnitude = value < 0 ? 0u - uint(value) : uint(value);
    P64Real result = p64_real_from_u32(magnitude);
    return value < 0 ? p64_real_sub(P64Real(0u, 0u), result) : result;
}

// Checks whether uniform geometry has an exactly represented split-width input.
//
// Parameters:
//   - `width`: encoded frame width
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//   - `scalar`: receives the binary32 width when supported
//
// Returns: true for a binary32 width and a supported uniform descriptor
bool p64_raster_uniform_split_width(
    P64Width width, vec4 pattern, ivec2 exception_span, out float scalar)
{
    if (!raster_uniform_descriptor(pattern, exception_span))
        return false;
    P64Real value = p64_width_to_real(width);
    scalar = p64_real_to_f32(value);
    return raster_uniform_split_supported(scalar, 0.0)
        && p64_real_eq(value, p64_real_from_f32(scalar));
}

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
    float scalar;
    if (p64_raster_uniform_split_width(width, pattern, exception_span, scalar)
            && raster_uniform_split_supported(scalar, line)
            && raster_uniform_split_supported(scalar, line + 1.0))
        return raster_uniform_split_line_range(scalar, line);
    P64Real width_value = p64_width_to_real(width);
    scalar = p64_real_to_f32(width_value);
    vec2 scaled_range;
    if (p64_real_eq(width_value, p64_real_from_f32(scalar))
            && raster_scaled_line_range(scalar, pattern, exception_span, line, scaled_range))
        return scaled_range;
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

// Maps a packed sample coordinate to its line offset and zero-based line.
//
// Parameters:
//   - `width`: exact frame width in the P64 semantic type
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//   - `sample_index`: packed frame sample coordinate
//
// Returns: (offset within line, zero-based line); invalid negative spans return
//   NaNs
vec2 p64_raster_position(
    P64Width width, vec4 pattern, ivec2 exception_span, float sample_index)
{
    float scalar;
    vec2 split_position;
    if (p64_raster_uniform_split_width(width, pattern, exception_span, scalar)
            && raster_uniform_split_position(scalar, sample_index, split_position))
        return split_position;
    P64Real width_value = p64_width_to_real(width);
    scalar = p64_real_to_f32(width_value);
    vec2 scaled_position;
    if (p64_real_eq(width_value, p64_real_from_f32(scalar))
            && raster_scaled_position(scalar, pattern, exception_span, sample_index, scaled_position))
        return scaled_position;
    P64Real sample_value = p64_real_from_f32(sample_index);
    P64Real nominal_value = p64_real_from_f32(pattern.z);
    P64Real zero = P64Real(0u, 0u);
    P64Real one = P64Real(0u, 0x3ff00000u);
    P64Real two = P64Real(0u, 0x40000000u);
    if (exception_span.x == -1) {
        float line = p64_real_to_f32(p64_real_floor(
            p64_real_div(sample_value, width_value)));
        float start = p64_real_to_f32(p64_real_ceil(p64_real_mul(
            p64_real_from_f32(line), width_value)));
        return vec2(sample_index - start, line);
    }
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));

    if (exception_span.y == 0 && pattern.x == pattern.z && pattern.y == pattern.z) {
        float line = p64_real_to_f32(p64_real_floor(
            p64_real_div(sample_value, width_value)));
        float clock_start = raster_clock_start(line, pattern, exception_span);
        P64Real start_value = p64_real_ceil(p64_real_div(
            p64_real_mul(p64_real_from_f32(clock_start), width_value),
            nominal_value));
        float start = p64_real_to_f32(start_value);
        return vec2(sample_index - start, line);
    }

    if (exception_span.y <= 1) {
        P64Real clock = p64_real_floor(p64_real_div(
            p64_real_mul(sample_value, nominal_value), width_value));
        float line;
        if (exception_span.y == 1) {
            ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x];
            float exception_line = float(exception.x - 1);
            float start_clock = raster_clock_start(exception_line, pattern, exception_span);
            float end_clock = raster_clock_start(exception_line + 1.0, pattern, exception_span);
            P64Real start = p64_real_ceil(p64_real_div(
                p64_real_mul(p64_real_from_f32(start_clock), width_value), nominal_value));
            P64Real end = p64_real_ceil(p64_real_div(
                p64_real_mul(p64_real_from_f32(end_clock), width_value), nominal_value));
            if (p64_real_ge(sample_value, start) && p64_real_lt(sample_value, end))
                return vec2(sample_index - p64_real_to_f32(start), exception_line);
            if (p64_real_ge(sample_value, end))
                clock = p64_real_sub(clock, p64_raster_from_i32(exception.y));
        }

        P64Real pair_clocks = p64_real_from_f32(pattern.x + pattern.y);
        P64Real pair = p64_real_floor(p64_real_div(clock, pair_clocks));
        P64Real pair_start = p64_real_mul(pair, two);
        P64Real pair_clock_start = p64_real_mul(pair, pair_clocks);
        P64Real line_offset = p64_real_ge(
            p64_real_sub(clock, pair_clock_start), p64_real_from_f32(pattern.x))
            ? one : zero;
        line = p64_real_to_f32(p64_real_add(pair_start, line_offset));
        if (line >= 0.0 && line < ceil(pattern.w)) {
            P64Real start = p64_real_ceil(p64_real_div(
                p64_real_mul(
                    p64_real_from_f32(raster_clock_start(line, pattern, exception_span)),
                    width_value),
                nominal_value));
            P64Real end = p64_real_ceil(p64_real_div(
                p64_real_mul(
                    p64_real_from_f32(raster_clock_start(line + 1.0, pattern, exception_span)),
                    width_value),
                nominal_value));
            if (p64_real_le(start, sample_value) && p64_real_lt(sample_value, end))
                return vec2(sample_index - p64_real_to_f32(start), line);
        }
        if (exception_span.y == 0 && line >= ceil(pattern.w)) {
            float start = p64_real_to_f32(p64_real_ceil(p64_real_div(
                p64_real_mul(
                    p64_real_from_f32(raster_clock_start(line, pattern, exception_span)),
                    width_value),
                nominal_value)));
            return vec2(sample_index - start, line);
        }
    }

    float low = 0.0;
    float high = floor(pattern.w);
    while (low < high) {
        float middle = floor((low + high + 1.0) * 0.5);
        P64Real start = p64_real_ceil(p64_real_div(
            p64_real_mul(
                p64_real_from_f32(raster_clock_start(middle, pattern, exception_span)),
                width_value),
            nominal_value));
        if (p64_real_le(start, sample_value))
            low = middle;
        else
            high = middle - 1.0;
    }
    float start = p64_real_to_f32(p64_real_ceil(p64_real_div(
        p64_real_mul(
            p64_real_from_f32(raster_clock_start(low, pattern, exception_span)),
            width_value),
        nominal_value)));
    return vec2(sample_index - start, low);
}

#endif  // P64_RASTER_INC
