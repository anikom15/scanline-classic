// Filename: send-system-bandlimit-setup.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#include "cfetch-system-setup.inc"

#ifndef SEND_SYSTEM_BANDLIMIT_SETUP_INC
#define SEND_SYSTEM_BANDLIMIT_SETUP_INC

vec4 send_system_bandlimit_setup_record(sampler2D timing, vec2 timing_size,
    int record, float attenuation, float compensate_sinc, float filter_type,
    bool native_output, float version)
{
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return vec4(0.0);

    vec4 header = texelFetch(timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout))
        return vec4(0.0);

    if (record == 0)
        return vec4(version, filter_type, 0.0, 0.0);
    if (record != 1)
        return vec4(0.0);

    vec4 signal = cfetch_timing_yc_signal(timing);
    vec4 geometry = cfetch_timing_working_geometry(timing);
    float output_rate = native_output ? signal.y : geometry.z;
    GaussianFilter designed_filter;
    sys_bandlimit_design(signal.y, output_rate, attenuation,
        compensate_sinc, filter_type, designed_filter);
    return vec4(designed_filter.sigma, designed_filter.t_limit,
        designed_filter.gain, designed_filter.taps);
}

#endif  // SEND_SYSTEM_BANDLIMIT_SETUP_INC
