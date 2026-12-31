#version 450

layout(push_constant) uniform Push
{
    vec4 FragmentExisting[4];
#ifdef OPTION_DEBUG
    vec4 DebugExtra[4];
#endif
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
    vec4 StableData;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
void main()
{
    gl_Position = global.MVP * Position;
}

#pragma stage fragment
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = config.FragmentExisting[0] + global.StableData;
#ifdef OPTION_DEBUG
    FragColor += config.DebugExtra[0];
#endif
}
