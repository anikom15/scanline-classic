#version 450
#extension GL_GOOGLE_include_directive : require
#define FRAMEH_STATE_DATA_ONLY
#include "timing-test-profile-data.inc"
#include "clamp-timing.inc"
#include "clamp-render.inc"

// Harness for the clamp setup and the working-domain taps of the send path. Each output
// texel evaluates one record of 4 words from word 44: the line, the tap count, the frame
// and the operation. Operations 0 and 4 return the taps or windows of both lines; any
// other operation returns the corrected YBR sample.
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
// Source texel row, from clamp-texture-producer.frag.
layout(set = 0, binding = 1) uniform sampler2D Source;
// Clamp setup texture, from the setup send.
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;
// Output: the taps, windows, corrected sample or diagnostic.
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
        result = clamp_diagnostic(1.0);
        return;
    }
    vec2 range;
    if (!clamp_working_line_range(state, line, range)) {
        result = clamp_diagnostic(1.0);
        return;
    }
    float index = range.x;
    vec2 pixel = vec2(mod(index, state.packed_width), floor(index / state.packed_width));
    if (operation != 0u && operation != 4u) {
        int output_index;
        if (!clamp_output_index(storage, pixel, output_index)) {
            result = vec4(0.0);
            return;
        }
        result = clamp_render_working(Source, storage, state, output_index, frame, count,
            CLAMP_MASK_YBR);
        return;
    }
    float previous = clamp_previous_line(line);
    vec2 taps[2];
    vec2 windows[2];
    for (int i = 0; i < 2; ++i) {
        float current = i == 0 ? line : previous;
        vec2 sample_range;
        if (!clamp_working_line_range(state, current, sample_range)
            || !clamp_line_taps(state, current, sample_range, frame, count, windows[i], taps[i])) {
            result = clamp_diagnostic(1.0);
            return;
        }
    }
    result = operation == 4u ? vec4(windows[0], windows[1]) : vec4(taps[0], taps[1]);
}
