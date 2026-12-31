#version 450

layout(push_constant) uniform Push
{
    mat4 MVP;
    vec4 VertexData;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    vec4 FragmentData[4];
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 0) out vec4 Data;
void main()
{
    gl_Position = config.MVP * Position;
    Data = config.VertexData + global.FragmentData[0];
}

#pragma stage fragment
layout(location = 0) in vec4 Data;
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = Data + global.FragmentData[1];
}
