#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-timing.inc"

layout(set = 0, binding = 1) uniform sampler2D Timing;
layout(location = 0) out vec4 result;

void main()
{
    vec2 size = vec2(textureSize(Timing, 0));
    if (size.x < CFETCH_TIMING_MIN_WIDTH || size.y != CFETCH_TIMING_HEIGHT) {
        result = vec4(0.0);
        return;
    }
    float version = texelFetch(Timing, ivec2(0, 0), 0).x;
    vec4 layout_data = texelFetch(Timing, ivec2(5, 0), 0);
    if (!cfetch_timing_valid(size, version, layout_data)) {
        result = vec4(0.0);
        return;
    }
    vec2 pair = layout_data.x > 0.0 ? cfetch_timing_raster_record(Timing).xy : vec2(0.0);
    result = vec4(1.0, pair, 0.0);
}
