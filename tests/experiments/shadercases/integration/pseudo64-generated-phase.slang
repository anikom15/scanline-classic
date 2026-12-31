#version 450

#include "pseudo64-profile-phase.inc"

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
    vec4 value = texture(Source, vTexCoord);
    int mode = 1 + int(abs(value.x) * 10.0);
    vec3 receiver = value.y < 0.5 ? vec3(-1.0) : vec3(3.0, 575611.0, 0.0);
    float phase = experiment_profile_phase(mode, 240.0, floatBitsToUint(value.z),
                                           value.y, value.w * 360.0, receiver);
    FragColor = vec4(value.rgb, phase);
}
