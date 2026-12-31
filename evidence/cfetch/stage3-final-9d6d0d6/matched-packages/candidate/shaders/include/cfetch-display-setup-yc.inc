// Filename: cfetch-display-setup-yc.inc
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

#ifndef CFETCH_DISPLAY_SETUP_YC_INC
#define CFETCH_DISPLAY_SETUP_YC_INC

// Exact texture width required by a valid Y/C display setup send.
#define CFETCH_DISPLAY_SETUP_YC_WIDTH 512.0
// Exact texture height required by a valid Y/C display setup send.
#define CFETCH_DISPLAY_SETUP_YC_HEIGHT 1.0
// Y/C display setup payload version accepted by the public fetch API.
#define CFETCH_DISPLAY_SETUP_YC_VERSION 6.0

// Returns true for an exact 512 x 1 version-6 Y/C display setup texture.
//
// Parameters:
//   - `setup`: Y/C display setup texture to validate
//   - `size`: actual Y/C display setup texture dimensions
//
// Returns: true for an exact 512 x 1 version-6 texture, false otherwise.
bool cfetch_display_setup_yc_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_DISPLAY_SETUP_YC_WIDTH
        && size.y == CFETCH_DISPLAY_SETUP_YC_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_DISPLAY_SETUP_YC_VERSION;
}

// Returns the composite-video prefilter design.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: composite-video prefilter coefficients and design state.
vec4 cfetch_display_setup_yc_cv_filter(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the composite receiver state.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: receiver mode, decoder/filter state, and displayed carrier state.
vec4 cfetch_display_setup_yc_cv_receiver(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0);
}

// Returns Y/C sharpening filter coefficients.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: Y/C sharpening filter coefficient vector.
vec4 cfetch_display_setup_yc_sharpen_filters(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0);
}

// Returns Y/C sharpening parameters.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: Y/C sharpening parameter vector.
vec4 cfetch_display_setup_yc_sharpen_params(sampler2D setup)
{
    return texelFetch(setup, ivec2(4, 0), 0);
}

// Returns decoder state.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: phase in x, receiver state in y, decoder PAL selection in z,
//   and decoder setup in w.
vec4 cfetch_display_setup_yc_decoder(sampler2D setup)
{
    return texelFetch(setup, ivec2(5, 0), 0);
}

// Returns the Y display-filter design.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: Y display-filter coefficients and design state.
vec4 cfetch_display_setup_yc_y_filter(sampler2D setup)
{
    return texelFetch(setup, ivec2(6, 0), 0);
}

// Returns the C display-filter design.
//
// Parameters:
//   - `setup`: validated Y/C display setup texture
//
// Returns: C display-filter coefficients and design state.
vec4 cfetch_display_setup_yc_c_filter(sampler2D setup)
{
    return texelFetch(setup, ivec2(7, 0), 0);
}

// Fetch the display composite normalization from a validated setup texture.
vec3 cfetch_display_setup_yc_cv_notch_normalization(sampler2D setup)
{
    return texelFetch(setup, ivec2(8, 0), 0).xyz;
}

// First coefficient record after the display setup yc metadata.
const int CFETCH_DISPLAY_SETUP_YC_TAP_START = 9;

// Fetch the two carrier weights and the DC window weight for a composite tap.
vec4 cfetch_display_setup_yc_cv_tap(sampler2D setup, int tap)
{
    return texelFetch(setup, ivec2(CFETCH_DISPLAY_SETUP_YC_TAP_START + tap, 0), 0);
}

// Fetch the two sharpening weights at a nonnegative distance from the center.
// Sharpening taps are stored from the right edge toward the YBR records.
vec2 cfetch_display_setup_yc_sharpen_tap(sampler2D setup, int distance)
{
    return texelFetch(setup, ivec2(int(CFETCH_DISPLAY_SETUP_YC_WIDTH) - 1 - distance, 0), 0).xy;
}

// First YBR window record after the reserved composite tap range.
const int CFETCH_DISPLAY_SETUP_YC_YBR_TAP_START = 256;

// Fetch the fixed Y and C Kaiser window weights for a tap in convolution order.
vec2 cfetch_display_setup_yc_ybr_tap(sampler2D setup, int tap)
{
    return texelFetch(setup, ivec2(CFETCH_DISPLAY_SETUP_YC_YBR_TAP_START + tap, 0), 0).xy;
}

#endif  // CFETCH_DISPLAY_SETUP_YC_INC
