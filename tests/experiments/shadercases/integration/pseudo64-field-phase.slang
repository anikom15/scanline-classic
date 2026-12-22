#version 450

#include "pseudo64-field-phase.inc"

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
    uvec2 even_clocks = uvec2(floatBitsToUint(input_value.x), 0u);
    uvec2 odd_clocks = uvec2(floatBitsToUint(input_value.y), 0u);
    uvec2 numerator = uvec2(floatBitsToUint(input_value.z), 0u);
    uvec2 denominator = uvec2(floatBitsToUint(input_value.w) | 1u, 0u);
    float phase = experiment_field_phase(even_clocks, odd_clocks, numerator, denominator,
                                         floatBitsToUint(input_value.x), true);
    FragColor = vec4(input_value.rgb, phase);
}
