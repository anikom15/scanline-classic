#version 450
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;
void main()
{
    result = texelFetch(Source, ivec2(int(gl_FragCoord.x), 0), 0);
}
