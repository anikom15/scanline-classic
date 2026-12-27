// Filename: cfetch-system-setup.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.

// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#ifndef CFETCH_SYSTEM_SETUP_INC
#define CFETCH_SYSTEM_SETUP_INC

// Exact texture width required by a valid system setup send.
#define CFETCH_SYSTEM_SETUP_WIDTH 3.0
// Exact texture height required by a valid system setup send.
#define CFETCH_SYSTEM_SETUP_HEIGHT 1.0
// System setup payload version accepted by the public fetch API.
#define CFETCH_SYSTEM_SETUP_VERSION 2.0

// Returns true for an exact 3 x 1 version-2 system setup texture.
//
// Parameters:
//   - `setup`: system setup texture to validate
//   - `size`: actual system setup texture dimensions
//
// Returns: true for an exact 3 x 1 version-2 texture, false otherwise.
bool cfetch_system_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_SYSTEM_SETUP_WIDTH
        && size.y == CFETCH_SYSTEM_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_SETUP_VERSION;
}

// Returns the bandlimit filter design.
//
// Parameters:
//   - `setup`: validated system setup texture
//
// Returns: Gaussian sigma in x, limit in y, gain in z, and tap count in w.
vec4 cfetch_system_setup_bandlimit(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the maximum texture mip level used by noise sampling.
//
// Parameters:
//   - `setup`: validated system setup texture
//
// Returns: maximum noise texture LOD.
float cfetch_system_setup_noise_max_lod(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).x;
}

#endif  // CFETCH_SYSTEM_SETUP_INC
