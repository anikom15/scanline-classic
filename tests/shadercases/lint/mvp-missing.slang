#version 450

#pragma stage vertex
layout(location = 0) in vec4 Position;
void main()
{
    // gl_Position = global.MVP * Position;
}

#pragma stage fragment
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = vec4(1.0);
}
