#version 450
#extension GL_GOOGLE_include_directive : require
#include "timing-test-profiles.inc"
#include "clamp-render.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

void main()
{
    uint record = uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;
    uint mask_mode = input_data.words[base + 3u];
    // Mask 3 stands for a rejected setup; the caller renders the diagnostic colour.
    if (mask_mode == 3u) {
        result = CLAMP_DIAGNOSTIC;
        return;
    }
    ClampState state;
    state.width = 4.0;
    state.base_width = 1.0;
    state.data_length = 8.0;
    state.packed_width = 8.0;
    state.active_left_tracks_line = 0.0;
    state.active_left = 1.0;
    state.active_top = 0.0;
    state.active_height = 4.0;
    state.horizontal_sync = 0.0;
    state.vertical_sync = 0.0;
    state.horizontal_porch_end = 1.0;
    state.maximum_porch_clocks = 1.0;
    state.guard_clocks = 0.0;
    state.mode = 1;
    state.horizontal_phase = ivec2(1, 0);
    state.pattern = vec4(1.0, 1.0, 1.0, 4.0);
    state.exception = ivec2(-1, 0);
    if (mask_mode == 5u) {
        state.pattern = vec4(1.0, 2.0, 1.0, 4.0);
        state.exception = ivec2(0, 0);
    }
    vec4 offset_mask = mask_mode == 1u ? vec4(1.0, 0.0, 0.0, 0.0)
        : mask_mode == 2u ? vec4(0.0, 1.0, 1.0, 0.0) : vec4(1.0);
    // The stored layout is fixed for this harness; the texture is sized to hold it.
    DSPStorage storage;
    storage.size = ivec2(textureSize(Source, 0));
    storage.packed_width = 8;
    storage.data_length = 8;
    result = clamp_sample_components(Source, state, storage,
        vec2(uintBitsToFloat(input_data.words[base + 1u]), 0.0),
        input_data.words[base], offset_mask,
        uintBitsToFloat(input_data.words[base + 2u]), false);
}
