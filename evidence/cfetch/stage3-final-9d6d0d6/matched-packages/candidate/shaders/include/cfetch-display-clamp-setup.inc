// Filename: cfetch-display-clamp-setup.inc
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

#ifndef CFETCH_DISPLAY_CLAMP_SETUP_INC
#define CFETCH_DISPLAY_CLAMP_SETUP_INC

// Exact width required by a valid display clamp setup send.
#define CFETCH_DISPLAY_CLAMP_SETUP_WIDTH 7.0
// Exact height required by a valid display clamp setup send.
#define CFETCH_DISPLAY_CLAMP_SETUP_HEIGHT 1.0
// Payload version accepted by the display clamp fetch API.
#define CFETCH_DISPLAY_CLAMP_SETUP_VERSION 1.0

// Returns true for an exact 7 x 1 version-1 display clamp setup texture.
//
// Parameters:
//   - `setup`: display clamp setup texture to validate
//   - `size`: actual display clamp setup texture dimensions
//
// Returns: true for a valid setup texture, false otherwise.
bool cfetch_display_clamp_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_DISPLAY_CLAMP_SETUP_WIDTH
        && size.y == CFETCH_DISPLAY_CLAMP_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_DISPLAY_CLAMP_SETUP_VERSION;
}

// Returns the setup version, mode and clamp widths.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: payload version in x, mode in y, width in z and base width in w.
vec4 cfetch_display_clamp_setup_frame(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0);
}

// Returns working storage and raster-fit state.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: data length in x, packed width in y, clock factor in z and
//   line-tracking flag in w.
vec4 cfetch_display_clamp_setup_dimensions(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns active-image placement and horizontal sync.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: active left in x, top in y, active height in z and horizontal sync
//   in w.
vec4 cfetch_display_clamp_setup_active(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0);
}

// Returns vertical sync and horizontal clamp limits.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: vertical sync in x, horizontal porch end in y, maximum porch
//   clocks in z and guard clocks in w.
vec4 cfetch_display_clamp_setup_limits(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0);
}

// Returns the raster line pattern and field-line count.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: alternating line widths and nominal field-line count.
vec4 cfetch_display_clamp_setup_pattern(sampler2D setup)
{
    return texelFetch(setup, ivec2(4, 0), 0);
}

// Returns timing exception metadata and the selected raster exception.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: timing exception count and offset in x and y, selected raster
//   exception line in z and clock delta in w.
vec4 cfetch_display_clamp_setup_raster(sampler2D setup)
{
    return texelFetch(setup, ivec2(5, 0), 0);
}

// Returns the legacy horizontal phase parameters.
//
// Parameters:
//   - `setup`: validated display clamp setup texture
//
// Returns: legacy phase divisor in x, phase multiplier in y, and reserved
//   values in z and w.
vec4 cfetch_display_clamp_setup_legacy_phase(sampler2D setup)
{
    return texelFetch(setup, ivec2(6, 0), 0);
}

#endif  // CFETCH_DISPLAY_CLAMP_SETUP_INC
