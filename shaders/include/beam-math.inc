// Filename: beam-math.inc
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
#include "geometry.inc"

// Include guard: the header is included once per compilation unit.
#ifndef BEAM_MATH_INC
#define BEAM_MATH_INC

// Beam controls, converted once from percent and degrees. Pure functions take these values and
// never read push constants.
//   - deflection: deflection angle in degrees; at most 4 means no deflection distortion
//   - size: electronic size per axis, underscan applied
//   - offset: electronic position per axis, zero when centered
//   - theta: deflection half-angle term in radians, radians(deflection / 4)
//   - magnetic: magnetic correction strength as a fraction
//   - bypass: debug geometry bypass, which skips deflection, positioning and corrections
//   - trapezoid, corner: service correction strengths as fractions
//   - s_correction: horizontal and vertical S-correction strengths as fractions
struct BeamGeometry {
    float deflection;
    vec2 size;
    vec2 offset;
    float theta;
    float magnetic;
    bool bypass;
    float trapezoid;
    float corner;
    vec2 s_correction;
};

// Resolved stored-frame mapping for one source image.
//   - stored_size: stored frame in samples and rows, at most the source texture
//   - uv_scale: stored frame over the source texture, per axis; the stored data starts at the
//     texture origin, so its center is uv_scale / 2
struct BeamSurface {
    vec2 stored_size;
    vec2 uv_scale;
};

// Raw beam controls as the fragment stage reads them, before conversion. They are collected
// without computing anything, so an invalid setup resolves nothing else.
//   - deflection, magnetic, h_size, v_size, h_pos, v_pos, underscan_toggle, underscan: as beam_geometry
//   - trapezoid, corner, s_h, s_v: service correction strengths in percent
//   - bypass: debug geometry bypass
struct BeamControls {
    float deflection;
    float magnetic;
    float h_size;
    float v_size;
    float h_pos;
    float v_pos;
    float underscan_toggle;
    float underscan;
    float trapezoid;
    float corner;
    float s_h;
    float s_v;
    bool bypass;
};

// Converts the raw beam controls into the geometry state.
//
// Parameters:
//   - `deflection`: deflection angle in degrees
//   - `magnetic`: magnetic correction in percent
//   - `h_size`, `v_size`: electronic size in percent, 50 is unity
//   - `h_pos`, `v_pos`: electronic position in percent, 50 is centered
//   - `underscan_toggle`: nonzero when underscan applies
//   - `underscan`: underscan in percent
//   - `trapezoid`, `corner`: service correction strengths in percent
//   - `s_h`, `s_v`: S-correction strengths in percent
//   - `bypass`: debug geometry bypass
//
// Returns: the geometry state.
BeamGeometry beam_geometry(float deflection, float magnetic, float h_size, float v_size,
    float h_pos, float v_pos, float underscan_toggle, float underscan, float trapezoid,
    float corner, float s_h, float s_v, bool bypass)
{
    float underscan_scale = (underscan_toggle > 0.5) ? (1.0 - (underscan * 0.01)) : 1.0;
    return BeamGeometry(
        deflection,
        vec2(h_size / 50.0, v_size / 50.0) * underscan_scale,
        vec2((h_pos - 50.0) / 50.0, (v_pos - 50.0) / 50.0),
        radians(deflection / 4.0),
        magnetic * 0.01,
        bypass,
        trapezoid * 0.01,
        corner * 0.01,
        vec2(s_h, s_v) * 0.01);
}

// Pincushion (electrostatic) deflection in square space, with one angle in radians.
//
// Parameters:
//   - `uv`: square-space coordinate
//   - `theta`: deflection half-angle term in radians
//
// Returns: the deflected coordinate.
vec2 beam_pincushion(vec2 uv, const float theta)
{
    float safe_theta = max(theta, 0.001);
    vec2 t = uv * safe_theta;
    float x = t.x;
    float y = t.y;
    float dx = atan(x * cos(y));
    float dy = atan(y * cos(x));
    return vec2(dx / safe_theta, dy / safe_theta);
}

// Pincushion (magnetic, non-linear) deflection in square space, with one angle in radians.
// Blends a safe linear-style function near the origin into the non-linear one away from it.
//
// Parameters:
//   - `uv`: square-space coordinate
//   - `theta`: deflection half-angle term in radians
//
// Returns: the deflected coordinate.
vec2 beam_pincushion_nl(vec2 uv, const float theta)
{
    float safe_theta = max(theta, 0.001);

    vec2 t = uv * safe_theta;
    float x = t.x;
    float y = t.y;

    // Smoothly blend from safe linear function near origin to non-linear function away from it
    // This avoids discontinuity at y~=0 and x~=0
    float blend_x = smoothstep(0.05, 0.3, abs(x));
    float blend_y = smoothstep(0.05, 0.3, abs(y));

    // Safe linear-style approximation near origin (avoids asin domain issues)
    float dx_safe = atan(x * cos(y));
    float dy_safe = atan(y * cos(x));

    // Original non-linear (magnetic) function away from origin
    float dx_nl = atan(asin(clamp(x, -1.0, 1.0)) * cos(asin(clamp(y, -1.0, 1.0))));
    float dy_nl = atan(asin(clamp(y, -1.0, 1.0)) * cos(asin(clamp(x, -1.0, 1.0))));

    float dx = mix(dx_safe, dx_nl, blend_x);
    float dy = mix(dy_safe, dy_nl, blend_y);

    return vec2(dx / safe_theta, dy / safe_theta);
}

