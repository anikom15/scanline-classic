#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-timing.inc"

layout(set = 0, binding = 1) uniform sampler2D Timing;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    if (record == 0)
        result = cfetch_timing_header(Timing);
    else if (record == 1)
        result = cfetch_timing_frame_geometry(Timing);
    else if (record == 2)
        result = cfetch_timing_frame_storage(Timing);
    else if (record == 3)
        result = cfetch_timing_active_placement(Timing);
    else if (record == 4)
        result = cfetch_timing_raster_pattern(Timing);
    else if (record == 5)
        result = cfetch_timing_exception_layout(Timing);
    else if (record == 6)
        result = cfetch_timing_yc_signal(Timing);
    else if (record == 7)
        result = cfetch_timing_working_geometry(Timing);
    else
        result = vec4(0.0);
}
