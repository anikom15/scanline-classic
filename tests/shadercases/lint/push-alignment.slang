#version 450

layout(push_constant) uniform Push
{
    float PushData[15];
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    float Other;
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 0) out float Data;
void main()
{
    gl_Position = global.MVP * Position;
    Data = global.Other;
}

#pragma stage fragment
layout(location = 0) in float Data;
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = vec4(Data + config.PushData[0]);
}
