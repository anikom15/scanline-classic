#version 450
#extension GL_GOOGLE_include_directive : require
#define FRAMEH_STATE_DATA_ONLY
#include "timing-test-profile-data.inc"
#include "clamp-timing.inc"
#include "clamp-render.inc"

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
    DSPStorage storage;
    if (!clamp_read_setup(DisplayClampSetup, vec2(7.0, 1.0), size,
        operation == 3u ? vec2(1.0) : size, state, storage)) {
        result = CLAMP_DIAGNOSTIC;
        return;
    }
    vec2 range;
    if (!raster_working_line_range(state.width, state.pattern, state.exception, line, range)) {
        result = CLAMP_DIAGNOSTIC;
        return;
    }
    float index = range.x;
    vec2 pixel = vec2(mod(index, state.packed_width), floor(index / state.packed_width));
    if (operation != 0u && operation != 4u) {
        result = clamp_ybr_sample(Source, state, storage, pixel, frame, count, false);
        return;
    }
    vec4 reference;
    if (!clamp_reference(Source, storage, state, index, frame, count, false, reference)) {
        result = CLAMP_DIAGNOSTIC;
        return;
    }
    float previous = line > 0.0 ? line - 1.0 : 1.0;
    vec2 taps[2];
    vec2 windows[2];
    for (int i = 0; i < 2; ++i) {
        float current = i == 0 ? line : previous;
        vec2 sample_range;
        if (!clamp_sample_range(state, current, false, sample_range)
            || !clamp_line_taps(state, current, sample_range, frame, count, windows[i], taps[i])) {
            result = CLAMP_DIAGNOSTIC;
            return;
        }
    }
    result = operation == 4u ? vec4(windows[0], windows[1]) : vec4(taps[0], taps[1]);
}