// Applies the deflection distortion and then the magnetic correction, in square space.
//
// Parameters:
//   - `sq`: square-space coordinate
//   - `g`: geometry state
//
// Returns: the distorted coordinate.
vec2 beam_deflect(vec2 sq, BeamGeometry g)
{
    if (g.deflection > 4.0) {
        sq = (g.deflection <= 60.0)
            ? beam_pincushion(sq, g.theta)
            : beam_pincushion_nl(sq, g.theta);
    }
    if (g.magnetic > 0.0) {
        sq = magnetic_correction(sq, g.magnetic, 2.0 * g.theta);
    }
    return sq;
}

// Applies the electronic size and position, in square space.
//
// Parameters:
//   - `sq`: square-space coordinate
//   - `mask_aspect`: selected display aspect, width over height
//   - `g`: geometry state
//
// Returns: the positioned coordinate in display-geometry units.
vec2 beam_position(vec2 sq, float mask_aspect, BeamGeometry g)
{
    return (sq - vec2(g.offset.x * mask_aspect, g.offset.y)) / g.size;
}

// Returns the coordinate in square space for an output UV, with the display aspect applied to y.
//
// Parameters:
//   - `uv`: coordinate in [0,1]
//   - `mask_aspect`: selected display aspect, width over height
//
// Returns: the square-space coordinate in [-1,1] on x.
vec2 beam_square(vec2 uv, float mask_aspect)
{
    vec2 uv_screen = uv * 2.0 - 1.0;
    return vec2(uv_screen.x, uv_screen.y / mask_aspect);
}

// Returns the square-space coordinate to frame coordinates in [0,1].
//
// Parameters:
//   - `sq`: square-space coordinate
//   - `mask_aspect`: selected display aspect, width over height
//
// Returns: the frame coordinate.
vec2 beam_frame_uv(vec2 sq, float mask_aspect)
{
    vec2 uv_full = vec2(sq.x, sq.y * mask_aspect);
    return uv_full * 0.5 + 0.5;
}

// Fits the output coordinate to the 4:3 reference raster, before the mask aspect.
//
// Parameters:
//   - `uv`: output coordinate in [0,1]
//   - `reference_scale`: fill magnification per axis, one on the filled axis
//
// Returns: the coordinate in the reference raster, in [0,1] on the filled axis.
vec2 beam_fill_uv(vec2 uv, vec2 reference_scale)
{
    vec2 uv_zoom = 2.0 * uv - 1.0;
    uv_zoom /= reference_scale;
    return 0.5 * (uv_zoom + 1.0);
}

// Maps an output coordinate to frame coordinates through the full distortion and correction
// pipeline. Each step acts in square space.
//
// Parameters:
//   - `uv`: output coordinate in [0,1]
//   - `reference_scale`: fill magnification per axis
//   - `mask_aspect`: selected display aspect, width over height
//   - `g`: geometry state
//
// Returns: the frame coordinate in [0,1].
vec2 beam_screen_to_frame(vec2 uv, vec2 reference_scale, float mask_aspect, BeamGeometry g)
{
    vec2 active_uv = beam_fill_uv(uv, reference_scale);
    if (g.bypass) {
        return active_uv;
    }
    vec2 sq = beam_deflect(beam_square(active_uv, mask_aspect), g);
    sq = beam_position(sq, mask_aspect, g);
    sq = geometric_correction(sq, g.trapezoid, g.corner, g.s_correction.x, g.s_correction.y);
    return beam_frame_uv(sq, mask_aspect);
}

// Maps an output coordinate to frame coordinates with positioning only: no deflection and no
// service corrections. Used by the flat geometry option.
//
// Parameters:
//   - `uv`: output coordinate in [0,1]
//   - `reference_scale`: fill magnification per axis
//   - `mask_aspect`: selected display aspect, width over height
//   - `g`: geometry state
//
// Returns: the frame coordinate in [0,1].
vec2 beam_screen_to_frame_flat(vec2 uv, vec2 reference_scale, float mask_aspect, BeamGeometry g)
{
    vec2 sq = beam_position(beam_square(beam_fill_uv(uv, reference_scale), mask_aspect),
        mask_aspect, g);
    return beam_frame_uv(sq, mask_aspect);
}

