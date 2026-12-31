#version 450
#extension GL_GOOGLE_include_directive : require
#define FRAMEH_STATE_DATA_ONLY
#include "clamp-timing.inc"
#include "clamp-render.inc"

// Harness for the two renderers on hand-built states, so line rejections can be set up
// directly. It follows the pass procedures after the setup read: storage, output index,
// then the renderer for the domain. Each output texel evaluates one record of 32 words,
// read from word 44 (the first 44 words hold the 11 source texels):
//   0: pixel x, 1: pixel y, 2: frame, 3: tap count, 4: domain (0 working, 1 pixel),
//   5: mask (0 RGBA, 1 YBR), 6 to 27: state arguments 1 to 22, in the order of
//   `clamp-state-functions.frag`.
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
// Source texel row, from clamp-texture-producer.frag.
layout(set = 0, binding = 1) uniform sampler2D Source;
// Output: the renderer's sample, or its diagnostic or zero.
layout(location = 0) out vec4 result;

// Word offset of the record being evaluated.
uint current_base;

// Field `index` of the current record.
float a(uint index)
{
    return uintBitsToFloat(input_data.words[current_base + index]);
}

// Clamp state from the state arguments at fields 6 to 27.
ClampState state_from_arguments()
{
    ClampState state;
    state.width = a(6u);
    state.base_width = a(7u);
    state.data_length = a(8u);
    state.packed_width = a(9u);
    state.clock_factor = 0.0;
    state.horizontal_sync = a(10u);
    state.maximum_porch_clocks = a(11u);
    state.guard_clocks = a(12u);
    state.horizontal_porch_end = a(13u);
    state.active_left = a(14u);
    state.active_left_tracks_line = a(15u);
    state.active_top = a(16u);
    state.active_height = a(17u);
    state.vertical_sync = a(18u);
    state.mode = int(a(19u));
    state.horizontal_phase = ivec2(int(a(20u)), int(a(21u)));
    state.pattern = vec4(a(22u), a(23u), a(24u), a(25u));
    state.exception = ivec2(int(a(26u)), int(a(27u)));
    return state;
}

void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    current_base = 44u + record * 32u;
    ClampState state = state_from_arguments();
    DSPStorage storage;
    if (!clamp_storage(state, vec2(textureSize(Source, 0)), vec2(textureSize(Source, 0)), storage)) {
        result = clamp_diagnostic(1.0);
        return;
    }
    int index;
    if (!clamp_output_index(storage, vec2(a(0u), a(1u)), index)) {
        result = vec4(0.0);
        return;
    }
    vec4 mask = a(5u) == 0.0 ? CLAMP_MASK_RGBA : CLAMP_MASK_YBR;
    uint frame = uint(a(2u));
    float count = a(3u);
    result = a(4u) == 0.0
        ? clamp_render_working(Source, storage, state, index, frame, count, mask)
        : clamp_render_pixel(Source, storage, state, index, frame, count, mask);
}
