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

#include "common.inc"
#include "dsp.inc"
#include "raster-mapping.inc"
#include "random.inc"
#include "fp32x-scaling.inc"

#ifndef CLAMP_RENDER_INC
#define CLAMP_RENDER_INC

struct ClampState {
    float width;
    float base_width;
    float data_length;
    float packed_width;
    float clock_factor;
    float active_left_tracks_line;
    float active_left;
    float active_top;
    float active_height;
    float horizontal_sync;
    float vertical_sync;
    float horizontal_porch_end;
    float maximum_porch_clocks;
    float guard_clocks;
    float texture_fits;
    float valid;
    ivec2 legacy_phase;
    vec4 pattern;
    ivec2 exceptions;
};

// A finite low-pass is deterministic without storing the walk state.
float clamp_walk(uint frame, uint stream)
{
    float sum = 0.0;
    float weight = 1.0;
    float total = 0.0;
    for (uint i = 0u; i < 8u; ++i) {
        uint tick = frame >= i ? frame - i : 0u;
        sum += weight * hash_float(uvec2(tick, stream));
        total += weight;
        weight *= 0.75;
    }
    return min(sum / total, 0.999999);
}

float clamp_active_left(ClampState state, int mode, float source_width, float line)
{
    float left = state.active_left;
    if (state.active_left_tracks_line > 0.5) {
        float line_width = raster_pixel_line_range(
            state.base_width, state.pattern, state.exceptions, line).y;
        left += line_width - state.base_width;
    }
    if (mode == 0) {
        left += float((int(line) * state.legacy_phase.y) % state.legacy_phase.x);
    }
    return left;
}

bool clamp_in_vertical_sync(ClampState state, int mode, float line)
{
    return line < state.vertical_sync && (mode != 0
        || line < state.active_top || line >= state.active_top + state.active_height);
}

vec2 clamp_horizontal_window(float sync, float active_left, float maximum_porch, float guard,
    bool vertical_sync, bool legacy, bool sync_measurement)
{
    if (vertical_sync != sync_measurement) {
        float end = legacy ? min(sync, max(active_left, 0.0)) : sync;
        return vec2(max(0.0, end - maximum_porch) + guard, end - guard);
    }
    return vec2(sync + guard, min(active_left - guard, sync + maximum_porch));
}

// Intersect a physical clock interval with the samples stored for this line.
vec2 clamp_sample_window(vec4 pattern, ivec2 exceptions, float line, float width_scalar,
    float base_width, float first_clock, float end_clock, bool pixel_domain)
{
    vec2 range;
    if (pixel_domain)
        range = raster_pixel_line_range(base_width, pattern, exceptions, line);
    else if (!raster_working_line_range(width_scalar, pattern, exceptions, line, range))
        return vec2(uintBitsToFloat(0x7fc00000u));
    vec2 clocks = raster_pixel_line_range(base_width, pattern, exceptions, line);
    uint nominal = uint(base_width);
    uint first_sample;
    uint end_sample;
    if (!fp32x_ceil_sum_scaled(
            uint(clocks.x), width_scalar, nominal, first_clock, first_sample)
        || !fp32x_ceil_sum_scaled(
            uint(clocks.x), width_scalar, nominal, end_clock, end_sample))
        return vec2(uintBitsToFloat(0x7fc00000u));
    float first = max(range.x, float(first_sample));
    float end = min(range.x + range.y, float(end_sample));
    return vec2(first, end);
}

float clamp_choose_sample(vec2 window, float random_value)
{
    return window.x + floor(random_value * (window.y - window.x));
}

vec2 clamp_sample_taps(vec2 window, float index, float maximum_count)
{
    float count = min(window.y - window.x, maximum_count);
    return vec2(clamp(index - floor((count - 1.0) * 0.5), window.x, window.y - count), count);
}

vec4 clamp_read_samples(sampler2D source, vec2 source_size, float packed_width,
    float data_length, vec2 taps)
{
    vec4 sum = vec4(0.0);
    for (int i = 0; i < int(taps.y); ++i)
        sum += fetch_input_sample(source, source_size, taps.x + float(i), packed_width, data_length - 1.0);
    return sum * (1.0 / taps.y);
}

