#version 450
#extension GL_GOOGLE_include_directive : require

#include "timing-test-profile-data.inc"
#include "generated-filter-taps.inc"
#include "timing-test-profiles.inc"
#include "contract-timing.inc"
#include "contract-sampling.inc"

#include "sys-bandlimit-filter.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

void main()
{
    uint lane = uint(gl_FragCoord.x);
    uint base = 44u + lane * 3u;
    int mode = int(input_data.words[base]);
    float filter_type = float(input_data.words[base + 1u]);
    bool bypass = input_data.words[base + 2u] != 0u;
    float nominal = contract_frame_width(mode);
    float adjusted = contract_working_frame_width_f32(mode, 32.0);
    GaussianFilter gfilt = filter_type < 0.5
        ? GaussianFilter(1.25, 0.0, gaussian_lowpass_gain(1.25, 7.0), 7.0)
        : GaussianFilter(0.5, 1.0, 0.0, 7.0);
    result = sys_bandlimit_sample(
        Source, vec2(textureSize(Source, 0)), vec2(float(lane), 0.0),
        11.0, 11.0, 11.0, 11.0, nominal, adjusted, 1.0,
        gfilt, filter_type, false, bypass);
}
