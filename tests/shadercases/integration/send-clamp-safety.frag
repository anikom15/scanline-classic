#version 450
#extension GL_GOOGLE_include_directive : require
#define FRAMEH_STATE_DATA_ONLY
#include "timing-test-profile-data.inc"
#include "clamp-timing.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;
layout(location = 0) out vec4 result;

void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;
    float line = float(input_data.words[base]);
    float count = float(input_data.words[base + 1u]);
    uint frame = input_data.words[base + 2u];
    uint operation = input_data.words[base + 3u];
    vec2 size = vec2(uintBitsToFloat(input_data.words[40]),
        uintBitsToFloat(input_data.words[41]));
    ClampState state;
    int mode;
    if (!clamp_read_setup(DisplayClampSetup, vec2(7.0, 1.0), size,
        operation == 3u ? vec2(1.0) : size, state, mode)) {
        result = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 range;
    if (!raster_working_line_range(state.width, state.pattern, state.exceptions, line, range)) {
        result = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float index = range.x;
    vec2 pixel = vec2(mod(index, state.packed_width), floor(index / state.packed_width));
    if (operation != 0u && operation != 4u) {
        result = clamp_chroma_sample(Source, size, pixel, state, mode, vec2(0.0),
            frame, operation == 2u, count, false);
        return;
    }
    vec4 reference;
    if (!clamp_reference(Source, size, index, state, mode, 0.0, frame, count, false, false, reference)) {
        result = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float previous = line > 0.0 ? line - 1.0 : 1.0;
    vec2 taps[2];
    vec2 windows[2];
    for (int i = 0; i < 2; ++i) {
        float current = i == 0 ? line : previous;
        float left = clamp_active_left(state, mode, 0.0, current);
        vec2 clocks = clamp_horizontal_window(state.horizontal_sync, min(left, state.horizontal_porch_end),
            state.maximum_porch_clocks, state.guard_clocks,
            clamp_in_vertical_sync(state, mode, current), mode == 0, false);
        vec2 window = clamp_sample_window(state.pattern, state.exceptions, current,
            state.width, state.base_width, clocks.x, clocks.y, false);
        window.y = min(window.y, state.data_length);
        windows[i] = window;
        float chosen = clamp_choose_sample(window, clamp_walk(frame, uint(current) ^ 0xbb67u));
        taps[i] = clamp_sample_taps(window, chosen, count);
    }
    result = operation == 4u ? vec4(windows[0], windows[1]) : vec4(taps[0], taps[1]);
}
