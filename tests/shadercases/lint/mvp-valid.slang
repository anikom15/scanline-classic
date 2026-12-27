#version 450

#ifdef USE_PUSH
layout(push_constant) uniform Push
{
    mat4 MVP;
} transform;
#else
layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} transform;
#endif

#pragma stage vertex
layout(location = 0) in vec4 Vertex;
void main()
{
    // gl_Position = Vertex;
    gl_Position =
        (transform.MVP) * (Vertex);
}

#pragma stage fragment
layout(location = 0) out vec4 FragColor;
void main()
{
    FragColor = vec4(1.0);
}
