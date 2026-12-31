#version 450
#extension GL_GOOGLE_include_directive : require
#include "pseudo64-profile-field-rate.inc"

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
    int mode = 1 + int(abs(input_value.x) * 5.0);
    float height = 240.0 + abs(input_value.y) * 200.0;
    uint frame_count = uint(abs(input_value.z) * 8.0);
    float field_odd = input_value.w;
    uint subframes = 1u + uint(abs(input_value.x) * 4.0);
    uvec2 pixel_clock;
    uint field_clocks;
    if (subframes == 0u
        || !experiment_field_rate_profile(mode, height, frame_count, field_odd,
                                          pixel_clock, field_clocks))
        FragColor = vec4(uintBitsToFloat(0x7fc00000u));
    else {
        uvec2 field_rate = experiment_field_double_divide(pixel_clock, field_clocks);
        field_rate = experiment_field_multiply(field_rate, subframes);
        FragColor = vec4(uintBitsToFloat(experiment_field_rate_float(field_rate)), 0.0, 0.0, 1.0);
    }
}
