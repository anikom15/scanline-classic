#version 450
#extension GL_GOOGLE_include_directive : require
#include "presentation-pattern.inc"
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;

void main()
{
    result = presentation_texture_pattern(ivec2(gl_FragCoord.xy), input_data.words[0]);
}
