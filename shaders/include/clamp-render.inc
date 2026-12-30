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
// Include guard for the clamp renderer.
// Its dependencies are included above the guard.
#define CLAMP_RENDER_INC

// Clamp state: setup geometry and raster description for one clamp.
//
// Fields:
//   - `width`: working-domain samples per line
//   - `base_width`: nominal pixel clocks per line
//   - `data_length`: count of stored samples in the packed data
//   - `packed_width`: stored samples per packed texture row
//   - `clock_factor`: horizontal clock scale factor from the timing profile
//   - `active_left_tracks_line`: nonzero when the active start follows each line's clock width
//   - `active_left`: clock of the first active sample
//   - `active_top`, `active_height`: active-picture line range
//   - `horizontal_sync`: end of horizontal sync in clocks
//   - `vertical_sync`: number of lines in vertical sync
//   - `horizontal_porch_end`: end of the usable back porch in clocks
//   - `maximum_porch_clocks`: widest porch window the clamp may use
//   - `guard_clocks`: margin kept clear at each window edge
//   - `texture_fits`, `valid`: setup checks; 1.0 when satisfied
//   - `horizontal_phase`: per-line phase divisor and multiplier, used in mode 0
//   - `pattern`: odd-line clocks, even-line clocks, nominal clocks, field lines
//   - `exceptions`: exception span start and count; x == -1 selects uniform geometry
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
    ivec2 horizontal_phase;
    vec4 pattern;
    ivec2 exceptions;
};

// Deterministic low-pass noise used to choose clamp samples.
// The result is a weighted average of hashes over the last eight frames,
// with weights 0.75^i.
//
// Parameters:
//   - `frame`: current frame counter
//   - `stream`: stream salt, usually a line number xor a constant
//
// Returns: value in [0, 0.999999]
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

// Active picture start clock for one raster line.
//
// Parameters:
//   - `state`: clamp state
//   - `mode`: clamp mode; mode 0 adds the per-line phase offset
//   - `source_width`: not used by this calculation; kept for the call contract
//   - `line`: zero-based raster line
//
// Returns: active left clock, including line-width tracking and phase
float clamp_active_left(ClampState state, int mode, float source_width, float line)
{
    float left = state.active_left;
    if (state.active_left_tracks_line > 0.5) {
        float line_width = raster_pixel_line_range(
            state.base_width, state.pattern, state.exceptions, line).y;
        left += line_width - state.base_width;
    }
    if (mode == 0) {
        left += float((int(line) * state.horizontal_phase.y) % state.horizontal_phase.x);
    }
    return left;
}

// Tests whether a line lies in vertical sync.
//
// Parameters:
//   - `state`: clamp state
//   - `mode`: in mode 0 only lines outside the active picture count
//   - `line`: zero-based raster line
//
// Returns: true when the line is in vertical sync
bool clamp_in_vertical_sync(ClampState state, int mode, float line)
{
    return line < state.vertical_sync && (mode != 0
        || line < state.active_top || line >= state.active_top + state.active_height);
}

// Horizontal clamp window in clocks.
//
// Parameters:
//   - `sync`: end of horizontal sync
//   - `active_left`: active start clock
//   - `maximum_porch`: widest allowed porch
//   - `guard`: margin kept clear at each edge
//   - `vertical_sync`: the line is in vertical sync
//   - `unprofiled`: limits the window end to the active start
//   - `sync_measurement`: selects the sync measurement window instead of the porch
//
// Returns: vec2(start, end) in clocks; end may be below start for an empty window
vec2 clamp_horizontal_window(float sync, float active_left, float maximum_porch, float guard,
    bool vertical_sync, bool unprofiled, bool sync_measurement)
{
    if (vertical_sync != sync_measurement) {
        float end = unprofiled ? min(sync, max(active_left, 0.0)) : sync;
        return vec2(max(0.0, end - maximum_porch) + guard, end - guard);
    }
    return vec2(sync + guard, min(active_left - guard, sync + maximum_porch));
}

