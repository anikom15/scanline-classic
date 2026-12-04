// Filename: rf-region.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include "region-select.inc"

#ifndef RF_REGION_INC
#define RF_REGION_INC

// original_fps selects 525/625 timing; region_select_625 is the 625-line menu value.
// Returns (upper bandwidth in MHz, rolloff) for that region; invalid timing or
// region selection returns a pair of NaNs. 525-line timing uses fixed defaults.
vec2 rf_region_upper_parameters(float original_fps, float region_select_625)
{
    const float LINE_FAMILY_FPS_BOUNDARY = 55.0;
    const float REGION_625_G = 0.0;
    const float REGION_625_I = 1.0;
    const float REGION_625_B = 2.0;
    const float REGION_625_H = 3.0;
    const float REGION_625_N = 4.0;
    const float REGION_625_DK = 5.0;
    const vec2 RF_UPPER_M_N = vec2(4.2, 0.55);
    const vec2 RF_UPPER_B_G_H = vec2(5.0, 1.066);
    const vec2 RF_UPPER_I = vec2(5.5, 1.25);
    const vec2 RF_UPPER_DK = vec2(6.0, 0.57);

    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(original_fps > 0.0) || isinf(original_fps))
        return vec2(invalid, invalid);
    if (original_fps > LINE_FAMILY_FPS_BOUNDARY)
        return RF_UPPER_M_N;
    float region = region_resolve_625(region_select_625);
    if (region < REGION_625_G || region > REGION_625_DK || region != floor(region))
        return vec2(invalid, invalid);
    if (region == REGION_625_G || region == REGION_625_B || region == REGION_625_H)
        return RF_UPPER_B_G_H;
    if (region == REGION_625_I)
        return RF_UPPER_I;
    if (region == REGION_625_N)
        return RF_UPPER_M_N;
    return RF_UPPER_DK;
}

// Select explicit bandwidth/rolloff or derive them from timing and region.
// Invalid automatic region settings propagate as NaNs.
vec2 iq_rf_upper_parameters(
    float original_fps, float region_select_625,
    float region_mode, float upper_bandwidth, float upper_rolloff
)
{
    if (region_mode > 0.5)
        return vec2(upper_bandwidth, upper_rolloff);
    vec2 region_values = rf_region_upper_parameters(original_fps, region_select_625);
    return region_values;
}

#endif  // RF_REGION_INC
