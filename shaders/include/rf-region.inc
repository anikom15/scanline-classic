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
#include "rf-taps.inc"

#ifndef RF_REGION_INC
#define RF_REGION_INC

// Returns the RF channel filter set for a line standard and region.
//
// Parameters:
//   - `line_standard`: 525.0 or 625.0 from timing_profile_line_standard()
//   - `region_select_625`: 625-line region menu value
//
// Returns: the generated IQ_RF_SET_* channel, or -1 for an invalid line
//   standard or region. 525-line timing always uses System M/N.
int rf_region_filter_set(float line_standard, float region_select_625)
{
    const float REGION_625_G = 0.0;
    const float REGION_625_I = 1.0;
    const float REGION_625_B = 2.0;
    const float REGION_625_H = 3.0;
    const float REGION_625_N = 4.0;
    const float REGION_625_DK = 5.0;

    if (line_standard == 525.0)
        return IQ_RF_SET_M_N;
    if (line_standard != 625.0)
        return -1;
    float region = region_resolve_625(region_select_625);
    if (region < REGION_625_G || region > REGION_625_DK || region != floor(region))
        return -1;
    if (region == REGION_625_G || region == REGION_625_B)
        return IQ_RF_SET_B_G;
    if (region == REGION_625_H)
        return IQ_RF_SET_H;
    if (region == REGION_625_I)
        return IQ_RF_SET_I;
    if (region == REGION_625_N)
        return IQ_RF_SET_M_N;
    return IQ_RF_SET_D_K;
}

#endif  // RF_REGION_INC
