// Filename: display-output-width.inc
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

#include "frame-width-transport.inc"

#ifndef DISPLAY_OUTPUT_WIDTH_INC
#define DISPLAY_OUTPUT_WIDTH_INC

// Computes the fixed output width, exactly half the working width, with a minimum of one.
//
// Parameters:
//   - `working_width`: exact software width
//
// Returns: max(1, working_width / 2), rounded according to the P64 width contract
P64Width p64_display_component_output_width(P64Width working_width)
{
    return p64_width_half_min_one(working_width);
}

// Compatibility adapter for callers that still transport widths as binary64.
//
// Parameters:
//   - `working_width`: binary64 width at a compatibility boundary
//
// Returns: the P64 output width re-encoded as binary64
// Returns: the P64 output width re-encoded as binary64
double display_component_output_width(double working_width)
{
    P64Width output_width = p64_display_component_output_width(
        frame_width_from_double(working_width));
    return frame_width_to_double(output_width);
}

#endif  // DISPLAY_OUTPUT_WIDTH_INC
