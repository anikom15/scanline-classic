#include "timing-properties.inc"
#include "contract-field-rate.inc"
// Filename: signal-standard.inc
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

#ifndef SIGNAL_STANDARD_INC
#define SIGNAL_STANDARD_INC

// Returns the timing profile's PAL value as 0/1. Negative mode delegates with
// fallback 0 and takes precedence over debug_pal; otherwise debug_pal > 0.5
// forces PAL. Otherwise the generated profile field rate selects the fallback.
float signal_pal(int mode, float source_height, uint frame_count, float field_odd,
                 float debug_pal)
{
    if (mode < 0)
        return timing_profile_pal(mode, 0.0);
    if (debug_pal > 0.5)
        return 1.0;
    float field_rate = contract_subframe_field_rate(
        mode, source_height, frame_count, field_odd, 1u);
    if (!(field_rate > 0.0) || isinf(field_rate))
        return uintBitsToFloat(0x7fc00000u);
    return timing_profile_pal(mode, field_rate <= 55.0 ? 1.0 : 0.0);
}

#endif  // SIGNAL_STANDARD_INC
