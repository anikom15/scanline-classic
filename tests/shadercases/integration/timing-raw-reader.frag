#version 450
// Returns texel x of the Timing texture unchanged, so a test can read every record of a send.
layout(set = 0, binding = 1) uniform sampler2D Timing;
layout(location = 0) out vec4 result;

void main()
{
    result = texelFetch(Timing, ivec2(int(gl_FragCoord.x), 0), 0);
}
