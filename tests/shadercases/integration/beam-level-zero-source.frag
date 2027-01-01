#version 450

layout(location = 0) out vec4 color;

// Fills source level zero with one color, so every correct read returns it.
void main()
{
    color = vec4(0.25, 0.5, 0.75, 0.5);
}
