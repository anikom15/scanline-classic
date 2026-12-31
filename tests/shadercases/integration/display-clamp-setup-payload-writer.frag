#version 450

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 FragColor;

void main()
{
    int offset = int(gl_FragCoord.x) * 4;
    FragColor = vec4(uintBitsToFloat(input_data.words[offset]),
        uintBitsToFloat(input_data.words[offset + 1]),
        uintBitsToFloat(input_data.words[offset + 2]),
        uintBitsToFloat(input_data.words[offset + 3]));
}
