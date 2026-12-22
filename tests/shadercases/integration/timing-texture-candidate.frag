#version 450
#extension GL_GOOGLE_include_directive : require
#include "timing-send-read.inc"
#include "pseudo64-profile-raster.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D timing;
layout(location = 0) out vec4 result;

void main()
{
    if (!timing_send_valid(timing, vec2(textureSize(timing, 0)))) {
        result = vec4(uintBitsToFloat(0x7fc00000u));
        return;
    }
    vec4 pattern = texelFetch(timing, ivec2(4, 0), 0);
    vec2 span_data = texelFetch(timing, ivec2(5, 0), 0).xy;
    vec2 exception_data = texelFetch(timing, ivec2(6, 0), 0).xy;
    vec3 parts = texelFetch(timing, ivec2(8, 0), 0).xyz;
    uint line = input_data.words[13];
    uint sample_index = input_data.words[14];
    if (any(isnan(pattern)) || any(isinf(pattern)) || any(isnan(span_data)) || any(isinf(span_data))
        || any(isnan(exception_data)) || any(isinf(exception_data)) || any(isnan(parts)) || any(isinf(parts))
        || span_data.x < -1.0 || span_data.x > 16777215.0 || span_data.y < 0.0 || span_data.y > 1.0
        || any(notEqual(span_data, floor(span_data))) || any(notEqual(exception_data, floor(exception_data)))
        || exception_data.x < 0.0 || exception_data.x > 16777215.0 || abs(exception_data.y) >= 16777216.0
        || parts.x < 1.0 || parts.x > 2147483648.0
        || line >= 16777215u || sample_index >= 16777216u) {
        result = vec4(uintBitsToFloat(0x7fc00000u));
        return;
    }
    ivec2 span = ivec2(span_data);
    ivec2 exception = ivec2(exception_data);
    bool is_uniform = span.x == -1;
    if ((is_uniform && span.y != 0) || (!is_uniform
        && (any(lessThanEqual(pattern, vec4(0.0))) || any(greaterThanEqual(pattern, vec4(16777216.0)))
            || any(notEqual(pattern.xyz, floor(pattern.xyz)))
            || max(pattern.x, pattern.y) * ceil(pattern.w) + abs(exception_data.y) >= 16777216.0
            || line >= uint(ceil(pattern.w)) || (span.y == 1
                && (exception.x < 1 || float(exception.x) > ceil(pattern.w)))))) {
        result = vec4(uintBitsToFloat(0x7fc00000u));
        return;
    }
    ExperimentGeometry geometry = ExperimentGeometry(uint(pattern.x), uint(pattern.y), uint(pattern.z),
        pattern.w, uint(exception.x), exception.y);
    uvec2 width = experiment_geometry_unpack_width(parts);
    if (!is_uniform) {
        uint field_end = experiment_geometry_start(width, geometry, uint(ceil(geometry.lines)));
        if (field_end == 0xffffffffu || sample_index >= field_end) {
            result = vec4(uintBitsToFloat(0x7fc00000u));
            return;
        }
    }
    uint start = is_uniform ? experiment_geometry_boundary(width, line, 1u)
                            : experiment_geometry_start(width, geometry, line);
    uint end = is_uniform ? experiment_geometry_boundary(width, line + 1u, 1u)
                          : experiment_geometry_start(width, geometry, line + 1u);
    uvec2 position = is_uniform ? experiment_geometry_uniform_position(width, sample_index)
                               : experiment_geometry_position(width, geometry, sample_index);
    result = start == 0xffffffffu || end == 0xffffffffu || position.x == 0xffffffffu
        ? vec4(uintBitsToFloat(0x7fc00000u)) : vec4(float(start), float(end), vec2(position));
}
