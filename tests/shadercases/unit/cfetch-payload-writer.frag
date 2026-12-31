#version 450

layout(set = 0, binding = 0, std430) readonly buffer Input {
    vec4 records[];
} payload;
layout(location = 0) out vec4 result;

void main()
{
    result = payload.records[int(gl_FragCoord.x)];
}
