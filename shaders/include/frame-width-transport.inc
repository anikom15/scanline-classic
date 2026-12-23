// Filename: frame-width-transport.inc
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

#include "p64-width.inc"

#ifndef FRAME_WIDTH_TRANSPORT_INC
#define FRAME_WIDTH_TRANSPORT_INC

// Converts a binary64 transport value into its P64 width representation.
//
// Parameters:
//   - `width`: binary64 width at a compatibility boundary
//
// Returns: the identical low-first binary64 bits as a `P64Width`
P64Width frame_width_from_double(double width)
{
    uvec2 bits = unpackDouble2x32(width);
    return P64Width(bits.x, bits.y);
}

// Converts a P64 width to binary64 without performing floating-point arithmetic.
//
// Parameters:
//   - `width`: exact P64 width
//
// Returns: the identical low-first binary64 bits as a shader `double`
double frame_width_to_double(P64Width width)
{
    return packDouble2x32(uvec2(width.lo, width.hi));
}

// Tests positivity and finiteness using the software width predicate.
//
// Parameters:
//   - `width`: binary64 width at a compatibility boundary
//
// Returns: true for positive finite widths, false for zero, negative or nonfinite values
bool frame_width_positive_finite(double width)
{
    return p64_width_positive_finite(frame_width_from_double(width));
}

// Packs a width into the existing three-binary32 transport.
//
// Parameters:
//   - `width`: binary64 width at a compatibility boundary
//
// Returns: high, middle and low parts in the original rounding order
vec3 frame_width_pack(double width)
{
    return p64_width_pack(frame_width_from_double(width));
}

// Unpacks the existing three-binary32 transport at a binary64 compatibility boundary.
//
// Parameters:
//   - `parts`: high, middle and low components
//
// Returns: the original left-to-right sum represented as binary64
double frame_width_unpack(vec3 parts)
{
    return frame_width_to_double(p64_width_unpack(parts));
}

#endif  // FRAME_WIDTH_TRANSPORT_INC
