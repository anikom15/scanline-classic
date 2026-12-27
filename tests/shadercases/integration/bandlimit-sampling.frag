#version 450
#extension GL_GOOGLE_include_directive : require

#include "timing-test-profile-data.inc"
#include "generated-filter-taps.inc"
#include "timing-test-profiles.inc"
#include "sys-bandlimit-filter.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

void main()
{
    uint lane = uint(gl_FragCoord.x);
    uint base = 44u + lane * 4u;
    int mode = int(input_data.words[base]);
    bool different_width = input_data.words[base + 1u] != 0u;
    float filter_type = float(input_data.words[base + 2u]);
    bool bypass = input_data.words[base + 3u] != 0u;
    float nominal = timing_profile_clocks_per_line(mode);
    float input_frame_width = different_width ? nominal * 2.0 : nominal;
    GaussianFilter gfilt = GaussianFilter(filter_type > 0.5 ? 0.5 : 0.0, 0.0, 1.0, 1.0);
    result = sys_bandlimit_sample(
        Source, vec2(textureSize(Source, 0)), vec2(float(lane), 0.0),
        11.0, 11.0, 11.0, 11.0, input_frame_width, nominal, 1.0,
        gfilt, filter_type, false, bypass);
}
