#version 450

layout(location = 0) out vec4 result;

void main()
{
    ivec2 position = ivec2(gl_FragCoord.xy);
    result = vec4(float(position.x % 16) / 15.0, float(position.y % 4) / 3.0,
                  float((position.x / 16) % 8) / 7.0, 1.0);
}
