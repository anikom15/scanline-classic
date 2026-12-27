#version 450
#extension GL_GOOGLE_include_directive : require
#define OPTION_DEBUG

#include "noise-render-debug.inc"

layout(set = 0, binding = 1) uniform sampler2D source;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    NoiseRenderParameters p;
    p.frame = NoiseFrame(11.0, 11.0, 11.0, 1.0, 0.0);
    p.trace_state = NoiseTraceSampling(vec2(11.0, 1.0), 11.0, 11.0, 0.0, 0.0, 0.0, 0.0);
    p.output_size = vec2(11.0, 1.0);
    p.raster_pattern = vec4(11.0, 11.0, 11.0, 1.0);
    p.raster_exceptions = ivec2(-1, 0);
    p.carrier_present = record == 1 ? 1.0 : record == 3 ? uintBitsToFloat(0x7fc00000u) : 0.0;
    p.feedback_db = 0.0;
    p.crosstalk_db = -1000.0;
    p.awgn_sigma = 0.0;
    p.frame_count = 0u;
    p.current_subframe = 0u;
    p.total_subframes = 1u;
    p.stream = NOISE_STREAM_DSP;
    p.sample_count = 0;
    p.pixel_domain = record == 6;
    p.trace = false;
    p.iq = false;
    p.check_carrier = true;
    vec2 uv = gl_FragCoord.xy / p.output_size;
    if (record == 2) {
        int index;
        noise_render_input(source, uv, p, result, index);
    } else if (record == 4) {
        result = noise_render_combine(vec4(0.25, 0.5, 0.75, 1.0),
            vec4(0.0, 0.125, 0.0, 0.0), p, 1.0, record);
    } else if (record == 5) {
        NoiseRenderDebugParameters debug_params = NoiseRenderDebugParameters(1.0, 0.0, 0.0, 2.0, 1.0, 1.0);
        result = noise_render_debug(source, uv, p, debug_params);
    } else {
        result = noise_render(source, uv, p);
    }
}
