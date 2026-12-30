// Filename: contract-field-rate.inc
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

#include "timing-properties.inc"
#include "timing-field-rate.inc"

#ifndef CONTRACT_FIELD_RATE_INC
#define CONTRACT_FIELD_RATE_INC

// Contract getters are independently callable; derive values from profile or
// leaf APIs rather than calling another `contract_*` getter.

// Returns the current field rate multiplied by the number of shader subframes.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: values greater than one half toggle the first-field parity
//   - `total_subframes`: shader subframe count, from 1 through 16
//
// Returns: the rounded field rate, or NaN for invalid inputs or missing lookup data
float contract_subframe_field_rate(
    int mode, float source_height, uint frame_count, float field_odd,
    uint total_subframes)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (mode <= 0 || total_subframes == 0u || total_subframes > 16u)
        return invalid;
    float scan_mode = timing_profile_v_mode(mode, source_height, 5.0);
    float first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(scan_mode == 5.0 || scan_mode == 6.0)
        || !(first_odd == 0.0 || first_odd == 1.0))
        return invalid;
    uint odd = (frame_count % 2u + uint(first_odd)
        + (field_odd > 0.5 ? 1u : 0u)) % 2u;
    uint index = (scan_mode > 5.5 ? 2u : 0u) + odd;
    uvec4 numerators = timing_profile_field_clock_numerators(mode);
    uvec4 denominators = timing_profile_field_clock_denominators(mode);
    if (numerators[index] == 0u || denominators[index] != 1u)
        return invalid;
    return uintBitsToFloat(timing_profile_subframe_field_rate_bits(
        mode, numerators[index], total_subframes));
}

#endif  // CONTRACT_FIELD_RATE_INC
