#version 450
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(location = 0) out vec4 result;

void main()
{
    ivec2 pixel = ivec2(gl_FragCoord.xy);
    if (pixel.y == 0 && pixel.x < 11) {
        uint base = uint(pixel.x) * 4u;
        result = uintBitsToFloat(uvec4(input_data.words[base], input_data.words[base + 1u],
                                       input_data.words[base + 2u], input_data.words[base + 3u]));
    } else {
        result = vec4(float(pixel.x) / 1024.0, float(pixel.x) / 1024.0,
                      float(pixel.y) / 1024.0, 1.0);
    }
}
