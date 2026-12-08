// Filename: clamp.inc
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
#include "contract.inc"
#include "timing-profiles.inc"
#include "raster-mapping.inc"
#include "random.inc"

#ifndef CLAMP_INC
#define CLAMP_INC

struct ClampState {
    double width;
    float base_width;
    float data_length;
    float packed_width;
    float previous_length;
    float previous_packed_width;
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
    vec4 previous_pattern;
    ivec2 previous_exceptions;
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

float clamp_active_left_raster(ClampState state, int mode, float source_width, float line,
    vec4 pattern, ivec2 exceptions)
{
    float left = state.active_left;
    if (state.active_left_tracks_line > 0.5) {
        float line_width = raster_line_range(pattern, exceptions, line, double(state.base_width)).y;
        left = timing_profile_active_left(mode, line_width, source_width, state.clock_factor, left);
    }
    if (mode == 0) {
        left += float((int(line) * state.legacy_phase.y) % state.legacy_phase.x);
    }
    return left;
}

float clamp_active_left(ClampState state, int mode, float source_width, float line)
{
    return clamp_active_left_raster(state, mode, source_width, line, state.pattern, state.exceptions);
}

bool clamp_in_vertical_sync(ClampState state, int mode, float line)
{
    return line < state.vertical_sync && (mode != 0
        || line < state.active_top || line >= state.active_top + state.active_height);
}

vec2 clamp_horizontal_window(float sync, float active_left, float maximum_porch, float guard,
    bool vertical_sync, bool legacy)
{
    if (vertical_sync) {
        float end = legacy ? min(sync, max(active_left, 0.0)) : sync;
        return vec2(max(0.0, end - maximum_porch) + guard, end - guard);
    }
    return vec2(sync + guard, min(active_left - guard, sync + maximum_porch));
}

// Intersect a physical clock interval with the samples stored for this line.
vec2 clamp_sample_window(vec4 pattern, ivec2 exceptions, float line, double width,
    float base_width, float first_clock, float end_clock)
{
    vec2 range = raster_line_range(pattern, exceptions, line, width);
    vec2 clocks = raster_line_range(pattern, exceptions, line, double(base_width));
    double start = double(clocks.x) * width / double(base_width);
    float first = max(range.x, float(ceil(start + double(first_clock) * width / double(base_width))));
    float end = min(range.x + range.y, float(ceil(start + double(end_clock) * width / double(base_width))));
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

ClampState clamp_state(int mode, vec2 original_size, vec2 source_size, vec2 output_size,
    uint frame, float field_odd, float working_fs)
{
    ClampState state;
    state.base_width = contract_frame_width(mode);
    state.width = contract_working_frame_width(mode, working_fs);
    float height = contract_frame_height(mode, original_size.y, frame, field_odd);
    state.data_length = timing_profile_storage_length(mode, original_size.y, frame, field_odd,
        state.width, contract_data_length(state.width, height));
    state.packed_width = contract_pixel_packed_width(state.data_length);
    uint previous_frame = frame > 0u ? frame - 1u : 0u;
    float previous_height = contract_frame_height(mode, original_size.y, previous_frame, field_odd);
    state.previous_length = timing_profile_storage_length(mode, original_size.y, previous_frame, field_odd,
        state.width, contract_data_length(state.width, previous_height));
    state.previous_packed_width = contract_pixel_packed_width(state.previous_length);
    timing_profile_raster_descriptor(mode, original_size.y, frame, field_odd, state.pattern, state.exceptions);
    timing_profile_raster_descriptor(mode, original_size.y, previous_frame, field_odd,
        state.previous_pattern, state.previous_exceptions);

    state.clock_factor = timing_profile_clock_factor(mode, original_size.x);
    state.active_left_tracks_line = timing_profile_active_left_tracks_line(mode, 0.0);
    int factor = max(int(floor(state.clock_factor + 0.5)), 1);
    state.legacy_phase = ivec2(factor, int(floor(state.base_width + 0.5)) % factor);
    float legacy_left = (state.base_width - original_size.x * state.clock_factor) * 0.5;
    state.active_left = timing_profile_left_blank_cycles(mode, legacy_left);
    state.active_left = timing_profile_active_left(mode, state.base_width, original_size.x,
        state.clock_factor, state.active_left);
    float interlaced = contract_is_interlaced(mode, original_size.y);
    float parity = interlaced > 0.5 ? contract_field_parity(mode, frame, field_odd) : 0.0;
    float active_height = interlaced > 0.5 ? max(floor((original_size.y - parity + 1.0) * 0.5), 0.0) : original_size.y;
    float top = timing_profile_top_blank_lines(mode, floor((ceil(height) - active_height) * 0.5));
    state.active_top = timing_profile_active_top(mode, active_height, top);
    state.active_height = active_height;
    state.vertical_sync = timing_profile_vertical_sync_lines(mode, ceil(height * 0.07));
    state.horizontal_sync = timing_profile_horizontal_sync_cycles(mode, state.base_width * 0.07);
    state.horizontal_porch_end = timing_profile_horizontal_clamp_porch_end(mode, state.base_width);
    state.maximum_porch_clocks = contract_fs_original(mode) * 6.0e-6;
    state.guard_clocks = working_fs > 0.0 ? contract_fs_original(mode) * 0.1e-6 : 8.0;
    state.texture_fits = contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
        && contract_pixel_texture_fits(output_size, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.valid = state.texture_fits > 0.5 && state.width > 0.0lf
        && state.exceptions.x >= -1 && state.previous_exceptions.x >= -1 ? 1.0 : 0.0;
    return state;
}

vec4 clamp_read_samples(sampler2D source, vec2 source_size, float packed_width,
    float data_length, vec2 taps)
{
    vec4 sum = vec4(0.0);
    for (int i = 0; i < int(taps.y); ++i)
        sum += fetch_input_sample(source, source_size, taps.x + float(i), packed_width, data_length - 1.0);
    return sum * (1.0 / taps.y);
}

vec4 clamp_horizontal_sample(sampler2D source, sampler2D previous, vec2 source_size, vec2 previous_size,
    ClampState state, int mode, float source_width, uint frame, float line, float index,
    vec2 window, vec2 clocks, float maximum_count)
{
    vec4 current = clamp_read_samples(source, source_size, state.packed_width, state.data_length,
        clamp_sample_taps(window, index, maximum_count));
    if (frame == 0u)
        return current;

    float left = clamp_active_left_raster(state, mode, source_width, line,
        state.previous_pattern, state.previous_exceptions);
    bool v_sync = clamp_in_vertical_sync(state, mode, line);
    vec2 previous_h = clamp_horizontal_window(state.horizontal_sync, min(left, state.horizontal_porch_end),
        state.maximum_porch_clocks, state.guard_clocks, v_sync, mode == 0);
    vec2 previous_clocks = raster_line_range(state.previous_pattern, state.previous_exceptions,
        line, double(state.base_width));
    vec2 previous_window = clamp_sample_window(state.previous_pattern, state.previous_exceptions, line,
        state.width, state.base_width, previous_h.x, previous_h.y);
    previous_window.y = min(previous_window.y, state.previous_length);
    double sample_clock = double(index) * double(state.base_width) / state.width - double(clocks.x);
    if (previous_h.y <= previous_h.x || previous_h.y > previous_clocks.y || previous_window.y <= previous_window.x
        || sample_clock < double(previous_h.x) || sample_clock >= double(previous_h.y))
        return current;
    float previous_index = float(ceil(double(index) + (double(previous_clocks.x) - double(clocks.x))
        * state.width / double(state.base_width)));
    if (previous_index < previous_window.x || previous_index >= previous_window.y)
        return current;
    vec4 history = clamp_read_samples(previous, previous_size, state.previous_packed_width,
        state.previous_length, clamp_sample_taps(previous_window, previous_index, maximum_count));
    return (current + history) * 0.5;
}

vec4 clamp_sample(sampler2D source, sampler2D previous, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass, bool luma_only,
    float horizontal_count)
{
    if ((bypass ? state.texture_fits : state.valid) < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    float x = floor(pixel.x);
    float index = floor(pixel.y) * state.packed_width + x;
    if (x >= state.packed_width || index >= state.data_length)
        return vec4(0.0);
    if (bypass)
        return fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);
    vec2 raster = raster_position(state.pattern, state.exceptions, index, state.width);
    float line = raster.y;
    float previous_line = line > 0.0 ? line - 1.0 : 1.0;
    float left = clamp_active_left(state, mode, original_size.x, line);
    float previous_left = clamp_active_left(state, mode, original_size.x, previous_line);
    bool v_sync = clamp_in_vertical_sync(state, mode, line);
    bool previous_v_sync = clamp_in_vertical_sync(state, mode, previous_line);
    vec2 h = clamp_horizontal_window(state.horizontal_sync, min(left, state.horizontal_porch_end),
        state.maximum_porch_clocks, state.guard_clocks, v_sync, mode == 0);
    vec2 hp = clamp_horizontal_window(state.horizontal_sync, min(previous_left, state.horizontal_porch_end),
        state.maximum_porch_clocks, state.guard_clocks, previous_v_sync, mode == 0);
    vec2 h_clocks = raster_line_range(state.pattern, state.exceptions, line, double(state.base_width));
    vec2 hp_clocks = raster_line_range(state.pattern, state.exceptions, previous_line, double(state.base_width));
    vec2 h_window = clamp_sample_window(state.pattern, state.exceptions, line, state.width,
        state.base_width, h.x, h.y);
    vec2 hp_window = clamp_sample_window(state.pattern, state.exceptions, previous_line, state.width,
        state.base_width, hp.x, hp.y);
    h_window.y = min(h_window.y, state.data_length);
    hp_window.y = min(hp_window.y, state.data_length);
    vec2 previous_size = vec2(textureSize(previous, 0));
    if (h.y <= h.x || hp.y <= hp.x || h.y > h_clocks.y || hp.y > hp_clocks.y
        || h_window.y <= h_window.x || hp_window.y <= hp_window.x ||
        (frame > 0u && !contract_pixel_texture_fits(previous_size,
            state.previous_length, state.previous_packed_width)))
        return vec4(1.0, 0.0, 1.0, 1.0);
    float h_index = clamp_choose_sample(h_window, clamp_walk(frame, uint(line) ^ 0xbb67u));
    float hp_index = clamp_choose_sample(hp_window, clamp_walk(frame, uint(previous_line) ^ 0xbb67u));
    vec4 horizontal = clamp_horizontal_sample(source, previous, source_size, previous_size, state, mode,
        original_size.x, frame, line, h_index, h_window, h_clocks, horizontal_count);
    vec4 horizontal_previous = clamp_horizontal_sample(source, previous, source_size, previous_size, state, mode,
        original_size.x, frame, previous_line, hp_index, hp_window, hp_clocks, horizontal_count);
    vec4 input_value = fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);
    vec4 offset = (horizontal + horizontal_previous) * 0.5;
    return luma_only ? vec4(input_value.r - offset.r, input_value.gba) : input_value - offset;
}

#endif  // CLAMP_INC
