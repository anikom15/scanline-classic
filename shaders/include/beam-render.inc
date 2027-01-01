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
#include "dsp.inc"
#include "geometry.inc"
#include "texture.inc"

#ifndef BEAM_RENDER_INC
#define BEAM_RENDER_INC

struct BeamGeometry {
    float deflection_angle;
    float magnetic_correction;
    float user_h_size;
    float user_v_size;
    float user_h_pos;
    float user_v_pos;
    float user_underscan_toggle;
    float underscan;
    float trapezoidal_correction;
    float corner_correction;
    float s_correction_h;
    float s_correction_v;
};

// width/height are output dimensions; source_width/source_height and the active
// left/top offsets use source-pixel units. clock_factor converts active source
// pixels to stored horizontal samples; interlaced inputs double vertical units.
// Returns the active image center relative to output center in normalized coords.
vec2 active_center_offset(
    float width, float height, float source_width, float source_height,
    float clock_factor, float top, float left, bool interlaced)
{
    float full_height = height * (interlaced ? 2.0 : 1.0);
    float top_full = top * (interlaced ? 2.0 : 1.0);
    return vec2((left + source_width * clock_factor * 0.5) / width - 0.5,
                (top_full + source_height * 0.5) / full_height - 0.5);
}

// ---- Local geometry helpers (subset; barrel handled later stage) ----
// Parameterized pincushion (electrostatic/linear) using anisotropic angles (radians)
vec2 pincushion_theta(vec2 uv, const float theta_h, const float theta_v)
{
    if (theta_h < EPS && theta_v < EPS) return uv;
    float safe_theta_h = max(theta_h, 0.001);
    float safe_theta_v = max(theta_v, 0.001);
    vec2 t = uv * vec2(safe_theta_h, safe_theta_v);
    float x = t.x;
    float y = t.y;
    float dx = atan(x * cos(y));
    float dy = atan(y * cos(x));
    vec2 out_uv = vec2(dx / safe_theta_h, dy / safe_theta_v);
    return out_uv;
}

// Parameterized pincushion non-linear (magnetic) using anisotropic angles (radians)
// Blends between safe linear-style function near origin and non-linear function away from it
vec2 pincushion_nl_theta(vec2 uv, const float theta_h, const float theta_v)
{
    if (theta_h < EPS && theta_v < EPS)
        return uv;
    float safe_theta_h = max(theta_h, 0.001);
    float safe_theta_v = max(theta_v, 0.001);

    vec2 t = uv * vec2(safe_theta_h, safe_theta_v);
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

    // Blend smoothly
    float dx = mix(dx_safe, dx_nl, blend_x);
    float dy = mix(dy_safe, dy_nl, blend_y);

    vec2 out_uv = vec2(dx / safe_theta_h, dy / safe_theta_v);
    return out_uv;
}

