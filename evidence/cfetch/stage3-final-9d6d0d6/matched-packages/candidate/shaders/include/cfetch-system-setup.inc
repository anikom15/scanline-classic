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
// Compatibility version for legacy combined system setup payloads.
#define CFETCH_SYSTEM_SETUP_LEGACY_VERSION 2.0
// Version for combined SD bandlimit and DSP noise setup payloads.
#define CFETCH_SYSTEM_SETUP_COMBINED_VERSION 3.0
// Version for SD bandlimit-only setup payloads.
#define CFETCH_SYSTEM_SETUP_BANDLIMIT_VERSION 4.0
// Version for native-domain VGA bandlimit-only setup payloads.
#define CFETCH_SYSTEM_SETUP_VGA_BANDLIMIT_VERSION 5.0

// Returns true for a supported exact 3 x 1 system setup texture.
//
// Parameters:
//   - `setup`: system setup texture to validate
//   - `size`: actual system setup texture dimensions
//
// Returns: true for a supported version 2.0, 3.0, 4.0 or 5.0 layout,
//   false otherwise.
bool cfetch_system_setup_valid(sampler2D setup, vec2 size)
{
    if (size.x != CFETCH_SYSTEM_SETUP_WIDTH || size.y != CFETCH_SYSTEM_SETUP_HEIGHT)
        return false;
    float version = texelFetch(setup, ivec2(0, 0), 0).x;
    return version == CFETCH_SYSTEM_SETUP_LEGACY_VERSION
        || version == CFETCH_SYSTEM_SETUP_COMBINED_VERSION
        || version == CFETCH_SYSTEM_SETUP_BANDLIMIT_VERSION
        || version == CFETCH_SYSTEM_SETUP_VGA_BANDLIMIT_VERSION;
}

// Returns true when the setup includes an SD bandlimit design.
//
// Parameters:
//   - `setup`: system setup texture
//   - `size`: actual system setup texture dimensions
//
// Returns: true for combined, legacy combined, or SD-only setup variants.
bool cfetch_system_setup_sd_bandlimit_valid(sampler2D setup, vec2 size)
{
    if (!cfetch_system_setup_valid(setup, size))
        return false;
    float version = texelFetch(setup, ivec2(0, 0), 0).x;
    return version == CFETCH_SYSTEM_SETUP_LEGACY_VERSION
        || version == CFETCH_SYSTEM_SETUP_COMBINED_VERSION
        || version == CFETCH_SYSTEM_SETUP_BANDLIMIT_VERSION;
}

// Returns true when the setup includes the native-domain VGA bandlimit design.
//
// Parameters:
//   - `setup`: system setup texture
//   - `size`: actual system setup texture dimensions
//
// Returns: true only for the VGA bandlimit-only setup variant.
bool cfetch_system_setup_vga_bandlimit_valid(sampler2D setup, vec2 size)
{
    return cfetch_system_setup_valid(setup, size)
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_SETUP_VGA_BANDLIMIT_VERSION;
}

// Returns true when the setup includes the DSP noise maximum LOD.
//
// Parameters:
//   - `setup`: system setup texture
//   - `size`: actual system setup texture dimensions
//
// Returns: true for legacy or current combined setup variants.
bool cfetch_system_setup_noise_valid(sampler2D setup, vec2 size)
{
    if (!cfetch_system_setup_valid(setup, size))
        return false;
    float version = texelFetch(setup, ivec2(0, 0), 0).x;
    return version == CFETCH_SYSTEM_SETUP_LEGACY_VERSION
        || version == CFETCH_SYSTEM_SETUP_COMBINED_VERSION;
}

// Returns the SD bandlimit filter design.
//
// Parameters:
//   - `setup`: validated system setup texture
//
// Returns: Gaussian sigma in x, limit in y, gain in z, and tap count in w.
vec4 cfetch_system_setup_bandlimit(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the native-domain VGA bandlimit filter design.
//
// Parameters:
//   - `setup`: validated system setup texture
//
// Returns: Gaussian sigma in x, limit in y, gain in z, and tap count in w.
vec4 cfetch_system_setup_bandlimit_vga(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the filter type used to generate the transported bandlimit design.
//
// Parameters:
//   - `setup`: validated system setup texture
//
// Returns: 0 for Gaussian or 1 for Butterworth.
float cfetch_system_setup_filter_type(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0).y;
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
