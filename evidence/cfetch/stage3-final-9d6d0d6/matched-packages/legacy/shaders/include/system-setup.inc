// Filename: system-setup.inc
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

#ifndef SYSTEM_SETUP_INC
#define SYSTEM_SETUP_INC

bool system_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == 3.0 && size.y == 1.0 && texelFetch(setup, ivec2(0, 0), 0).x == 2.0;
}

// Gaussian sigma, limit, gain, and polyphase tap count.
vec4 system_setup_bandlimit(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

float system_setup_noise_max_lod(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).x;
}

#endif  // SYSTEM_SETUP_INC
