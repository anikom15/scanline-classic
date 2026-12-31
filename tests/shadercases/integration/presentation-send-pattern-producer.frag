#version 450
#extension GL_GOOGLE_include_directive : require
#include "presentation-pattern.inc"
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;

void main()
{
    ivec2 p = ivec2(gl_FragCoord.xy);
    if (p.y == 0 && p.x < 11) {
        uint base = uint(p.x) * 4u;
        result = uintBitsToFloat(uvec4(input_data.words[base], input_data.words[base + 1u],
                                       input_data.words[base + 2u], input_data.words[base + 3u]));
    } else {
        result = presentation_texture_pattern(p, input_data.words[input_data.words.length() - 1]);
    }
}
