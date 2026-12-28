#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-system-setup.inc"
#include "cfetch-display-setup-yc.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Setup;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    vec2 size = vec2(textureSize(Setup, 0));
    bool system = input_data.words[43] == 1u;
    bool valid = system ? cfetch_system_setup_valid(Setup, size)
                        : cfetch_display_setup_yc_valid(Setup, size);
    result = vec4(0.0);
    if (!valid)
        return;
    if (record == 0)
        result.x = 1.0;
    else if (system && record == 1)
        result = cfetch_system_setup_bandlimit(Setup);
    else if (system && record == 2)
        result.x = cfetch_system_setup_noise_max_lod(Setup);
    else if (!system && record == 1)
        result = cfetch_display_setup_yc_cv_filter(Setup);
    else if (!system && record == 2)
        result = cfetch_display_setup_yc_cv_receiver(Setup);
    else if (!system && record == 3)
        result = cfetch_display_setup_yc_sharpen_filters(Setup);
    else if (!system && record == 4)
        result = cfetch_display_setup_yc_sharpen_params(Setup);
    else if (!system && record == 5)
        result = cfetch_display_setup_yc_decoder(Setup);
    else if (!system && record == 6)
        result = cfetch_display_setup_yc_y_filter(Setup);
    else if (!system && record == 7)
        result = cfetch_display_setup_yc_c_filter(Setup);
}
