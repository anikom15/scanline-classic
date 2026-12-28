#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-system-rf-transmit-setup.inc"

layout(set = 0, binding = 1) uniform sampler2D Setup;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    if (record == 0)
        result = vec4(cfetch_system_rf_transmit_header(Setup, vec2(4.0, 1.0)),
            cfetch_system_rf_transmit_header(Setup, vec2(3.0, 1.0)).x,
            cfetch_system_rf_transmit_header(Setup, vec2(4.0, 2.0)).x);
    else if (record == 1)
        result = cfetch_system_rf_transmit_design(Setup);
    else if (record == 2)
        result = cfetch_system_rf_transmit_weights_low(Setup);
    else if (record == 3)
        result = cfetch_system_rf_transmit_weights_high(Setup);
    else
        result = vec4(0.0);
}
