// Filename: cfetch-display-beam-setup.inc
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

#ifndef CFETCH_DISPLAY_BEAM_SETUP_INC
#define CFETCH_DISPLAY_BEAM_SETUP_INC

// Exact width required by a valid display beam setup send.
#define CFETCH_DISPLAY_BEAM_SETUP_WIDTH 3.0
// Exact height required by a valid display beam setup send.
#define CFETCH_DISPLAY_BEAM_SETUP_HEIGHT 1.0
// Payload version accepted by the display beam fetch API.
#define CFETCH_DISPLAY_BEAM_SETUP_VERSION 3.0

// Returns true for an exact 3 x 1 version-3 display beam setup texture.
//
// Parameters:
//   - `setup`: display beam setup texture to validate
//   - `size`: actual display beam setup texture dimensions
//
// Returns: true for a valid setup texture, false otherwise.
bool cfetch_display_beam_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_DISPLAY_BEAM_SETUP_WIDTH
        && size.y == CFETCH_DISPLAY_BEAM_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_DISPLAY_BEAM_SETUP_VERSION;
}

// Returns the display frame geometry record.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//
// Returns: mask aspect in y, original width in z and original height in w;
//   x contains the payload version.
vec4 cfetch_display_beam_setup_frame(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0);
}

// Returns the output geometry record.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//
// Returns: full frame height in x, interlace flag in y, output width in z and
//   presentation height in w.
vec4 cfetch_display_beam_setup_output(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the beam output height fitted to the actual source image height.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//   - `source_height`: actual Source image height in pixels
//
// Returns: the largest integer multiple of presentation height not exceeding
//   the input height, or one presentation-height unit when the input is shorter.
float cfetch_display_beam_setup_output_height(sampler2D setup, float source_height)
{
    float presentation_height = cfetch_display_beam_setup_output(setup).w;
    float scale = max(floor(source_height / max(presentation_height, 1.0)), 1.0);
    return presentation_height * scale;
}

// Returns the active image center in normalized coordinates.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//
// Returns: active center x and y.
vec2 cfetch_display_beam_setup_active_center(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).xy;
}

// Returns the source pixel aspect ratio.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//
// Returns: source pixel width divided by height.
float cfetch_display_beam_setup_pixel_aspect(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).z;
}

#endif  // CFETCH_DISPLAY_BEAM_SETUP_INC
