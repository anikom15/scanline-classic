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

#include "fp32x-scaling.inc"
#include "timing-raster.inc"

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

// Returns the largest line clock count within the requested height.
float raster_max_line_clocks(float height, float base_width, vec4 pattern, ivec2 exception_span)
{
    if (!(height > 0.0) || !(base_width > 0.0) || exception_span.y < 0)
        return uintBitsToFloat(0x7fc00000u);
    if (exception_span.x == -1)
        return exception_span.y == 0 ? base_width : uintBitsToFloat(0x7fc00000u);
    if (exception_span.x < 0)
        return uintBitsToFloat(0x7fc00000u);

    float lines = ceil(height);
    float odd_count = ceil(lines * 0.5);
    float even_count = floor(lines * 0.5);
    float exception_clocks = 0.0;
    for (int i = 0; i < exception_span.y; ++i) {
        ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x + i];
        if (exception.x >= 1 && float(exception.x) <= lines) {
            bool odd = (exception.x % 2) != 0;
            float clocks = (odd ? pattern.x : pattern.y) + float(exception.y);
            exception_clocks = max(exception_clocks, clocks);
            if (odd)
                odd_count -= 1.0;
            else
                even_count -= 1.0;
        }
    }
    return max(exception_clocks, max(odd_count > 0.0 ? pattern.x : 0.0,
        even_count > 0.0 ? pattern.y : 0.0));
}

// Checks the bounded binary32 uniform-raster domain.
//
// Parameters:
//   - `width`: finite binary32 samples per line, at least one
//   - `line`: nonnegative integer line boundary
//
// Returns: true when the ceil-rounded boundary is at most 2^24
bool raster_uniform_split_supported(float width, float line)
{
    if (!(width >= 1.0 && !isinf(width)
            && line >= 0.0 && line <= 16777216.0 && line == floor(line)))
        return false;
    precise float product = line * width;
    if (product < 16777216.0)
        return true;
    return product == 16777216.0 && fma(line, width, -product) <= 0.0;
}

// Computes a uniform line boundary using separate integral and fractional widths.
//
// Parameters:
//   - `width`: binary32 samples per line in the supported split domain
//   - `line`: integer boundary in the supported split domain
//
// Returns: ceil(line * width), exactly represented in binary32
float raster_uniform_split_boundary(float width, float line)
{
    if (line <= 0.0)
        return 0.0;
    float boundary;
    if (fp32x_ceil_product(line, width, boundary))
        return boundary;
    return uintBitsToFloat(0x7fc00000u);
}

// Computes a uniform line range in the bounded split-width domain.
//
// Parameters:
//   - `width`: binary32 samples per line
//   - `line`: nonnegative integer line with both boundaries supported
//
// Returns: sample start and count for the line
vec2 raster_uniform_split_line_range(float width, float line)
{
    float start = raster_uniform_split_boundary(width, line);
    float end = raster_uniform_split_boundary(width, line + 1.0);
    return vec2(start, end - start);
}

// Returns ceil(line * width) for a supported uniform-raster boundary.
// The residual detects a product rounded down onto an integer.
float raster_uniform_supported_boundary(float width, float line)
{
    precise float product = line * width;
    precise float residual = fma(line, width, -product);
    float boundary = ceil(product);
    if (product == boundary && residual > 0.0)
        boundary += 1.0;
    return boundary;
}

// Maps an integer sample into a bounded uniform raster.
//
// Parameters:
//   - `width`: binary32 samples per line in the supported split domain
//   - `sample_index`: nonnegative integer sample below 2^24
//   - `position`: receives line offset and zero-based line when supported
//
// Returns: true when the position was computed in the split domain
bool raster_uniform_split_position(float width, float sample_index, out vec2 position)
{
    if (!(raster_uniform_split_supported(width, 0.0)
            && sample_index >= 0.0 && sample_index < 16777216.0
            && sample_index == floor(sample_index)))
        return false;
    if (width == 1.0) {
        position = vec2(0.0, sample_index);
        return true;
    }
    float line = floor(sample_index / width);
    if (!raster_uniform_split_supported(width, line))
        return false;
    float start = raster_uniform_supported_boundary(width, line);
    for (int step = 0; step < 2 && sample_index < start; ++step) {
        line -= 1.0;
        if (!raster_uniform_split_supported(width, line))
            return false;
        start = raster_uniform_supported_boundary(width, line);
    }
    for (int step = 0;
            step < 2 && raster_uniform_split_supported(width, line + 1.0);
            ++step) {
        float next = raster_uniform_supported_boundary(width, line + 1.0);
        if (sample_index < next)
            break;
        line += 1.0;
        start = next;
    }
    position = vec2(sample_index - start, line);
    return true;
}

