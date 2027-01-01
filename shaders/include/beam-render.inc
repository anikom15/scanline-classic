// Filename: beam-render.inc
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
#include "common.inc"
#include "beam-math.inc"
#include "cfetch-display-beam-setup.inc"
#include "texture.inc"

// Include guard: the header is included once per compilation unit.
#ifndef BEAM_RENDER_INC
#define BEAM_RENDER_INC

// Reconstructs the stored frame at one point with the selected filter. Always reads level zero:
// the bicubic taps snap to texel centers, so implicit derivatives jump at texel boundaries and
// blend a coarser level into isolated pixels, which bloom displacement scatters over the picture.
//
// Parameters:
//   - `source`: packed frame image
//   - `uv`: source texture coordinate
//   - `texel`: reciprocal source size in xy
//   - `B`, `C`: Mitchell-Netravali parameters from beam_kernel
//   - `beam_filter_type`: debug filter selection
//
// Returns: the filtered color.
vec3 beam_sample(sampler2D source, vec2 uv, vec2 texel, float B, float C, float beam_filter_type)
{
#ifdef OPTION_DEBUG
    if (beam_filter_type >= 1.5) {
        return textureLod(source, uv, 0.0).rgb;
    }
    if (beam_filter_type >= 0.5) {
        return sample_bicubic_lod0(source, uv, texel, B, C);
    }
#endif  // OPTION_DEBUG

    return sample_bicubic_fast_lod0(source, uv, texel, B, C);
}

// Integrates the bloom field power over every mip level of the source. Each level is a
// full-field average, and the coarser levels are weighted down by their level.
//
// Parameters:
//   - `source`: packed frame image with a complete mip chain
//   - `source_size`: source dimensions in xy
//   - `field_height`: lines in one source field, from the setup
//   - `input_uv`: source texture coordinate of the sample
//   - `bloom`: bloom coefficient already scaled by the control
//
// Returns: the integrated bloom, zero when bloom is off or mipmapping is disabled.
float beam_integrate_bloom(sampler2D source, vec4 source_size, float field_height,
    vec2 input_uv, float bloom)
{
    float integrated_bloom = 0.0;
#ifdef ENABLE_MIPMAPPING
    if (bloom == 0.0) {
        return integrated_bloom;
    }
    // TODO: Restore textureQueryLevels(source) when RSLC HLSL lowering is fixed.
    // Beam inputs require complete mip chains.
    int n_lod = beam_full_mip_count(ivec2(source_size.xy));
    // Correct for non-information lines.
    float line_scale = source_size.y / field_height;
    for (int level = 0; level < n_lod; ++level) {
        vec3 mean_rgb = textureLod(source, input_uv, float(level)).rgb;
        integrated_bloom += beam_bloom_term(mean_rgb, line_scale, bloom, level, n_lod);
    }
#endif  // ENABLE_MIPMAPPING
    return integrated_bloom;
}

// Averages the filtered samples over the output pixel's footprint, so that no stored row is
// skipped. Each tap is one filtered sample; taps are spaced evenly over the footprint.
//
// Parameters:
//   - `source`: packed frame image
//   - `input_uv`: source texture coordinate of the center sample
//   - `source_size`: source dimensions in xy and reciprocals in zw
//   - `footprint`: footprint in stored rows
//   - `kernel`: vec2(B, C) from beam_kernel
//   - `beam_filter_type`: debug filter selection
//
// Returns: the averaged color, before clamping to non-negative.
vec3 beam_integrate_footprint(sampler2D source, vec2 input_uv, vec4 source_size,
    float footprint, vec2 kernel, float beam_filter_type)
{
    int taps = beam_vertical_taps(footprint);
    vec3 color = vec3(0.0);
    for (int tap = 0; tap < taps; ++tap) {
        float offset = beam_tap_offset(tap, taps, footprint, source_size.w);
        color += beam_sample(source, input_uv + vec2(0.0, offset), source_size.zw,
            kernel.x, kernel.y, beam_filter_type);
    }
    return color / float(taps);
}

// Renders one beam pass pixel from resolved state. Resolution has already checked the setup and
// fitted the surface; this procedure only maps and samples.
//
// Parameters:
//   - `source`: packed frame image
//   - `source_size`: source dimensions in xy and reciprocals in zw
//   - `frame`: resolved setup values
//   - `surface`: stored-frame mapping of the source
//   - `geometry`: geometry state, including the debug bypass
//   - `kernel`: vec2(B, C) from beam_kernel
//   - `bloom`: bloom coefficient already scaled by the control
//   - `beam_filter_type`: debug filter selection
//   - `uv`: output coordinate in [0,1]
//   - `output_step`: output pixel height in output coordinates
//
// Returns: non-negative color with the source alpha.
vec4 beam_render(sampler2D source, vec4 source_size, BeamFrame frame, BeamSurface surface,
    BeamGeometry geometry, vec2 kernel, float bloom, float beam_filter_type, vec2 uv,
    float output_step)
{
    vec2 geometry_uv;
#ifdef OPTION_FLAT
    geometry_uv = beam_screen_to_frame_flat(uv, frame.reference_scale, frame.mask_aspect,
        geometry);
#else
    geometry_uv = beam_screen_to_frame(uv, frame.reference_scale, frame.mask_aspect, geometry);
#endif  // OPTION_FLAT

    vec2 input_uv = beam_frame_to_source(geometry_uv, frame.active_center, surface);
    float integrated_bloom = beam_integrate_bloom(source, source_size, frame.field_height,
        input_uv, bloom);
    input_uv = clamp01(beam_frame_to_source(beam_bloom_uv(geometry_uv, integrated_bloom),
        frame.active_center, surface));

    float alpha = textureLod(source, input_uv, 0.0).a;
    float footprint = beam_row_footprint(surface.stored_size.y, output_step,
        frame.reference_scale.y, geometry);
    vec3 color = beam_integrate_footprint(source, input_uv, source_size, footprint, kernel,
        beam_filter_type);
    return vec4(max(color, 0.0), alpha);
}

#endif  // BEAM_RENDER_INC
