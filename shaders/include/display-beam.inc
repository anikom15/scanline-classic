// Filename: display-beam.inc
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
//
#include "beam-render.inc"
#include "cfetch-display-beam-setup.inc"
#include "diagnostic.inc"

// Include guard: the header is included once per compilation unit.
#ifndef DISPLAY_BEAM_INC
#define DISPLAY_BEAM_INC

// Maps the stored frame onto the source texture.
//
// Parameters:
//   - `output_width`: stored frame width in samples
//   - `output_height`: stored frame height in rows, fitted to the source
//   - `source_size`: source texture dimensions in texels
//
// Returns: the stored-frame mapping, clamped to the source texture.
BeamSurface display_beam_surface(float output_width, float output_height, vec2 source_size)
{
    vec2 source_tex_size = max(source_size, vec2(1.0));
    vec2 stored_size = min(vec2(output_width, output_height), source_tex_size);
    vec2 uv_scale = stored_size / source_tex_size;
    return BeamSurface(stored_size, uv_scale);
}

// Resolves the setup and the source image into the renderer state, then renders the pixel.
// An invalid setup renders the diagnostic color and resolves nothing else: the controls are
// converted only after the setup check.
//
// Parameters:
//   - `source`: packed frame image
//   - `setup`: display beam setup texture
//   - `setup_size`: actual setup texture dimensions
//   - `source_size`: source dimensions in xy and reciprocals in zw
//   - `uv`: output coordinate in [0,1]
//   - `output_step`: output pixel height in output coordinates
//   - `controls`: raw beam controls, converted by beam_geometry after the check
//   - `beam_bloom`: bloom control in percent-scale units
//   - `beam_focus`: focus control in percent
//   - `beam_filter_type`: debug filter selection
//
// Returns: the output color with the source alpha, or the diagnostic color.
vec4 display_beam_resolve_and_render(sampler2D source, sampler2D setup, vec2 setup_size,
    vec4 source_size, vec2 uv, float output_step, BeamControls controls, float beam_bloom,
    float beam_focus, float beam_filter_type)
{
    if (!cfetch_display_beam_setup_valid(setup, setup_size)) {
        return diagnostic_nits(textureLod(source, uv, 0.0).a);
    }
    BeamGeometry geometry = beam_geometry(controls.deflection, controls.magnetic,
        controls.h_size, controls.v_size, controls.h_pos, controls.v_pos,
        controls.underscan_toggle, controls.underscan, controls.trapezoid, controls.corner,
        controls.s_h, controls.s_v, controls.bypass);
    BeamFrame frame = cfetch_display_beam_setup(setup);
    float output_height = beam_fitted_output_height(frame.presentation_height, source_size.y);
    BeamSurface surface = display_beam_surface(frame.output_width, output_height, source_size.xy);
    return beam_render(source, source_size, frame, surface, geometry, beam_kernel(beam_focus),
        beam_bloom * 0.07, beam_filter_type, uv, output_step);
}

#endif  // DISPLAY_BEAM_INC
