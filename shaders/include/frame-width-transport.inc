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

#ifndef FRAME_WIDTH_TRANSPORT_INC
#define FRAME_WIDTH_TRANSPORT_INC

// Compare against the binary64 maximum without a double isinf intrinsic.
bool frame_width_positive_finite(double width)
{
    return width > 0.0lf && width <= 1.7976931348623157e308lf;
}

// Frame widths between 1 and 2^31 retain all binary64 bits in three floats.
vec3 frame_width_pack(double width)
{
    float high = float(width);
    if (isnan(high) || isinf(high))
        return vec3(high, 0.0, 0.0);
    precise double remainder = width - double(high);
    float middle = float(remainder);
    float low = float(remainder - double(middle));
    return vec3(high, middle, low);
}

double frame_width_unpack(vec3 parts)
{
    return (double(parts.x) + double(parts.y)) + double(parts.z);
}

#endif  // FRAME_WIDTH_TRANSPORT_INC
