#version 450
#extension GL_GOOGLE_include_directive : require
#define OPTION_DEBUG
#include "timing-test-profile-data.inc"
#include "timing-test-profiles.inc"
#include "display-sampling-reference.inc"
#include "display-rgb-filter.inc"
#include "contract-sampling.inc"


layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

void main()
{
    uint record = uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;
    int mode = int(input_data.words[base]);
    float working_fs = uintBitsToFloat(input_data.words[base + 1u]);
    float output_x = float(input_data.words[base + 2u]);
    double input_width = double(contract_working_frame_width_f32(mode, working_fs));
    float nominal = timing_profile_clocks_per_line(mode);
    double output_width = double(nominal);
    vec4 pattern = vec4(nominal, nominal, nominal, 1.0);
    KaiserFilter kfilt;
    kfilt.Delta = float(output_width / input_width);
    kfilt.taps = 1.0;
    kfilt.beta = 1.0;
    kfilt.fc_norm = 0.25;
    kfilt.gain = 1.0;
    vec4 color = display_rgb_sample(
        Source, Source, false, vec2(textureSize(Source, 0)), vec2(output_x, 0.0), kfilt,
        1.0, 11.0, nominal, float(input_width), float(output_width), 11.0, 1.0,
        nominal, 0.0, 0.0, 0.0, pattern, ivec2(-1, 0), ivec2(0), true, 1.0, 0.0);
    double field_output_index = 0.0 + double(output_x) + 0.0;
    double input_sample_pos = field_output_index * input_width / output_width;
    float nearest = clamp(float(floor(input_sample_pos + 0.5)), 0.0, 10.0);
    result = vec4(color.rgb, nearest);
}
