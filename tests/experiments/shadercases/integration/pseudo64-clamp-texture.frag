#version 450
#extension GL_GOOGLE_include_directive : require
#include "pseudo64-clamp.inc"
#include "random.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

float experiment_clamp_walk(uint frame, uint stream)
{
    float sum = 0.0;
    float weight = 1.0;
    float total = 0.0;
    for (uint i = 0u; i < 8u; ++i) {
        uint tick = frame >= i ? frame - i : 0u;
        sum += weight * hash_float(uvec2(tick, stream));
        total += weight;
        weight *= 0.75;
    }
    return min(sum / total, 0.999999);
}

bool experiment_uniform_window(uint line, float first_clock, float end_clock, out uvec2 window)
{
    uvec2 width = uvec2(0u, 0x40100000u);
    uint start = experiment_geometry_boundary(width, line, 1u);
    uint end = experiment_geometry_boundary(width, line + 1u, 1u);
    uvec2 physical_start = experiment_geometry_scaled_width_impl(width, line, 1u, true);
    uvec2 first_offset;
    uvec2 end_offset;
    if (!experiment_clamp_offset(width, 1u, first_clock, first_offset)
        || !experiment_clamp_offset(width, 1u, end_clock, end_offset))
        return false;
    uint first = experiment_geometry_ceil_scaled(experiment_clamp_add(physical_start, first_offset));
    uint last = experiment_geometry_ceil_scaled(experiment_clamp_add(physical_start, end_offset));
    if (start == 0xffffffffu || end == 0xffffffffu || first == 0xffffffffu || last == 0xffffffffu)
        return false;
    window = uvec2(max(start, first), min(end, last));
    return true;
}

vec4 experiment_read_taps(vec2 window, float index, float maximum_count)
{
    float count = min(window.y - window.x, maximum_count);
    float start = clamp(index - floor((count - 1.0) * 0.5), window.x, window.y - count);
    vec4 sum = vec4(0.0);
    for (int i = 0; i < int(count); ++i)
        sum += texelFetch(Source, ivec2(int(start) + i, 0), 0);
    return sum * (1.0 / count);
}

void main()
{
    uint record = uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;
    uint frame = input_data.words[base];
    float index = uintBitsToFloat(input_data.words[base + 1u]);
    float maximum_count = uintBitsToFloat(input_data.words[base + 2u]);
    uint mask_mode = input_data.words[base + 3u];
    vec4 input_value = texelFetch(Source, ivec2(int(index), 0), 0);
    if (mask_mode == 3u) {
        result = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (mask_mode == 4u) {
        result = input_value;
        return;
    }
    uvec2 current;
    uvec2 previous;
    if (!experiment_uniform_window(1u, 0.0, 1.0, current)
        || !experiment_uniform_window(0u, 0.0, 1.0, previous)) {
        result = vec4(-1.0);
        return;
    }
    float line = 1.0;
    float previous_line = 0.0;
    float current_index = float(current.x) + floor(experiment_clamp_walk(frame, uint(line) ^ 0xbb67u)
        * float(current.y - current.x));
    float previous_index = float(previous.x) + floor(experiment_clamp_walk(frame, uint(previous_line) ^ 0xbb67u)
        * float(previous.y - previous.x));
    vec4 horizontal = experiment_read_taps(vec2(current), current_index, maximum_count);
    vec4 horizontal_previous = experiment_read_taps(vec2(previous), previous_index, maximum_count);
    vec4 offset = (horizontal + horizontal_previous) * 0.5;
    vec4 offset_mask = mask_mode == 1u ? vec4(1.0, 0.0, 0.0, 0.0)
        : mask_mode == 2u ? vec4(0.0, 1.0, 1.0, 0.0) : vec4(1.0);
    result = input_value - offset * offset_mask;
}
