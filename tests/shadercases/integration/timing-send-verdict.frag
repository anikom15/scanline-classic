#version 450
#extension GL_GOOGLE_include_directive : require

// Harness for timing_send_valid. Each output texel evaluates one record of 40 words: word
// 0 is unused and words 1 to 35 are the arguments below, as exact floats. The verdict is
// written to the first channel: 1 when the Timing texture may be published, 0 otherwise.
//
// Arguments: 1 mode, 2 width, 3 height, 4 full height, 5 interlaced, 6 field, 7 clocks,
// 8 clock factor, 9 packed width, 10 data length, 11 working-domain storage length,
// 12 to 15 placement, 16 to 19 raster pattern, 20 to 23 YC record, 24 to 27 output
// geometry, 28 to 31 working geometry, 32 and 33 porch end and active top, 34 and 35 sync.
#define FRAMEH_STATE_DATA_ONLY
#include "timing-send.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;

// Argument `index` of the record starting at `base`.
float argument(uint base, uint index)
{
    return uintBitsToFloat(input_data.words[base + index]);
}

void main()
{
    uint base = (uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x)) * 40u;
    FrameHState state;
    state.mode = int(argument(base, 1u));
    state.width = argument(base, 2u);
    state.height = argument(base, 3u);
    state.full_height = argument(base, 4u);
    state.interlaced = argument(base, 5u);
    state.field = argument(base, 6u);
    state.clocks = argument(base, 7u);
    state.factor = argument(base, 8u);
    state.packed_width = argument(base, 9u);
    state.data_length = argument(base, 10u);
    state.texture_fits = 1.0;
    state.placement = vec4(argument(base, 12u), argument(base, 13u),
        argument(base, 14u), argument(base, 15u));
    state.pattern = vec4(argument(base, 16u), argument(base, 17u),
        argument(base, 18u), argument(base, 19u));
    state.exception = ivec2(0);
    vec4 yc = vec4(argument(base, 20u), argument(base, 21u),
        argument(base, 22u), argument(base, 23u));
    vec4 output_geometry = vec4(argument(base, 24u), argument(base, 25u),
        argument(base, 26u), argument(base, 27u));
    vec4 working = vec4(argument(base, 28u), argument(base, 29u),
        argument(base, 30u), argument(base, 31u));
    vec2 porch_top = vec2(argument(base, 32u), argument(base, 33u));
    vec2 sync = vec2(argument(base, 34u), argument(base, 35u));
    bool valid = timing_send_valid(state, argument(base, 11u), yc, output_geometry,
        working, porch_top, sync);
    result = vec4(valid ? 1.0 : 0.0, 0.0, 0.0, 0.0);
}
