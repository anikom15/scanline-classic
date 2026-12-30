#version 450
#extension GL_GOOGLE_include_directive : require

// Harness for the clamp helpers that need a full state. Each output texel evaluates one
// record of 32 words: an operation code followed by 31 float arguments. Integers and
// booleans are passed as exact floats.
//
// State arguments 1 to 22, in order: width, base_width, data_length, packed_width,
// horizontal_sync, maximum_porch_clocks, guard_clocks, horizontal_porch_end,
// active_left, active_left_tracks_line, active_top, active_height, vertical_sync, mode,
// horizontal_phase.x, horizontal_phase.y, pattern.x..w, exception.x, exception.y.
//
// Operation arguments follow from 23. Each output is vec4(...) and a rejected case is
// marked by a -1 in the first channel, or by a zero flag where the result is a flag.
#define FRAMEH_STATE_DATA_ONLY
#include "clamp-timing.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;

// Output marking a rejected case whose values are not defined.
const float REJECTED = -1.0;

uint current_base;

// Argument `index` of the current record.
float a(uint index)
{
    return uintBitsToFloat(input_data.words[current_base + index]);
}

// Clamp state from state arguments 1 to 22.
ClampState state_from_arguments()
{
    ClampState state;
    state.width = a(1u);
    state.base_width = a(2u);
    state.data_length = a(3u);
    state.packed_width = a(4u);
    state.clock_factor = 0.0;
    state.horizontal_sync = a(5u);
    state.maximum_porch_clocks = a(6u);
    state.guard_clocks = a(7u);
    state.horizontal_porch_end = a(8u);
    state.active_left = a(9u);
    state.active_left_tracks_line = a(10u);
    state.active_top = a(11u);
    state.active_height = a(12u);
    state.vertical_sync = a(13u);
    state.mode = int(a(14u));
    state.horizontal_phase = ivec2(int(a(15u)), int(a(16u)));
    state.pattern = vec4(a(17u), a(18u), a(19u), a(20u));
    state.exception = ivec2(int(a(21u)), int(a(22u)));
    return state;
}

void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    current_base = record * 32u;
    uint operation = uint(a(0u));
    result = vec4(0.0);
    if (operation == 10u) {
        // clamp_sample_range: line 23, pixel-domain flag 24. Output: range.x, range.y, ok.
        ClampState state = state_from_arguments();
        vec2 range = vec2(0.0);
        bool ok = clamp_sample_range(state, a(23u), a(24u) != 0.0, range);
        result = vec4(range, ok ? 1.0 : 0.0, 0.0);
    } else if (operation == 11u) {
        // clamp_line_taps: line 23, range start 24, range count 25, frame 26, count 27.
        // Output: window.x, window.y, taps.x, taps.y, or REJECTED.
        ClampState state = state_from_arguments();
        vec2 window = vec2(0.0);
        vec2 taps = vec2(0.0);
        bool ok = clamp_line_taps(state, a(23u), vec2(a(24u), a(25u)), uint(a(26u)), a(27u),
            window, taps);
        result = ok ? vec4(window, taps) : vec4(REJECTED);
    } else if (operation == 12u) {
        // clamp_output_index: pixel x 23, pixel y 24. Output: index, ok.
        DSPStorage storage;
        storage.size = ivec2(0);
        storage.packed_width = int(a(4u));
        storage.data_length = int(a(3u));
        int index = -1;
        bool ok = clamp_output_index(storage, vec2(a(23u), a(24u)), index);
        result = vec4(ok ? float(index) : REJECTED, ok ? 1.0 : 0.0, 0.0, 0.0);
    } else if (operation == 13u) {
        // clamp_horizontal_count: raw count 23. Output: count.
        result = vec4(clamp_horizontal_count(a(23u)), 0.0, 0.0, 0.0);
    } else if (operation == 14u) {
        // clamp_state_from_records: arguments 1 to 28 are records 0 to 6, four values each.
        // Output: ok, mode, width, data_length.
        vec4 records[7];
        for (int i = 0; i < 7; ++i) {
            uint first = uint(4 * i) + 1u;
            records[i] = vec4(a(first), a(first + 1u), a(first + 2u), a(first + 3u));
        }
        ClampState state;
        bool ok = clamp_state_from_records(records, state);
        result = ok ? vec4(1.0, float(state.mode), state.width, state.data_length) : vec4(0.0);
    } else if (operation == 15u) {
        // clamp_storage: state arguments 1 to 22, source size 23 and 24, output size 25 and 26.
        // Output: ok, packed width, data length.
        ClampState state = state_from_arguments();
        DSPStorage storage;
        bool ok = clamp_storage(state, vec2(a(23u), a(24u)), vec2(a(25u), a(26u)), storage);
        result = ok ? vec4(1.0, float(storage.packed_width), float(storage.data_length), 0.0)
            : vec4(0.0);
    }
}
