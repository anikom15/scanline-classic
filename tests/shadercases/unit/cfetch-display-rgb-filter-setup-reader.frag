#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-display-rgb-filter-setup.inc"

layout(set = 0, binding = 1) uniform sampler2D Setup;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    if (record == 0) {
        result = vec4(
            cfetch_display_rgb_filter_setup_valid(Setup, vec2(textureSize(Setup, 0)), false) ? 1.0 : 0.0,
            cfetch_display_rgb_filter_setup_valid(Setup, vec2(textureSize(Setup, 0)), true) ? 1.0 : 0.0,
            cfetch_display_rgb_filter_setup_valid(Setup, vec2(2.0, 1.0), false) ? 1.0 : 0.0,
            cfetch_display_rgb_filter_setup_valid(Setup, vec2(CFETCH_DISPLAY_RGB_FILTER_SETUP_WIDTH, 2.0), false) ? 1.0 : 0.0);
    } else if (record == 1) {
        result = cfetch_display_rgb_filter_setup_design(Setup);
    } else if (record == 2) {
        result = vec4(cfetch_display_rgb_filter_setup_delta(Setup), 0.0, 0.0, 0.0);
    } else if (record == 3) {
        result = vec4(cfetch_display_rgb_filter_setup_tap(Setup, 0), 0.0, 0.0, 0.0);
    } else {
        result = vec4(0.0);
    }
}
