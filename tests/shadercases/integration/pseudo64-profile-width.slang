#version 450

#include "pseudo64-profile-width.inc"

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
    int mode = 1 + int(abs(input_value.x) * 10.0);
    uvec2 clock;
    vec3 parts;
    uvec2 width = experiment_profile_width(mode, abs(input_value.y) * 54.0,
                                            input_value.z * 54.0, true, clock, parts);
    float boundary = experiment_raster_start(parts, abs(input_value.w) * 313.0, true);
    FragColor = vec4(parts, boundary + float(width.x & clock.x) * 1.0e-20);
}