// Map from framebuffer UV to input texture coordinates, applying
// display framing, physical distortions, and electronic service geometry.
// Inputs:
//  - vTexCoord: source framebuffer UV in [0,1]
//  - dar: selected display aspect ratio (e.g., 4/3, 16/9)
// Outputs:
//  - input_tex: UV to sample the source texture
void apply_geometry_pipeline(
    vec2 uv,
    float dar,
    BeamGeometry g,
    out vec2 input_tex)
{
    // Start in full-video square space
    vec2 uv_screen = uv * 2.0 - 1.0;  // [-1,1] in texture space
    vec2 sq = vec2(uv_screen.x, uv_screen.y / dar);

    // --- Physical distortions (pincushion and magnetic) ---
    float theta_defl = radians(g.deflection_angle / 4.0);
    if (g.deflection_angle > 4.0) {
        if (g.deflection_angle <= 60.0) {
            sq = pincushion_theta(sq, theta_defl, theta_defl);
        } else {
            sq = pincushion_nl_theta(sq, theta_defl, theta_defl);
        }
    }
    float mag_corr = g.magnetic_correction * 0.01;
    if (mag_corr > 0.0) {
        sq = magnetic_correction(sq, mag_corr, 2.0 * theta_defl);
    }

    // --- Electronic positioning/sizing and service corrections (all in square space) ---
    float sx = g.user_h_size / 50.0;
    float sy = g.user_v_size / 50.0;
    float ox = (g.user_h_pos - 50.0) / 50.0;
    float oy = (g.user_v_pos - 50.0) / 50.0;
    float underscan_scale = (g.user_underscan_toggle > 0.5) ? (1.0 - (g.underscan * 0.01)) : 1.0;
    // Offset/scale in display-geometry units (dar for X)
    sq = (sq - vec2(ox * dar, oy)) / (vec2(sx, sy) * underscan_scale);

    // Electronic service corrections (trapezoid, corner, S-corrections)
    float trap = g.trapezoidal_correction * 0.01;
    float corner = g.corner_correction * 0.01;
    float s_h = g.s_correction_h * 0.01;
    float s_v = g.s_correction_v * 0.01;
    if (abs(trap) > 0.0001 || abs(corner) > 0.0001 || abs(s_h) > 0.0001 || abs(s_v) > 0.0001) {
        sq = geometric_correction(sq, trap, corner, s_h, s_v);
    }

    // Convert back from display-geometry space to full-video square space, then to normalized
    vec2 uv_full = vec2(sq.x, sq.y * dar);
    input_tex = uv_full * 0.5 + 0.5; // full video area [0,1]
}

// Same coordinate transform path as apply_geometry_pipeline, but with all
// distortion/correction steps removed.
void apply_geometry_pipeline_nodistort(
    vec2 uv,
    float dar,
    BeamGeometry g,
    out vec2 input_tex)
{
    vec2 uv_screen = uv * 2.0 - 1.0;
    vec2 sq = vec2(uv_screen.x, uv_screen.y / dar);

    // --- Electronic positioning/sizing and service corrections (all in square space) ---
    float sx = g.user_h_size / 50.0;
    float sy = g.user_v_size / 50.0;
    float ox = (g.user_h_pos - 50.0) / 50.0;
    float oy = (g.user_v_pos - 50.0) / 50.0;
    float underscan_scale = (g.user_underscan_toggle > 0.5) ? (1.0 - (g.underscan * 0.01)) : 1.0;
    // Offset/scale in display-geometry units (dar for X)
    sq = (sq - vec2(ox * dar, oy)) / (vec2(sx, sy) * underscan_scale);

    vec2 uv_full = vec2(sq.x, sq.y * dar);
    input_tex = uv_full * 0.5 + 0.5;
}

// TODO: Remove this helper when textureQueryLevels can be restored.
// Returns the number of levels in a complete mip chain.
int beam_full_mip_count(ivec2 size)
{
    return findMSB(max(size.x, size.y)) + 1;
}

// Returns the scale that fits the whole video frame onto the 4:3 reference
// raster, filling its smaller axis. The tube shape then stretches that raster,
// so a wider mask widens the picture instead of zooming it.
//
// Parameters:
//   - `content_aspect`: positive display aspect of the full video frame
//
// Returns: per-axis magnification, one on the axis that exactly fills.
vec2 beam_reference_fill_scale(float content_aspect)
{
    const float REFERENCE_ASPECT = 4.0 / 3.0;
    return max(vec2(content_aspect / REFERENCE_ASPECT,
        REFERENCE_ASPECT / content_aspect), vec2(1.0));
}

