// Filename: clamp-math.inc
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

// Pure clamp arithmetic. Nothing here reads a texture or a push constant.

#include "common.inc"
#include "dsp.inc"
#include "raster-mapping.inc"
#include "random.inc"
#include "fp32x-scaling.inc"

#ifndef CLAMP_MATH_INC
#define CLAMP_MATH_INC

// Output for a texel whose clamp state or reference is rejected.
const vec4 CLAMP_DIAGNOSTIC = vec4(1.0, 0.0, 1.0, 1.0);
// Channels corrected by the RGB clamp.
const vec4 CLAMP_MASK_RGBA = vec4(1.0);
// Channels corrected by the YBR clamp; alpha passes through.
const vec4 CLAMP_MASK_YBR = vec4(1.0, 1.0, 1.0, 0.0);

// Clamp state: setup geometry and raster description for one clamp.
//
// A value of this type comes from a setup whose values the setup send accepted, so
// it carries no validity flag.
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
//   - `mode`: clamp mode; mode 0 uses the per-line phase and outside-active sync rules
//   - `horizontal_phase`: per-line phase divisor and multiplier, used in mode 0
//   - `pattern`: odd-line clocks, even-line clocks, nominal clocks, field lines
//   - `exception`: raster exception pair (line, clock delta); x == -1 selects uniform geometry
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
    int mode;
    ivec2 horizontal_phase;
    vec4 pattern;
    ivec2 exception;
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
//   - `state`: clamp state; `state.mode` 0 adds the per-line phase offset
//   - `line`: zero-based raster line
//
// Returns: active left clock, including line-width tracking and phase
float clamp_active_left(ClampState state, float line)
{
    float left = state.active_left;
    if (state.active_left_tracks_line > 0.5) {
        float line_width = raster_pixel_line_range(
            state.base_width, state.pattern, state.exception, line).y;
        left += line_width - state.base_width;
    }
    if (state.mode == 0) {
        left += float((int(line) * state.horizontal_phase.y) % state.horizontal_phase.x);
    }
    return left;
}

