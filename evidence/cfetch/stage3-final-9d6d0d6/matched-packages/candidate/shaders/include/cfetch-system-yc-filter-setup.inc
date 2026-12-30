// Filename: cfetch-system-yc-filter-setup.inc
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

#ifndef CFETCH_SYSTEM_YC_FILTER_SETUP_INC
#define CFETCH_SYSTEM_YC_FILTER_SETUP_INC

// Exact width required by a valid system Y/C filter setup send.
#define CFETCH_SYSTEM_YC_FILTER_SETUP_WIDTH 128.0
// Exact height required by a valid system Y/C filter setup send.
#define CFETCH_SYSTEM_YC_FILTER_SETUP_HEIGHT 1.0
// Payload version accepted by the system Y/C filter fetch API.
#define CFETCH_SYSTEM_YC_FILTER_SETUP_VERSION 2.0

// Returns true for an exact 128 x 1 version-2 Y/C filter setup texture.
//
// Parameters:
//   - `setup`: system Y/C filter setup texture to validate
//   - `size`: actual system Y/C filter setup texture dimensions
//
// Returns: true for a valid filter setup texture, false otherwise.
bool cfetch_system_yc_filter_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_SYSTEM_YC_FILTER_SETUP_WIDTH
        && size.y == CFETCH_SYSTEM_YC_FILTER_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_YC_FILTER_SETUP_VERSION;
}

// Returns the filter type used to generate the transported designs.
//
// Parameters:
//   - `setup`: validated system Y/C filter setup texture
//
// Returns: 0 for Gaussian or 1 for Butterworth.
float cfetch_system_yc_filter_type(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0).y;
}

// Returns the transported system Y/luma filter design.
//
// Parameters:
//   - `setup`: validated system Y/C filter setup texture
//
// Returns: filter parameter in x, tap count in y, gain in z and delay in w.
vec4 cfetch_system_yc_luma_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the transported system C/chroma filter design.
//
// Parameters:
//   - `setup`: validated system Y/C filter setup texture
//
// Returns: filter parameter in x, gain in y, chroma frequency in z and trap
//   frequency in w.
vec4 cfetch_system_yc_chroma_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0);
}

// Returns the timing state for the transported chroma filter.
//
// Parameters:
//   - `setup`: validated system Y/C filter setup texture
//
// Returns: tap count in x, chroma delay in y, trap filter parameter in z and
//   trap tap count in w.
vec4 cfetch_system_yc_chroma_filter_timing(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0);
}

// Fetch the system Y/C normalization from a validated setup texture.
vec3 cfetch_system_yc_trap_normalization(sampler2D setup)
{
    return texelFetch(setup, ivec2(4, 0), 0).xyz;
}

// First coefficient record after the system yc filter setup metadata.
const int CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START = 5;

// Fetch the luma weight, chroma weight, trap carrier weight and trap DC weight.
vec4 cfetch_system_yc_filter_tap(sampler2D setup, int tap)
{
    return texelFetch(setup, ivec2(CFETCH_SYSTEM_YC_FILTER_SETUP_TAP_START + tap, 0), 0);
}

#endif  // CFETCH_SYSTEM_YC_FILTER_SETUP_INC
