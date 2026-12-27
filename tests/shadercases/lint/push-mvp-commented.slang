#version 450

layout(push_constant) uniform Push
{
    vec4 SourceSize;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    // Preserve this explanation when moving the matrix.
    mat4 MVP;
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
    FragColor = config.SourceSize;
}
