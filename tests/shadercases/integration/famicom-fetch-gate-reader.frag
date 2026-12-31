#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-timing.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Timing;
layout(location = 0) out vec4 result;

void main()
{
    vec2 size = vec2(textureSize(Timing, 0));
    float version = cfetch_timing_version(Timing);
    int count = cfetch_timing_exception_count(Timing, version);
    if (!cfetch_timing_famicom_available(size, version, count)) {
        result = vec4(-1.0);
        return;
    }
    uvec4 state = cfetch_timing_famicom_state(Timing, count);
    uint numerator = state.x;
    uint denominator = state.y;
    if (!((numerator == 1u && denominator == 6u)
        || (numerator == 5u && denominator == 24u))) {
        result = vec4(-1.0);
        return;
    }
    uint frame = input_data.words[2];
    bool first_odd = (uint(cfetch_timing_frame_geometry(Timing).y) ^ frame) % 2u != 0u;
    uint even = state.z % denominator;
    uint odd = state.w % denominator;
    uint elapsed = (((frame / 2u) % denominator) * ((even + odd) % denominator)) % denominator;
    if ((frame & 1u) != 0u)
        elapsed = (elapsed + (first_odd ? odd : even)) % denominator;
    uint sample_index = input_data.words[30] + uint(gl_FragCoord.x);
    uint line = input_data.words[32];
    bool pal = input_data.words[33] != 0u;
    uint step = (360u / denominator) * numerator;
    int degrees = int(((elapsed + sample_index % denominator) % denominator) * step)
        + int(input_data.words[31]) - (pal ? 75 : 60) + 720;
    uint phase = uint(degrees % 360);
    if (pal && (line & 1u) != 0u)
        phase = (360u - phase) % 360u;
    result = vec4(float(phase), float(phase / 30u), 0.0, 1.0);
}