// Returns the stored frame rows one output pixel covers vertically, ignoring tube distortion.
//
// Parameters:
//   - `stored_rows`: stored frame height in rows
//   - `output_step`: output pixel height in output coordinates
//   - `reference_scale`: vertical magnification of the reference raster
//   - `g`: beam geometry controls
float beam_row_footprint(float stored_rows, float output_step, float reference_scale,
    BeamGeometry g)
{
    float underscan_scale = (g.user_underscan_toggle > 0.5) ? (1.0 - (g.underscan * 0.01)) : 1.0;
    float magnification = reference_scale * (g.user_v_size / 50.0) * underscan_scale;
    return stored_rows * output_step / max(magnification, EPS);
}

// Returns the samples needed to cover a footprint: one up to a row, then about one per row. The
// tolerance keeps a footprint just over a whole row from paying for another sample.
int beam_vertical_taps(float footprint)
{
    return int(clamp(ceil(footprint - 0.05), 1.0, 4.0));
}

// Reconstructs the stored frame at one point with the selected filter.
vec3 beam_sample(sampler2D source, vec2 uv, vec2 texel, float B, float C, float beam_filter_type)
{
#ifdef OPTION_DEBUG
    if (beam_filter_type >= 1.5) {
#ifdef ENABLE_MIPMAPPING
        return texture(source, uv).rgb;
#else
        return textureLod(source, uv, 0.0).rgb;
#endif  // ENABLE_MIPMAPPING
    }
    if (beam_filter_type >= 0.5) {
#ifdef ENABLE_MIPMAPPING
        return sample_bicubic(source, uv, texel, B, C);
#else
        return sample_bicubic_lod0(source, uv, texel, B, C);
#endif  // ENABLE_MIPMAPPING
    }
#endif  // OPTION_DEBUG

#ifdef ENABLE_MIPMAPPING
    return sample_bicubic_fast(source, uv, texel, B, C);
#else
    return sample_bicubic_fast_lod0(source, uv, texel, B, C);
#endif  // ENABLE_MIPMAPPING
}

