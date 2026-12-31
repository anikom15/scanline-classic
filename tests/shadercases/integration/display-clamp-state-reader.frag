#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-display-clamp-setup.inc"
#include "clamp-timing.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;
layout(location = 0) out vec4 FragColor;

void main()
{
    vec2 source_size = vec2(
        uintBitsToFloat(input_data.words[44]), uintBitsToFloat(input_data.words[45]));
    vec2 output_size = vec2(
        uintBitsToFloat(input_data.words[46]), uintBitsToFloat(input_data.words[47]));
    ClampState state;
    DSPStorage storage;
    if (!clamp_read_setup(DisplayClampSetup, vec2(7.0, 1.0),
        source_size, output_size, state, storage)) {
        FragColor = vec4(0.0);
        return;
    }
    FragColor = vec4(1.0, float(state.mode), state.width, state.data_length);
}
