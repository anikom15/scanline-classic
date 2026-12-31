// Filename: contract-phase.inc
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

#include "phase.inc"

#ifndef CONTRACT_PHASE_INC
#define CONTRACT_PHASE_INC

// Contract getters are independently callable; derive values from profile or
// leaf APIs rather than calling another `contract_*` getter.

// Initial carrier phase is for downstream reconstruction only; it must not
// shift the packed storage grid, which remains anchored to geometry and line carry.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy phase behavior
//   - `source_height`: selects progressive or interlaced timing
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half toggle the first-field parity
//   - `phase_zero`: phase offset in degrees, restricted to [-180, 180]
//   - `receiver_carrier_parts`: integral decimal MHz limbs below 11 MHz, with
//     quarter-Hz precision, or a negative first component for the profile carrier
//
// Returns: fractional cycles, or quiet NaN for unsupported inputs
float contract_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    return phase_initial_subcarrier(
        mode, source_height, frame_count, field_odd, phase_zero, receiver_carrier_parts);
}

#endif  // CONTRACT_PHASE_INC
