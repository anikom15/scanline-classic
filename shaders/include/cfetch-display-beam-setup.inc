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
#define CFETCH_DISPLAY_BEAM_SETUP_VERSION 4.0

// Frame values resolved by the display beam setup send. The send validates them, so the beam
// pass reads them without checks.
//   - mask_aspect: selected display aspect, width over height
//   - output_width: stored frame width in samples; may be fractional
//   - presentation_height: lines in the presented frame before the integer fit
//   - reference_scale: fill magnification of the 4:3 raster per axis, at least one
//   - field_height: lines in one source field; bloom uses it
//   - active_center: active image center minus frame center, in frame units
struct BeamFrame {
    float mask_aspect;
    float output_width;
    float presentation_height;
    vec2 reference_scale;
    float field_height;
    vec2 active_center;
};

// Returns true for an exact 3 x 1 version-4 display beam setup texture.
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

// Unpacks the resolved frame values from a validated setup texture.
//
// Parameters:
//   - `setup`: validated display beam setup texture
//
// Returns: the resolved beam frame.
BeamFrame cfetch_display_beam_setup(sampler2D setup)
{
    vec4 header = texelFetch(setup, ivec2(0, 0), 0);
    vec4 scale = texelFetch(setup, ivec2(1, 0), 0);
    vec4 center = texelFetch(setup, ivec2(2, 0), 0);
    return BeamFrame(header.y, header.z, header.w, scale.xy, scale.z, center.xy);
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
    float presentation_height = cfetch_display_beam_setup(setup).presentation_height;
    float scale = max(floor(source_height / max(presentation_height, 1.0)), 1.0);
    return presentation_height * scale;
}

#endif  // CFETCH_DISPLAY_BEAM_SETUP_INC
