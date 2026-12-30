// Filename: clamp-timing.inc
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

#include "clamp-math.inc"
#include "dsp.inc"
#include "contract-storage.inc"
#include "cfetch-timing.inc"
#include "cfetch-display-clamp-setup.inc"
#include "contract-storage-api.inc"
#include "timing-raster.inc"

#ifndef CLAMP_TIMING_INC
#define CLAMP_TIMING_INC

// Boundary: builds a clamp state from Timing values, checking each input once.
//
// Parameters:
//   - `timing`: frame timing state; `timing.mode` selects the clamp mode
//   - `width`: working-domain samples per line, or the pixel width in the pixel domain
//   - `geometry`: vec3(data length, packed width, clock factor)
//   - `sync`: vec2(horizontal, vertical) sync dimensions from the Timing profile
//   - `porch_end`: end of the usable back porch in clocks
//   - `pixel_rate`: pixel clock rate in hertz
//   - `guard_clocks`: margin kept clear at each window edge
//   - `state`: receives the clamp state when the inputs are valid
//
// Returns: false when an input is out of range; `state` is then unset
bool clamp_state_from_timing(FrameHState timing, float width, vec3 geometry,
    vec2 sync, float porch_end, float pixel_rate, float guard_clocks,
    out ClampState state)
{
    float base_width = timing.width;
    if (timing.mode < 0 || !(width > 0.0) || isinf(width)
        || !(base_width > 0.0 && base_width < 2147483648.0)
        || !(geometry.x >= 1.0 && geometry.x < 2147483648.0)
        || !(geometry.y > 0.0) || isinf(geometry.y)
        || !(geometry.z > 0.0) || isinf(geometry.z)
        || !(pixel_rate > 0.0) || isinf(pixel_rate)
        || any(isnan(timing.placement)) || any(isinf(timing.placement))
        || any(isnan(sync)) || any(isinf(sync)) || isnan(porch_end) || isinf(porch_end)
        || !(timing.factor >= 1.0 && timing.factor < 2147483648.0)
        || timing.exception.x < -1 || (timing.exception.x <= 0 && timing.exception.y != 0))
        return false;

    state.width = width;
    state.base_width = base_width;
    state.data_length = geometry.x;
    state.packed_width = geometry.y;
    state.clock_factor = timing.factor;
    state.active_left_tracks_line = timing.placement.w;
    state.active_left = timing.placement.x;
    state.active_top = timing.placement.y;
    state.active_height = timing.placement.z;
    state.horizontal_sync = timing.mode == 0 ? base_width * 0.07 : sync.x;
    state.vertical_sync = timing.mode == 0 ? ceil(timing.height * 0.07) : sync.y;
    state.horizontal_porch_end = porch_end;
    state.maximum_porch_clocks = pixel_rate * 6.0e-6;
    state.guard_clocks = guard_clocks;
    state.mode = timing.mode;
    state.pattern = timing.pattern;
    state.exception = timing.exception;

    int factor = max(int(floor(state.clock_factor + 0.5)), 1);
    state.horizontal_phase = ivec2(factor, int(floor(base_width + 0.5)) % factor);
    return true;
}

// Whole number in [lower, 2^31), as the integer conversions in the clamp require.
//
// Parameters:
//   - `value`: value to test
//   - `lower`: smallest accepted value
//
// Returns: true when `value` is a whole number from `lower` up to 2^31
bool clamp_whole_at_least(float value, float lower)
{
    return value >= lower && value < 2147483648.0 && value == floor(value);
}