// Renders one beam pass pixel from the packed frame.
//
// Parameters:
//   - `source`: packed frame image
//   - `source_size`: source dimensions in xy and reciprocals in zw
//   - `pixel_aspect`: source pixel width divided by height
//   - `uv`: output coordinate in [0,1]
//   - `output_step`: output pixel height in output coordinates
//   - `maskAR`: selected display aspect ratio
//   - `OriginalFrameWidth`: whole line width in source pixels
//   - `OriginalFrameHeight`: field height in lines
//   - `OriginalFullFrameHeight`: full frame height in lines
//   - `IsInterlaced`: 1.0 for interlaced frames, otherwise 0.0
//   - `OutputFrameWidth`: stored frame width in samples
//   - `OutputFrameHeight`: stored frame height in lines
//   - `ActiveCenterOffset`: active image center relative to the frame center
//   - `g`: beam geometry controls
//   - `beam_bloom`: bloom control
//   - `beam_focus`: focus control in percent
//   - `geometry_bypass`: debug geometry bypass toggle
//   - `beam_filter_type`: debug resampling filter selection
//
// Returns: non-negative color with the source alpha.
vec4 beam_render(sampler2D source, vec4 source_size,
    float pixel_aspect, vec2 uv, float output_step, float maskAR, float OriginalFrameWidth,
    float OriginalFrameHeight, float OriginalFullFrameHeight, float IsInterlaced,
    float OutputFrameWidth, float OutputFrameHeight, vec2 ActiveCenterOffset,
    BeamGeometry g, float beam_bloom, float beam_focus, float geometry_bypass,
    float beam_filter_type)
{
    // Canonical full-frame dimensions from the timing contract.
    float FrameHeight = max(
        (IsInterlaced < 0.5) ? OriginalFrameHeight : OriginalFullFrameHeight,
        1.0);

    // Display aspect ratio of the full video frame
    float full_dar = pixel_aspect * OriginalFrameWidth / FrameHeight;

    vec2 active_uv = uv;

    // Fill the reference raster; the mask aspect stretches it afterwards.
    vec2 uv_zoom = 2.0 * active_uv - 1.0;
    vec2 scale = beam_reference_fill_scale(full_dar);
    uv_zoom /= scale;
    active_uv = 0.5 * (uv_zoom + 1.0);

    // ---- Geometry pipeline ----
    vec2 geometry_uv;

#ifdef OPTION_FLAT
    apply_geometry_pipeline_nodistort(
        active_uv,
        maskAR,
        g,
        geometry_uv);
#else

#ifdef OPTION_DEBUG
    if (geometry_bypass > 0.5) {
        geometry_uv = active_uv;
    } else {
#endif  // OPTION_DEBUG
    apply_geometry_pipeline(
        active_uv,
        maskAR,
        g,
        geometry_uv);
#ifdef OPTION_DEBUG
    }
#endif  // OPTION_DEBUG

#endif  // OPTION_FLAT

    // Remap from geometry UVs to the packed source texture. Data starts at
    // (0,0) in the source texture. Shift geometry_uv to centre, scale into
    // the data region, then shift back to the data centre.
    vec2 source_tex_size = max(source_size.xy, vec2(1.0));
    vec2 stored_frame_size = min(vec2(OutputFrameWidth, OutputFrameHeight), source_tex_size);
    vec2 frame_uv_scale = stored_frame_size / source_tex_size;
    vec2 data_center = frame_uv_scale * 0.5;
    vec2 input_uv = (geometry_uv - 0.5 + ActiveCenterOffset) * frame_uv_scale + data_center;

    // Bloom
    // Derive integrated field power from the terminal mip level (full-field average).

    geometry_uv = 2.0 * geometry_uv - 1.0;
    float bloom = beam_bloom * 0.07;
    float integrated_bloom = 0.0;
#ifdef ENABLE_MIPMAPPING
    // TODO: Restore textureQueryLevels(source) when RSLC HLSL lowering is fixed.
    // Beam inputs require complete mip chains.
    int n_lod = beam_full_mip_count(ivec2(source_size.xy));
    for (int i = 0; i < n_lod; ++i) {
        vec3 field_mean_rgb = textureLod(source, input_uv, i).rgb;

        // Correct for non-information lines
        field_mean_rgb *= source_size.y / OriginalFrameHeight;

        float field_drive = dot(field_mean_rgb, vec3(1.0 / 3.0)) / TARGET_NITS;
        float bloom_scale = bloom * field_drive / pow(2.0, float(n_lod - (i + 1)));
        integrated_bloom += bloom_scale;
    }
#endif  // ENABLE_MIPMAPPING
    geometry_uv /= 1.0 + integrated_bloom;
    geometry_uv = geometry_uv * 0.5 + 0.5;

    input_uv = clamp01((geometry_uv - 0.5 + ActiveCenterOffset) * frame_uv_scale + data_center);

    // Bicubic resample from input texture using beam_focus
    float focus = clamp(beam_focus * 0.01, 0.0, 1.0);
    float C = -1.0 / 3.0 * focus * focus + 5.0 / 6.0 * focus;
    float B = 1.0 - 2.0 * C;

#ifdef ENABLE_MIPMAPPING
    float alpha = texture(source, input_uv).a;
#else
    float alpha = textureLod(source, input_uv, 0.0).a;
#endif  // ENABLE_MIPMAPPING

    // Average over the output pixel's height so that no stored row is skipped.
    float footprint = beam_row_footprint(stored_frame_size.y, output_step, scale.y, g);
    int taps = beam_vertical_taps(footprint);
    vec3 color = vec3(0.0);
    for (int tap = 0; tap < taps; ++tap) {
        float offset = ((float(tap) + 0.5) / float(taps) - 0.5) * footprint * source_size.w;
        color += beam_sample(source, input_uv + vec2(0.0, offset), source_size.zw, B, C,
            beam_filter_type);
    }
    color /= float(taps);

    return vec4(max(color, 0.0), alpha);
}

#endif  // BEAM_RENDER_INC
