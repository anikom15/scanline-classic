#version 450

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
void main()
{
    vec4 unused = global.MVP * Position;
    gl_Position = Position;
    gl_Position = global.MVP * Position + Position;
    gl_Position += global.MVP * Position;
    gl_Position = Position * global.MVP;
}

#pragma stage fragment
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = vec4(1.0);
}
