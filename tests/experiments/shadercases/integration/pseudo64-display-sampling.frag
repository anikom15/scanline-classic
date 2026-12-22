#version 450
#extension GL_GOOGLE_include_directive : require
#include "common.inc"
#include "pseudo64-profile-raster.inc"
#include "dsp.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

uint experiment_display_nearest(uvec2 value)
{
    if (value == uvec2(0u))
        return 0u;
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    if (exponent < -1)
        return 0u;
    if (exponent == -1)
        return 1u;
    if (exponent >= 24)
        return 0xffffffffu;
    int shift = 52 - exponent;
    uvec2 significand = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uint whole = shift >= 32
        ? significand.y >> uint(shift - 32)
        : (significand.x >> uint(shift)) | (significand.y << uint(32 - shift));
    uint halfway = experiment_bit(significand, uint(shift - 1)) ? 1u : 0u;
    return whole + halfway;
}

void main()
{
    uint record = uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;
    int mode = int(input_data.words[base]);
    float working_fs = uintBitsToFloat(input_data.words[base + 1u]);
    uint output_x = input_data.words[base + 2u];
    uint nominal_bits;
    uvec2 clock;
    vec3 parts;
    if (!experiment_width_profile(mode, nominal_bits, clock)) {
        result = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    uint nominal = uint(uintBitsToFloat(nominal_bits));
    uvec2 input_width = experiment_profile_width(mode, working_fs, 0.0, false, clock, parts);
    uvec2 position = experiment_geometry_scaled_width_impl(input_width, output_x, nominal, true);
    uint nearest = min(experiment_display_nearest(position), 10u);
    vec4 color = fetch_input_sample(Source, vec2(textureSize(Source, 0)),
        float(nearest), 11.0, 10.0);
    result = vec4(color.rgb, float(nearest));
}