// Computes a scaled clock boundary using exact products and corrected division.
//
// Parameters:
//   - `clock`: nonnegative integer cumulative clock count below 2^24
//   - `width`: binary32 width from 512 inclusive to 16384 exclusive
//   - `nominal`: positive integer nominal clock count below 16384
//   - `boundary`: receives the ceil-rounded sample boundary
//
// Returns: true when the calculation is in its exact integer domain
bool raster_scaled_boundary(float clock, float width, float nominal, out float boundary)
{
    if (!(width >= 512.0))
        return false;
    return fp32x_ceil_scaled(clock, width, nominal, boundary);
}

// Computes the ceiling of a line's scaled width.
//
// Parameters:
//   - `clocks`: integer clocks in the current line
//   - `width`: binary32 samples per nominal line
//   - `nominal`: integer nominal clocks per line
//   - `boundary`: receives the ceil-rounded line width
//
// Returns: true when the calculation is in a supported raster domain
bool raster_scaled_line_width(float clocks, float width, float nominal, out float boundary)
{
    if (clocks == nominal && clocks > 0.0 && width >= 1.0 && !isinf(width)) {
        boundary = ceil(width);
        return true;
    }
    return raster_scaled_boundary(clocks, width, nominal, boundary);
}

// Checks the generated descriptor constraints needed by the scaled raster.
//
// Parameters:
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: generated exception range
//
// Returns: true for positive integer line clocks and at most one valid exception
bool raster_scaled_descriptor_supported(vec4 pattern, ivec2 exception_span)
{
    if (!(exception_span.x >= 0 && exception_span.y >= 0 && exception_span.y <= 1
            && pattern.x >= 1.0 && pattern.x < 16384.0 && pattern.x == floor(pattern.x)
            && pattern.y >= 1.0 && pattern.y < 16384.0 && pattern.y == floor(pattern.y)
            && pattern.z >= 1.0 && pattern.z < 16384.0 && pattern.z == floor(pattern.z)
            && pattern.w > 0.0 && ceil(pattern.w) <= 1024.0))
        return false;
    if (exception_span.y == 1) {
        ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x];
        if (exception.x < 1 || float(exception.x) > ceil(pattern.w))
            return false;
        float clocks = (exception.x % 2 == 1 ? pattern.x : pattern.y) + float(exception.y);
        if (!(clocks >= 1.0 && clocks < 16384.0))
            return false;
    }
    return true;
}

// Computes a nonuniform line range within the compensated clock domain.
//
// Parameters:
//   - `width`: binary32 width from 512 inclusive to 16384 exclusive
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: generated nonuniform exception range
//   - `line`: nonnegative integer line boundary below 1024
//   - `range`: receives the starting sample and sample count
//
// Returns: true when both boundaries were computed in the supported domain
bool raster_scaled_line_range(
    float width, vec4 pattern, ivec2 exception_span, float line, out vec2 range)
{
    if (!raster_scaled_descriptor_supported(pattern, exception_span)
            || !(line >= 0.0 && line < 1024.0 && line == floor(line)))
        return false;
    float start;
    float end;
    if (!raster_scaled_boundary(raster_clock_start(line, pattern, exception_span),
            width, pattern.z, start)
        || !raster_scaled_boundary(raster_clock_start(line + 1.0, pattern, exception_span),
            width, pattern.z, end))
        return false;
    range = vec2(start, end - start);
    return true;
}

// Maps an in-field integer sample using compensated nonuniform boundaries.
//
// Parameters:
//   - `width`: binary32 width from 512 inclusive to 16384 exclusive
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: generated nonuniform exception range
//   - `sample_index`: nonnegative integer packed sample below 2^24
//   - `position`: receives line offset and zero-based line
//
// Returns: true when the sample and all searched boundaries are supported
bool raster_scaled_position(
    float width, vec4 pattern, ivec2 exception_span, float sample_index, out vec2 position)
{
    if (!raster_scaled_descriptor_supported(pattern, exception_span)
            || !(sample_index >= 0.0 && sample_index < 16777216.0
            && sample_index == floor(sample_index)))
        return false;
    float end;
    if (!raster_scaled_boundary(raster_clock_start(ceil(pattern.w), pattern, exception_span),
            width, pattern.z, end) || sample_index >= end)
        return false;
    float low = 0.0;
    float high = ceil(pattern.w);
    while (low < high) {
        float middle = floor((low + high + 1.0) * 0.5);
        float start;
        if (!raster_scaled_boundary(raster_clock_start(middle, pattern, exception_span),
                width, pattern.z, start))
            return false;
        if (start <= sample_index)
            low = middle;
        else
            high = middle - 1.0;
    }
    float start;
    if (!raster_scaled_boundary(raster_clock_start(low, pattern, exception_span),
            width, pattern.z, start))
        return false;
    position = vec2(sample_index - start, low);
    return true;
}