bool clamp_reference(sampler2D source, vec2 source_size, float index,
    ClampState state, int mode, float source_width, uint frame, float horizontal_count,
    bool pixel_domain, bool sync_measurement, out vec4 reference)
{
    vec2 raster;
    if (pixel_domain)
        raster = raster_pixel_position(state.base_width, state.pattern, state.exceptions, index);
    else if (!raster_working_position(state.width, state.pattern, state.exceptions, index, raster))
        return false;
    float line = raster.y;
    float previous_line = line > 0.0 ? line - 1.0 : 1.0;
    float left = clamp_active_left(state, mode, source_width, line);
    float previous_left = clamp_active_left(state, mode, source_width, previous_line);
    bool v_sync = clamp_in_vertical_sync(state, mode, line);
    bool previous_v_sync = clamp_in_vertical_sync(state, mode, previous_line);
    vec2 h = clamp_horizontal_window(state.horizontal_sync, min(left, state.horizontal_porch_end),
        state.maximum_porch_clocks, state.guard_clocks, v_sync, mode == 0, sync_measurement);
    vec2 hp = clamp_horizontal_window(state.horizontal_sync, min(previous_left, state.horizontal_porch_end),
        state.maximum_porch_clocks, state.guard_clocks, previous_v_sync, mode == 0, sync_measurement);
    vec2 h_clocks = raster_pixel_line_range(
        state.base_width, state.pattern, state.exceptions, line);
    vec2 hp_clocks = raster_pixel_line_range(
        state.base_width, state.pattern, state.exceptions, previous_line);
    vec2 h_window = clamp_sample_window(state.pattern, state.exceptions, line, state.width,
        state.base_width, h.x, h.y, pixel_domain);
    vec2 hp_window = clamp_sample_window(state.pattern, state.exceptions, previous_line, state.width,
        state.base_width, hp.x, hp.y, pixel_domain);
    if (any(isnan(h_window)) || any(isnan(hp_window)))
        return false;
    h_window.y = min(h_window.y, state.data_length);
    hp_window.y = min(hp_window.y, state.data_length);
    if (h.y <= h.x || hp.y <= hp.x || h.y > h_clocks.y || hp.y > hp_clocks.y
        || h_window.y <= h_window.x || hp_window.y <= hp_window.x)
        return false;
    float h_index = clamp_choose_sample(h_window, clamp_walk(frame, uint(line) ^ 0xbb67u));
    float hp_index = clamp_choose_sample(hp_window, clamp_walk(frame, uint(previous_line) ^ 0xbb67u));
    vec4 horizontal = clamp_read_samples(source, source_size, state.packed_width, state.data_length,
        clamp_sample_taps(h_window, h_index, horizontal_count));
    vec4 horizontal_previous = clamp_read_samples(source, source_size, state.packed_width, state.data_length,
        clamp_sample_taps(hp_window, hp_index, horizontal_count));
    reference = (horizontal + horizontal_previous) * 0.5;
    return true;
}

vec4 clamp_sample_components(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass, vec4 offset_mask,
    float horizontal_count, bool pixel_domain)
{
    if ((bypass ? state.texture_fits : state.valid) < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    float x = floor(pixel.x);
    float index = floor(pixel.y) * state.packed_width + x;
    if (x >= state.packed_width || index >= state.data_length)
        return vec4(0.0);
    if (bypass)
        return fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);
    vec4 offset;
    if (!clamp_reference(source, source_size, index,
        state, mode, original_size.x, frame, horizontal_count, pixel_domain, false, offset))
        return vec4(1.0, 0.0, 1.0, 1.0);
    vec4 input_value = fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);
    return input_value - offset * offset_mask;
}

vec4 clamp_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass, bool luma_only,
    float horizontal_count, bool pixel_domain)
{
    vec4 offset_mask = luma_only ? vec4(1.0, 0.0, 0.0, 0.0) : vec4(1.0);
    return clamp_sample_components(source, source_size, pixel, state, mode, original_size,
        frame, bypass, offset_mask, horizontal_count, pixel_domain);
}

vec4 clamp_chroma_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass,
    float horizontal_count, bool pixel_domain)
{
    return clamp_sample_components(source, source_size, pixel, state, mode, original_size,
        frame, bypass, vec4(0.0, 1.0, 1.0, 0.0), horizontal_count, pixel_domain);
}

#endif  // CLAMP_RENDER_INC