// Tests whether a line lies in vertical sync.
//
// Parameters:
//   - `state`: clamp state; in mode 0 only lines outside the active picture count
//   - `line`: zero-based raster line
//
// Returns: true when the line is in vertical sync
bool clamp_in_vertical_sync(ClampState state, float line)
{
    return line < state.vertical_sync && (state.mode != 0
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
//
// Returns: vec2(start, end) in clocks; end may be below start for an empty window
vec2 clamp_horizontal_window(float sync, float active_left, float maximum_porch, float guard,
    bool vertical_sync, bool unprofiled)
{
    if (vertical_sync) {
        float end = unprofiled ? min(sync, max(active_left, 0.0)) : sync;
        return vec2(max(0.0, end - maximum_porch) + guard, end - guard);
    }
    return vec2(sync + guard, min(active_left - guard, sync + maximum_porch));
}

// Pixel-domain sample range of one raster line.
//
// Parameters:
//   - `state`: clamp state; uses `base_width`, `pattern` and `exception`
//   - `line`: zero-based raster line
//
// Returns: vec2(first sample, count) of the line
vec2 clamp_pixel_line_range(ClampState state, float line)
{
    return raster_pixel_line_range(state.base_width, state.pattern, state.exception, line);
}

// Working-domain sample range of one raster line.
//
// Parameters:
//   - `state`: clamp state; uses `width`, `pattern` and `exception`
//   - `line`: zero-based raster line
//   - `range`: receives vec2(first sample, count) for the line
//
// Returns: false when the range cannot be computed; `range` is then unset
bool clamp_working_line_range(ClampState state, float line, out vec2 range)
{
    return raster_working_line_range(state.width, state.pattern, state.exception, line, range);
}

// Line whose samples form the previous half of the clamp reference. Line 0 uses line 1.
//
// Parameters:
//   - `line`: zero-based raster line
//
// Returns: the previous line index
float clamp_previous_line(float line)
{
    return line > 0.0 ? line - 1.0 : 1.0;
}

// Intersects a physical clock interval with the samples stored for one line.
//
// Parameters:
//   - `pattern`, `exception`: raster description of the setup
//   - `line`: zero-based raster line
//   - `width_scalar`: working-domain width, used to scale clocks to samples
//   - `base_width`: nominal pixel clocks per line
//   - `first_clock`, `end_clock`: clock interval relative to the line start
//   - `sample_range`: vec2(first sample, count) of the line, from `clamp_pixel_line_range` or `clamp_working_line_range`
//   - `data_length`: count of stored samples; the window never extends past it
//   - `window`: receives vec2(first, end) sample indices; NaN when the clocks cannot be mapped
//
// Returns: true when the window is not empty
bool clamp_sample_window(vec4 pattern, ivec2 exception, float line, float width_scalar,
    float base_width, float first_clock, float end_clock, vec2 sample_range,
    float data_length, out vec2 window)
{
    vec2 clocks = raster_pixel_line_range(base_width, pattern, exception, line);
    uint nominal = uint(base_width);
    uint first_sample;
    uint end_sample;
    if (!fp32x_ceil_sum_scaled(
            uint(clocks.x), width_scalar, nominal, first_clock, first_sample)
        || !fp32x_ceil_sum_scaled(
            uint(clocks.x), width_scalar, nominal, end_clock, end_sample)) {
        window = vec2(uintBitsToFloat(0x7fc00000u));
        return false;
    }
    float first = max(sample_range.x, float(first_sample));
    float end = min(min(sample_range.x + sample_range.y, float(end_sample)), data_length);
    window = vec2(first, end);
    return end > first;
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

// Window and taps for one line of the clamp reference.
//
// Parameters:
//   - `state`: clamp state
//   - `line`: zero-based raster line
//   - `sample_range`: vec2(first sample, count) of the line, from `clamp_pixel_line_range` or `clamp_working_line_range`
//   - `frame`: frame counter for the sample walk
//   - `horizontal_count`: maximum taps per line
//   - `window`: receives the validated sample window
//   - `taps`: receives vec2(first tap, tap count)
//
// Returns: false when the line's clock window or sample window is rejected; no taps are
// valid then
bool clamp_line_taps(ClampState state, float line, vec2 sample_range, uint frame,
    float horizontal_count, out vec2 window, out vec2 taps)
{
    float left = clamp_active_left(state, line);
    bool vertical_sync = clamp_in_vertical_sync(state, line);
    vec2 clocks = clamp_horizontal_window(state.horizontal_sync,
        min(left, state.horizontal_porch_end), state.maximum_porch_clocks, state.guard_clocks,
        vertical_sync, state.mode == 0);
    vec2 line_clocks = raster_pixel_line_range(state.base_width, state.pattern, state.exception, line);
    if (clocks.y <= clocks.x || clocks.y > line_clocks.y)
        return false;
    if (!clamp_sample_window(state.pattern, state.exception, line, state.width, state.base_width,
            clocks.x, clocks.y, sample_range, state.data_length, window))
        return false;
    float chosen = clamp_choose_sample(window, clamp_walk(frame, uint(line) ^ 0xbb67u));
    taps = clamp_sample_taps(window, chosen, horizontal_count);
    return true;
}

// Stored-data index of the output pixel.
//
// Parameters:
//   - `storage`: packed layout from the validated setup
//   - `pixel`: output pixel coordinate in the packed texture
//   - `index`: receives the packed sample index
//
// Returns: false outside the stored data (past the packed width, past the data length, or
// at a negative coordinate); `index` is then unset
bool clamp_output_index(DSPStorage storage, vec2 pixel, out int index)
{
    int x = int(floor(pixel.x));
    int y = int(floor(pixel.y));
    if (x < 0 || y < 0 || x >= storage.packed_width)
        return false;
    index = y * storage.packed_width + x;
    return index < storage.data_length;
}

// Rounds and bounds a debug tap count.
//
// Parameters:
//   - `requested`: requested tap count, possibly fractional
//
// Returns: whole tap count in [1, 32]
float clamp_horizontal_count(float requested)
{
    return clamp(floor(requested + 0.5), 1.0, 32.0);
}

#endif  // CLAMP_MATH_INC