// Checks whether a descriptor has the nominal uniform line geometry.
//
// Parameters:
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//
// Returns: true when uniform split-width calculations apply
bool raster_uniform_descriptor(vec4 pattern, ivec2 exception_span)
{
    return exception_span.x == -1
        || (exception_span.x >= 0 && exception_span.y == 0
            && pattern.x == pattern.z && pattern.y == pattern.z
            && pattern.z > 0.0 && pattern.z < 16384.0 && pattern.z == floor(pattern.z));
}

// Computes a working-domain raster line using bounded binary32 arithmetic.
//
// Parameters:
//   - `width`: binary32 samples per nominal line
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: generated exception range
//   - `line`: nonnegative integer raster line
//   - `range`: receives the start and sample count
//
// Returns: true when both boundaries are supported
bool raster_working_line_range(
    float width, vec4 pattern, ivec2 exception_span, float line, out vec2 range)
{
    if (raster_uniform_descriptor(pattern, exception_span)) {
        if (!raster_uniform_split_supported(width, line)
            || !raster_uniform_split_supported(width, line + 1.0))
            return false;
        float start = raster_uniform_supported_boundary(width, line);
        float end = raster_uniform_supported_boundary(width, line + 1.0);
        range = vec2(start, end - start);
        return true;
    }
    return raster_scaled_line_range(width, pattern, exception_span, line, range);
}

// Maps a working-domain sample using bounded binary32 arithmetic.
//
// Parameters:
//   - `width`: binary32 samples per nominal line
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: generated exception range
//   - `sample_index`: nonnegative integer packed sample
//   - `position`: receives line offset and zero-based line
//
// Returns: true when the position is supported; nonuniform samples must be in-field
bool raster_working_position(
    float width, vec4 pattern, ivec2 exception_span, float sample_index, out vec2 position)
{
    if (raster_uniform_descriptor(pattern, exception_span))
        return raster_uniform_split_position(width, sample_index, position);
    return raster_scaled_position(width, pattern, exception_span, sample_index, position);
}

// Returns pixel-domain line start and length without scaling equal clock units.
//
// Parameters:
//   - `width`: nominal pixel clocks per line
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//   - `line`: zero-based integer line
//
// Returns: line start and length; invalid negative spans return NaNs
vec2 raster_pixel_line_range(float width, vec4 pattern, ivec2 exception_span, float line)
{
    if (exception_span.x == -1)
        return vec2(line * width, width);
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));
    float start = raster_clock_start(line, pattern, exception_span);
    float end = raster_clock_start(line + 1.0, pattern, exception_span);
    return vec2(start, end - start);
}

// Maps a pixel-domain sample to its offset and line using clock boundaries.
//
// Parameters:
//   - `width`: nominal pixel clocks per line
//   - `pattern`: odd/even/nominal clocks and field line count
//   - `exception_span`: exception range; x == -1 selects uniform geometry
//   - `sample_index`: integer packed pixel-domain sample coordinate
//
// Returns: line offset and zero-based line; invalid negative spans return NaNs
vec2 raster_pixel_position(float width, vec4 pattern, ivec2 exception_span, float sample_index)
{
    if (exception_span.x == -1 ||
        (exception_span.x >= 0 && exception_span.y == 0 &&
            pattern.x == pattern.z && pattern.y == pattern.z)) {
        float line = floor(sample_index / width);
        float start = exception_span.x == -1 ? line * width
            : raster_clock_start(line, pattern, exception_span);
        return vec2(sample_index - start, line);
    }
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));

    if (exception_span.y <= 1) {
        float clock = sample_index;
        if (exception_span.y == 1) {
            ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x];
            float exception_line = float(exception.x - 1);
            float start = raster_clock_start(exception_line, pattern, exception_span);
            float end = raster_clock_start(exception_line + 1.0, pattern, exception_span);
            if (sample_index >= start && sample_index < end)
                return vec2(sample_index - start, exception_line);
            if (sample_index >= end)
                clock -= float(exception.y);
        }
        float pair_clocks = pattern.x + pattern.y;
        float pair = floor(clock / pair_clocks);
        float line = pair * 2.0 + (clock - pair * pair_clocks >= pattern.x ? 1.0 : 0.0);
        if (line >= 0.0 && line < ceil(pattern.w)) {
            vec2 range = raster_pixel_line_range(width, pattern, exception_span, line);
            if (range.x <= sample_index && sample_index < range.x + range.y)
                return vec2(sample_index - range.x, line);
        }
        if (exception_span.y == 0 && line >= ceil(pattern.w))
            return vec2(sample_index - raster_clock_start(line, pattern, exception_span), line);
    }
    float low = 0.0;
    float high = floor(pattern.w);
    while (low < high) {
        float middle = floor((low + high + 1.0) * 0.5);
        if (raster_clock_start(middle, pattern, exception_span) <= sample_index)
            low = middle;
        else
            high = middle - 1.0;
    }
    return vec2(sample_index - raster_clock_start(low, pattern, exception_span), low);
}

#endif  // RASTER_MAPPING_INC
