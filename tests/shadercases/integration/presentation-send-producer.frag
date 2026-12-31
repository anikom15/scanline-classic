#version 450
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;
void main()
{
    ivec2 p = ivec2(gl_FragCoord.xy);
    if (p.y == 0 && p.x < 11) {
        uint base = uint(p.x) * 4u;
        result = uintBitsToFloat(uvec4(input_data.words[base], input_data.words[base + 1u],
                                       input_data.words[base + 2u], input_data.words[base + 3u]));
    } else {
        result = vec4(float(p.x % 16) / 15.0, float(p.y % 4) / 3.0,
                      float((p.x / 16) % 8) / 7.0, 1.0);
    }
}
