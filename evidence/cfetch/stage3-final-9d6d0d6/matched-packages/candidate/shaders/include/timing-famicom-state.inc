// Filename: timing-famicom-state.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#include "timing-properties.inc"
#include "timing-carrier-data.inc"

#ifndef TIMING_FAMICOM_STATE_INC
#define TIMING_FAMICOM_STATE_INC

// Returns exact carrier numerator/denominator and even/odd field clocks for
// the selected Famicom scan, or zero when that state is unavailable.
vec4 timing_famicom_gate_state(int mode, float interlaced)
{
    if (mode < 1 || mode > 4)
        return vec4(0.0);
    uvec4 ratio = timing_profile_pixel_ratio_components(mode);
    uint scan = interlaced > 0.5 ? 2u : 0u;
    uvec4 clocks = timing_profile_field_clock_numerators(mode);
    uvec4 divisors = timing_profile_field_clock_denominators(mode);
    if (ratio.x != TIMING_PIXEL_RATIO_RELATIVE || ratio.y == 0u || ratio.z == 0u
        || ratio.y > 16777216u || ratio.z > 16777216u
        || divisors[scan] != 1u || divisors[scan + 1u] != 1u
        || clocks[scan] > 16777216u || clocks[scan + 1u] > 16777216u)
        return vec4(0.0);
    return vec4(float(ratio.z), float(ratio.y), float(clocks[scan]), float(clocks[scan + 1u]));
}

#endif  // TIMING_FAMICOM_STATE_INC
