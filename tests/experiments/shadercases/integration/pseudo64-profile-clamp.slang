#version 450
#include "pseudo64-clamp.inc"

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
    float rate = 13.5 + abs(input_value.y) * 40.0;
    uint line = uint(abs(input_value.z) * 200.0);
    float first = abs(input_value.x) * 10.0;
    float end = 50.0 + abs(input_value.y) * 100.0;
    uvec2 window;
    bool valid = experiment_profile_clamp(mode, rate, 240.0, 0u, input_value.w,
                                          line, first, end, window);
    FragColor = valid ? vec4(vec2(window) * 1.0e-6, float(window.y > window.x), 1.0) : vec4(0.0);
}
