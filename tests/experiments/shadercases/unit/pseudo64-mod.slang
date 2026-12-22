#version 450

#include "pseudo64-mod.inc"

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    vec4 input_value = texture(Source, vTexCoord);
    uvec2 a = uvec2(floatBitsToUint(input_value.x), floatBitsToUint(input_value.y) & 0x1fffffu);
    uvec2 b = uvec2(floatBitsToUint(input_value.y), floatBitsToUint(input_value.z) & 0x1fffffu);
    uvec2 modulus = uvec2(floatBitsToUint(input_value.z) | 1u, floatBitsToUint(input_value.w) & 0x1fffffu);
    uvec2 result = experiment_multiply_mod(a, b, modulus);
    FragColor = vec4(input_value.rgb, float(result.x & 255u) / 255.0);
}