// Boundary: builds a clamp state from the seven setup records, checking each value once.
//
// Integral values are required where the clamp converts them to integers: mode, base
// width, data length, packed width, clock factor, horizontal phase, and the raster
// exception. The exception follows the Timing rule: a pair with x <= 0 needs y == 0.
// Widths and porch values are only required to be finite and positive, since the
// working width is fractional.
//
// Parameters:
//   - `records`: setup records 0 to 6 as read by the `cfetch_display_clamp_setup_*` accessors
//   - `state`: receives the clamp state when every value is valid
//
// Returns: false when a value is non-finite, fractional where a whole number is needed, or
// out of range; `state` is then unset
bool clamp_state_from_records(in vec4 records[7], out ClampState state)
{
    vec4 frame = records[0];
    vec4 dimensions = records[1];
    vec4 active_data = records[2];
    vec4 limits = records[3];
    vec4 pattern = records[4];
    vec4 raster = records[5];
    vec4 horizontal_phase = records[6];
    if (!clamp_whole_at_least(frame.y, 0.0)
        || !(frame.z > 0.0 && frame.z < 2147483648.0)
        || !clamp_whole_at_least(frame.w, 1.0)
        || !clamp_whole_at_least(dimensions.x, 1.0)
        || !clamp_whole_at_least(dimensions.y, 1.0)
        || !clamp_whole_at_least(dimensions.z, 1.0)
        || !clamp_whole_at_least(horizontal_phase.x, 1.0)
        || !clamp_whole_at_least(horizontal_phase.y, 0.0)
        || horizontal_phase.y >= horizontal_phase.x
        || !clamp_whole_at_least(raster.x, -1.0)
        || raster.y != floor(raster.y)
        || (raster.x <= 0.0 && raster.y != 0.0)
        || any(isnan(frame)) || any(isinf(frame))
        || any(isnan(dimensions)) || any(isinf(dimensions))
        || any(isnan(active_data)) || any(isinf(active_data))
        || any(isnan(limits)) || any(isinf(limits))
        || any(isnan(pattern)) || any(isinf(pattern))
        || any(isnan(raster)) || any(isinf(raster))
        || any(isnan(horizontal_phase)) || any(isinf(horizontal_phase)))
        return false;

    state.width = frame.z;
    state.base_width = frame.w;
    state.data_length = dimensions.x;
    state.packed_width = dimensions.y;
    state.clock_factor = dimensions.z;
    state.active_left_tracks_line = dimensions.w;
    state.active_left = active_data.x;
    state.active_top = active_data.y;
    state.active_height = active_data.z;
    state.horizontal_sync = active_data.w;
    state.vertical_sync = limits.x;
    state.horizontal_porch_end = limits.y;
    state.maximum_porch_clocks = limits.z;
    state.guard_clocks = limits.w;
    state.mode = int(frame.y);
    state.horizontal_phase = ivec2(horizontal_phase.xy);
    state.pattern = pattern;
    state.exception = ivec2(raster.xy);
    return true;
}

// Boundary: packed layout of a validated clamp state, checked against both textures.
//
// The integers round the float values with the rounding that `fetch_input_sample` uses,
// so a sample index selects the same texel as before. Validated setup values are integral,
// so the rounding does not change them.
//
// Parameters:
//   - `state`: validated clamp state
//   - `source_size`, `output_size`: sizes of the sampled and the output textures
//   - `storage`: receives the packed layout when both textures hold the stored data
//
// Returns: false when either texture cannot hold the stored data
bool clamp_storage(ClampState state, vec2 source_size, vec2 output_size, out DSPStorage storage)
{
    if (!contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
        || !contract_pixel_texture_fits(output_size, state.data_length, state.packed_width))
        return false;
    storage.size = ivec2(source_size);
    storage.packed_width = max(int(state.packed_width + 0.5), 1);
    storage.data_length = max(int(state.data_length + 0.5), 1);
    return true;
}

// Boundary: reads and validates the clamp setup texture, then the packed layout.
//
// Parameters:
//   - `setup`, `setup_size`: setup texture and its size
//   - `source_size`, `output_size`: sizes of the sampled and the output textures
//   - `state`: receives the clamp state when the setup is valid
//   - `storage`: receives the packed layout when the textures hold the stored data
//
// Returns: false when the setup or the textures are invalid; `state` and `storage` are then unset
bool clamp_read_setup(sampler2D setup, vec2 setup_size, vec2 source_size, vec2 output_size,
    out ClampState state, out DSPStorage storage)
{
    if (!cfetch_display_clamp_setup_valid(setup, setup_size))
        return false;
    vec4 records[7];
    records[0] = cfetch_display_clamp_setup_frame(setup);
    records[1] = cfetch_display_clamp_setup_dimensions(setup);
    records[2] = cfetch_display_clamp_setup_active(setup);
    records[3] = cfetch_display_clamp_setup_limits(setup);
    records[4] = cfetch_display_clamp_setup_pattern(setup);
    records[5] = cfetch_display_clamp_setup_raster(setup);
    records[6] = cfetch_display_clamp_setup_horizontal_phase(setup);
    return clamp_state_from_records(records, state)
        && clamp_storage(state, source_size, output_size, storage);
}

#endif  // CLAMP_TIMING_INC
