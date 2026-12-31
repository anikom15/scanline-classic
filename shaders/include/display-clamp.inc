// Filename: display-clamp.inc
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

#include "clamp-timing.inc"
#include "clamp-render.inc"

#ifndef DISPLAY_CLAMP_INC
#define DISPLAY_CLAMP_INC

// Procedure: the clamp image pass in the working domain. Resolves the setup and the
// output index, then renders. Reads the source and setup textures.
//
// Parameters:
//   - `source`, `source_size`: packed samples and their texture size
//   - `setup`, `setup_size`: clamp setup texture and its size
//   - `output_size`: output texture size
//   - `pixel`: output pixel coordinate in the packed texture
//   - `frame`: frame counter for the sample walk
//   - `count`: maximum taps per line
//   - `mask`: per-channel mask; 1 subtracts the reference
//
// Returns: `clamp_diagnostic` when the setup or the textures are invalid; zero outside the
// stored data; otherwise the corrected sample
vec4 display_clamp_working(sampler2D source, vec2 source_size, sampler2D setup, vec2 setup_size,
    vec2 output_size, vec2 pixel, uint frame, float count, vec4 mask)
{
    ClampState state;
    DSPStorage storage;
    if (!clamp_read_setup(setup, setup_size, source_size, output_size, state, storage))
        return clamp_diagnostic(diagnostic_input_alpha(source, pixel));
    int index;
    if (!clamp_output_index(storage, pixel, index))
        return vec4(0.0);
    return clamp_render_working(source, storage, state, index, frame, count, mask);
}

// Procedure: the clamp image pass in the native pixel domain. Resolves the setup and the
// output index, then renders. Reads the source and setup textures.
//
// Parameters: as for `display_clamp_working`.
//
// Returns: as for `display_clamp_working`
vec4 display_clamp_pixel(sampler2D source, vec2 source_size, sampler2D setup, vec2 setup_size,
    vec2 output_size, vec2 pixel, uint frame, float count, vec4 mask)
{
    ClampState state;
    DSPStorage storage;
    if (!clamp_read_setup(setup, setup_size, source_size, output_size, state, storage))
        return clamp_diagnostic(diagnostic_input_alpha(source, pixel));
    int index;
    if (!clamp_output_index(storage, pixel, index))
        return vec4(0.0);
    return clamp_render_pixel(source, storage, state, index, frame, count, mask);
}

#endif  // DISPLAY_CLAMP_INC
