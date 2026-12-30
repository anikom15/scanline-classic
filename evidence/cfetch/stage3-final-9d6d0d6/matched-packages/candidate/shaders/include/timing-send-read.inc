// Filename: timing-send-read.inc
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

// DEPRECATED: This compatibility include is superseded by cfetch-timing.inc.
// It remains only for 1015/1016 migration consumers and Vulkan regression
// comparisons. Do not add new consumers or helpers. Remove this include and
// all timing_send_* reads after Stage 3 migration and Stage 4 validation.

#ifndef TIMING_SEND_READ_INC
#define TIMING_SEND_READ_INC

// DEPRECATED: Use cfetch_timing_valid() for new consumers.
bool timing_send_valid(sampler2D timing, vec2 size)
{
    if (size.x < 11.0 || size.y != 1.0)
        return false;
    float version = texelFetch(timing, ivec2(0, 0), 0).x;
    if (version == 1015.0)
        return size.x == 11.0;
    if (version != 1016.0)
        return false;
    vec4 exception_header = texelFetch(timing, ivec2(5, 0), 0);
    float count = exception_header.x;
    float offset = exception_header.y;
    return count >= 0.0 && floor(count) == count
        && offset == 11.0 && size.x >= 11.0 + count;
}

// DEPRECATED: Use cfetch_timing_sample_geometry() for new consumers.
// Working width, output width, output sample rate and reserved zero.
vec4 timing_send_sample_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(8, 0), 0);
}

// DEPRECATED: Use cfetch_timing_working_width() for new consumers.
// Returns the working-domain width from a validated timing texture.
float timing_send_working_width(sampler2D timing)
{
    return timing_send_sample_geometry(timing).x;
}

// DEPRECATED: Use cfetch_timing_output_width() for new consumers.
// Returns the output-domain width from a validated timing texture.
float timing_send_output_width(sampler2D timing)
{
    return timing_send_sample_geometry(timing).y;
}

// DEPRECATED: Use cfetch_timing_output_sample_rate() for new consumers.
// Returns the output-domain sample rate in Hz from a validated timing texture.
float timing_send_output_sample_rate(sampler2D timing)
{
    return timing_send_sample_geometry(timing).z;
}

// DEPRECATED: Use cfetch_timing_field_rates() for new consumers.
// Field and subframe rates followed by their respective validity flags.
vec4 timing_send_field_rates(sampler2D timing)
{
    return texelFetch(timing, ivec2(10, 0), 0);
}

// DEPRECATED: Use cfetch_timing_working_geometry() for new consumers.
// Output data length, packed width, and working sample rate.
vec3 timing_send_working_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0).xyz;
}

// DEPRECATED: Use cfetch_timing_horizontal_frequency() for new consumers.
float timing_send_horizontal_frequency(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0).w;
}

// DEPRECATED: Use cfetch_timing_yc_signal() for new consumers.
// Phase fraction, pixel rate, subcarrier rate, and profile PAL selection.
vec4 timing_send_yc_signal(sampler2D timing)
{
    return texelFetch(timing, ivec2(7, 0), 0);
}

#endif  // TIMING_SEND_READ_INC