// Intersects a physical clock interval with the samples stored for one line.
//
// Parameters:
//   - `pattern`, `exceptions`: raster description of the setup
//   - `line`: zero-based raster line
//   - `width_scalar`: working-domain width, used when pixel_domain is false
//   - `base_width`: nominal pixel clocks per line
//   - `first_clock`, `end_clock`: clock interval relative to the line start
//   - `pixel_domain`: true to use pixel-domain line ranges
//
// Returns: vec2(first, end) sample indices; both NaN when the interval cannot be mapped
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

// Picks one sample from a window using a uniform random value.
//
// Parameters:
//   - `window`: first and end sample indices
//   - `random_value`: value in [0, 1)
//
// Returns: sample index within the window
float clamp_choose_sample(vec2 window, float random_value)
{
    return window.x + floor(random_value * (window.y - window.x));
}

// Chooses a centred run of taps inside a window.
//
// Parameters:
//   - `window`: first and end sample indices
//   - `index`: chosen centre sample
//   - `maximum_count`: largest tap count
//
// Returns: vec2(first tap, tap count), with the run kept inside the window
vec2 clamp_sample_taps(vec2 window, float index, float maximum_count)
{
    float count = min(window.y - window.x, maximum_count);
    return vec2(clamp(index - floor((count - 1.0) * 0.5), window.x, window.y - count), count);
}

// Averages consecutive stored samples. Reads the source texture.
//
// Parameters:
//   - `source`, `source_size`: packed sample texture and its size
//   - `packed_width`, `data_length`: packed layout
//   - `taps`: vec2(first sample, count)
//
// Returns: mean of the tapped samples
vec4 clamp_read_samples(sampler2D source, vec2 source_size, float packed_width,
    float data_length, vec2 taps)
{
    vec4 sum = vec4(0.0);
    for (int i = 0; i < int(taps.y); ++i)
        sum += fetch_input_sample(source, source_size, taps.x + float(i), packed_width, data_length - 1.0);
    return sum * (1.0 / taps.y);
}

// Computes the clamp reference from the current and previous line windows.
// Reads the source texture.
//
// Parameters:
//   - `source`, `source_size`: packed sample texture and its size
//   - `index`: packed sample index being corrected
//   - `state`, `mode`: clamp state and mode
//   - `source_width`: working width of the source
//   - `frame`: frame counter for the sample walk
//   - `horizontal_count`: maximum taps per line
//   - `pixel_domain`: the index is a pixel-domain index
//   - `sync_measurement`: measure the sync interval instead of the porch
//   - `reference`: receives the average of both lines
//
// Returns: true when the reference is valid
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

// Removes the clamp reference from the channels selected by a mask.
//
// Parameters:
//   - `source`, `source_size`: packed sample texture and its size
//   - `pixel`: output pixel coordinate
//   - `state`, `mode`: clamp state and mode
//   - `original_size`: source size used for the working width
//   - `frame`: frame counter for the sample walk
//   - `bypass`: return the unmodified stored sample
//   - `offset_mask`: per-channel mask; 1 subtracts the reference
//   - `horizontal_count`: maximum taps per line
//   - `pixel_domain`: the pixel is a pixel-domain coordinate
//
// Returns: corrected sample; magenta when the setup is invalid; zero past the data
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

// Removes the DC offset from all four channels.
//
// Parameters: as for `clamp_sample_components`, without the channel mask.
//
// Returns: corrected sample with alpha included
vec4 clamp_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass,
    float horizontal_count, bool pixel_domain)
{
    return clamp_sample_components(source, source_size, pixel, state, mode, original_size,
        frame, bypass, vec4(1.0), horizontal_count, pixel_domain);
}

// Removes the DC offset from luma, B-Y and R-Y; alpha passes through.
//
// Parameters: as for `clamp_sample_components`, without the channel mask.
//
// Returns: corrected sample with alpha unchanged
vec4 clamp_ybr_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass,
    float horizontal_count, bool pixel_domain)
{
    return clamp_sample_components(source, source_size, pixel, state, mode, original_size,
        frame, bypass, vec4(1.0, 1.0, 1.0, 0.0), horizontal_count, pixel_domain);
}

#endif  // CLAMP_RENDER_INC
