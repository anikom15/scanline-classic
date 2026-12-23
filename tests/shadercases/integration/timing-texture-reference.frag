#version 450
#extension GL_GOOGLE_include_directive : require
#include "common.inc"
#define FRAMEH_STATE_DATA_ONLY
#include "frameh-state.inc"
#include "timing-send.inc"
#include "timing-send-raster.inc"
#include "raster-mapping.inc"
#include "reference-raster-position.inc"
#include "reference-raster-line-range.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D timing;
layout(location = 0) out vec4 result;

void main()
{
    FrameHState fallback = FrameHState(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        vec4(0.0), 0, vec4(0.0), ivec2(0));
    FrameHState state = timing_send_read_frameh(timing, vec2(textureSize(timing, 0)), fallback);
    if (state.texture_fits < 0.5) {
        result = vec4(uintBitsToFloat(0x7fc00000u));
        return;
    }
    double width = timing_send_working_width(timing);
    if (state.exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = timing_send_raster_exception(timing);
        state.exceptions.x = 0;
    }
    float line = float(input_data.words[13]);
    float sample_index = float(input_data.words[14]);
    vec2 range = reference_raster_line_range(state.pattern, state.exceptions, line, width);
    vec2 position = reference_raster_position(state.pattern, state.exceptions, sample_index, width);
    result = vec4(range.x, range.x + range.y, position);
}
