#version 450

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(location = 0) out vec4 result;

void main()
{
    uint base = uint(gl_FragCoord.x) * 4u;
    result = uintBitsToFloat(uvec4(input_data.words[base], input_data.words[base + 1u],
                                   input_data.words[base + 2u], input_data.words[base + 3u]));
}
