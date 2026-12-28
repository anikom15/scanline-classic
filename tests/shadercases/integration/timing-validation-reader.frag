#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-timing.inc"

layout(set = 0, binding = 1) uniform sampler2D Timing;
layout(location = 0) out vec4 result;

void main()
{
    vec2 size = vec2(textureSize(Timing, 0));
    if (size.x < CFETCH_TIMING_1015_WIDTH || size.y != CFETCH_TIMING_HEIGHT) {
        result = vec4(0.0);
        return;
    }
    float version = texelFetch(Timing, ivec2(0, 0), 0).x;
    vec4 layout_data = texelFetch(Timing, ivec2(5, 0), 0);
    if (!cfetch_timing_valid(size, version, layout_data)) {
        result = vec4(0.0);
        return;
    }
    result = vec4(1.0, vec2(cfetch_timing_raster_exception(Timing, version)), 0.0);
}