// Maps a frame coordinate to source texture coordinates. The frame is shifted to its center,
// offset by the active image center, then scaled into the stored data. Written as one
// multiply-add: (frame_uv - 0.5 + center) * scale + scale / 2 = (frame_uv + center) * scale.
//
// Parameters:
//   - `frame_uv`: frame coordinate in [0,1]
//   - `center`: active image center minus frame center, in frame units
//   - `surface`: resolved stored-frame mapping
//
// Returns: the source texture coordinate, not clamped.
vec2 beam_frame_to_source(vec2 frame_uv, vec2 center, BeamSurface surface)
{
    return (frame_uv + center) * surface.uv_scale;
}

// Returns the kernel parameters for a focus control: B and C of the Mitchell-Netravali family.
//
// Parameters:
//   - `beam_focus`: focus control in percent
//
// Returns: vec2(B, C), with C for the focus clamped to [0,1].
vec2 beam_kernel(float beam_focus)
{
    float focus = clamp(beam_focus * 0.01, 0.0, 1.0);
    float C = -1.0 / 3.0 * focus * focus + 5.0 / 6.0 * focus;
    float B = 1.0 - 2.0 * C;
    return vec2(B, C);
}

// Returns one mip level's contribution to the integrated bloom field power.
//
// Parameters:
//   - `mean_rgb`: level mean color
//   - `line_scale`: stored line correction, source height over field height
//   - `bloom`: bloom coefficient
//   - `level`: mip level index
//   - `level_count`: number of levels in the complete chain
//
// Returns: the level's bloom contribution; coarser levels weigh less.
float beam_bloom_term(vec3 mean_rgb, float line_scale, float bloom, int level, int level_count)
{
    vec3 field_mean_rgb = mean_rgb * line_scale;
    float field_drive = dot(field_mean_rgb, vec3(1.0 / 3.0)) / TARGET_NITS;
    return bloom * field_drive / pow(2.0, float(level_count - (level + 1)));
}

// Scales a frame coordinate about the center by the integrated bloom.
//
// Parameters:
//   - `uv`: frame coordinate in [0,1]
//   - `integrated_bloom`: integrated bloom field power
//
// Returns: the bloomed frame coordinate in [0,1].
vec2 beam_bloom_uv(vec2 uv, float integrated_bloom)
{
    vec2 centered = 2.0 * uv - 1.0;
    centered /= 1.0 + integrated_bloom;
    return centered * 0.5 + 0.5;
}

// Returns the stored rows that one output pixel covers vertically, ignoring tube distortion.
//
// Parameters:
//   - `stored_rows`: stored frame height in rows
//   - `output_step`: output pixel height in output coordinates
//   - `reference_scale_y`: vertical fill magnification of the reference raster
//   - `g`: geometry state; its size already has underscan applied
//
// Returns: the footprint in stored rows.
float beam_row_footprint(float stored_rows, float output_step, float reference_scale_y,
    BeamGeometry g)
{
    return stored_rows * output_step / max(reference_scale_y * g.size.y, EPS);
}

// Returns the number of complete mip levels for a texture size.
// TODO: Remove this helper when textureQueryLevels can be restored.
//
// Parameters:
//   - `size`: texture dimensions in texels
//
// Returns: levels in the complete chain.
int beam_full_mip_count(ivec2 size)
{
    return findMSB(max(size.x, size.y)) + 1;
}

// Returns the samples needed to cover a footprint: one up to a row, then about one per row. The
// tolerance keeps a footprint just over a whole row from paying for another sample.
//
// Parameters:
//   - `footprint`: footprint in stored rows
//
// Returns: the tap count, from one to four.
int beam_vertical_taps(float footprint)
{
    return int(clamp(ceil(footprint - 0.05), 1.0, 4.0));
}

// Returns the offset of one vertical tap, as a fraction of a texel row, about the sample center.
//
// Parameters:
//   - `tap`: tap index, from zero to taps minus one
//   - `taps`: tap count
//   - `footprint`: footprint in stored rows
//   - `texel_height`: reciprocal of the source height
//
// Returns: the tap offset in source texture coordinates.
float beam_tap_offset(int tap, int taps, float footprint, float texel_height)
{
    return ((float(tap) + 0.5) / float(taps) - 0.5) * footprint * texel_height;
}

// Returns the output height fitted to the source image height: the largest integer multiple of
// the presentation height that does not exceed the source height.
//
// Parameters:
//   - `presentation_height`: lines in the presented frame before the fit
//   - `source_height`: actual source image height in pixels
//
// Returns: the fitted height, or one presentation height when the source is shorter.
float beam_fitted_output_height(float presentation_height, float source_height)
{
    float scale = max(floor(source_height / max(presentation_height, 1.0)), 1.0);
    return presentation_height * scale;
}

#endif  // BEAM_MATH_INC
