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

#ifndef RF_REGION_INC
#define RF_REGION_INC

// original_fps selects 525/625 timing; region_select_625 is the 625-line menu value.
// Returns (upper bandwidth in MHz, rolloff) for that region; invalid timing or
// region selection returns a pair of NaNs. 525-line timing uses fixed defaults.
vec2 rf_region_upper_parameters(float original_fps, float region_select_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(original_fps > 0.0) || isinf(original_fps))
        return vec2(invalid, invalid);
    if (original_fps > 55.0)
        return vec2(4.2, 0.55);
    float region = region_resolve_625(region_select_625);
    if (region < 0.0 || region > 5.0 || region != floor(region))
        return vec2(invalid, invalid);
    if (region < 0.5)
        return vec2(5.0, 1.066);
    if (region < 1.5)
        return vec2(5.5, 1.25);
    if (region < 3.5)
        return vec2(5.0, 1.066);
    if (region < 4.5)
        return vec2(4.2, 0.55);
    return vec2(6.0, 0.57);
}

// Reads explicit upper bandwidth/rolloff from global settings when region mode is
// enabled; otherwise derives them from the refresh rate and selected 625-line region.
// Returns the same (MHz, rolloff) pair as rf_region_upper_parameters; invalid
// automatic region settings propagate as NaNs.
vec2 iq_rf_upper_parameters(float original_fps)
{
    if (global.IQ_RF_REGION_MODE > 0.5)
        return vec2(global.IQ_RF_UPPER_BANDWIDTH, global.IQ_RF_UPPER_ROLLOFF);
    vec2 region_values = rf_region_upper_parameters(original_fps, global.REGION_SELECT_625);
    return region_values;
}

#endif  // RF_REGION_INC
