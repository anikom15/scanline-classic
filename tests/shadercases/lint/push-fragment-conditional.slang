#version 450

layout(push_constant) uniform Push
{
    mat4 MVP;
    vec4 VertexData;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
#ifdef OPTION_DEBUG
    vec4 FragmentData[4];
#endif
    vec4 Unconditional;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 0) out vec4 Data;
void main()
{
    gl_Position = config.MVP * Position;
    Data = config.VertexData;
}

#pragma stage fragment
layout(location = 0) in vec4 Data;
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = Data;
#ifdef OPTION_DEBUG
    FragColor += global.FragmentData[0];
#endif
}
