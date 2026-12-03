// Filename: beam.slang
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
// CRT beam simulation (geometry + resample)
// ------------------------------------------------
// Input: Linear YrYgYb signal
// Output: Linear YrYgYb signal

// lint: allow-stage-template
#pragma name CRTBeam
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/contract.inc"
#include "include/dsp.inc"
#include "include/geometry.inc"
#include "include/texture.inc"

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/factory-geometry.inc"
#include "menus/parameters/scanraster.inc"
#include "menus/parameters/service-geometry.inc"
#include "menus/parameters/user-uncommon.inc"

#include "include/timing-profiles.inc"
#define TIMING_PROFILE_MODE timingProfileMode

layout(push_constant) uniform Push
{
    vec4 SourceSize;     // xy = input size in pixels
    vec4 OriginalSize;   // xy = input size in pixels
    float OriginalAspect;
#ifdef VGA_RATE_DOMAIN
    float VGA_OUTPUT_FS;
#endif
    float BEAM_FOCUS;
    float CORNER_CORRECTION;      // %
    float DEFLECTION_ANGLE; // degrees
    float MAGNETIC_CORRECTION;    // % (0..100)
    float TRAPEZOIDAL_CORRECTION; // %
    float UNDERSCAN;        // %
    float USER_H_POS;            // % (50 = center)
    float USER_H_SIZE;            // % (50 = 1.0)
    float USER_UNDERSCAN_TOGGLE; // toggle
    float USER_V_POS;            // % (50 = center)
    float USER_V_SIZE;            // % (50 = 1.0)
    float S_CORRECTION_H;   // %
    float S_CORRECTION_V;   // %
    float ASPECT;
    float H_FREQ_MODE;
    float PIXEL_CLOCK_FRAC11;
    float PIXEL_CLOCK_FRAC6;
} config;

#ifdef VGA_RATE_DOMAIN
#define DSP_WORKING_FS 0.0
#define DSP_OUTPUT_FS config.VGA_OUTPUT_FS
#else
#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)
#define DSP_OUTPUT_FS (DSP_SD_OUTPUT_FS / 1.0e6)
#endif
#define BEAM_FOCUS config.BEAM_FOCUS
#define USER_H_SIZE config.USER_H_SIZE
#define USER_V_SIZE config.USER_V_SIZE
#define TRAPEZOIDAL_CORRECTION config.TRAPEZOIDAL_CORRECTION
#define CORNER_CORRECTION config.CORNER_CORRECTION
#define MAGNETIC_CORRECTION config.MAGNETIC_CORRECTION
#define USER_H_POS config.USER_H_POS
#define USER_V_POS config.USER_V_POS
#define USER_UNDERSCAN_TOGGLE config.USER_UNDERSCAN_TOGGLE
#define DEFLECTION_ANGLE config.DEFLECTION_ANGLE
#define UNDERSCAN config.UNDERSCAN
#define ASPECT config.ASPECT
#define H_FREQ_MODE timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE)
#define S_CORRECTION_H config.S_CORRECTION_H
#define S_CORRECTION_V config.S_CORRECTION_V

layout(std140, set = 0, binding = 0) uniform UBO {
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;

    // Factory/service geometry controls needed here

    uint FrameCount;
    float OriginalFPS;
    float PIXEL_CLOCK_WHOLE;
    float PIXEL_CLOCK_MODE;
    float SC_FREQ_WHOLE;
    float SC_FREQ_MODE;
    float V_FREQ;
    float V_FREQ_MODE;
    float H_FREQ;
    float H_BLANK_FUZZ;

    float BEAM_BLOOM;

#ifdef OPTION_DEBUG
    // Debug-only stage bypass / diagnostics controls
    float GEOMETRY_BYPASS;
    float BEAM_FILTER_TYPE;
#endif  // OPTION_DEBUG

} global;

#define V_FREQ_MODE timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, global.V_FREQ_MODE)
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, global.V_FREQ)
#define SC_FREQ_MODE timing_profile_sc_mode(TIMING_PROFILE_MODE, global.SC_FREQ_MODE, global.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625)
#define SC_FREQ timing_decimal_value(vec3(global.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11))
#define PIXEL_CLOCK_MODE timing_profile_pixel_mode(TIMING_PROFILE_MODE, global.PIXEL_CLOCK_MODE)
#define PIXEL_CLOCK timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(global.PIXEL_CLOCK_WHOLE, config.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11)))
#define H_FREQ timing_profile_h_freq(TIMING_PROFILE_MODE, global.H_FREQ)
#define H_BLANK_FUZZ global.H_BLANK_FUZZ

#define BEAM_BLOOM global.BEAM_BLOOM

// Geometry macro bindings

#ifdef OPTION_DEBUG
#define GEOMETRY_BYPASS global.GEOMETRY_BYPASS
#define BEAM_FILTER_TYPE global.BEAM_FILTER_TYPE
#endif // OPTION_DEBUG

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float maskAR;
layout(location = 2) flat out float OriginalFrameWidth;
layout(location = 3) flat out float OriginalFrameHeight;
layout(location = 4) flat out float OriginalFullFrameHeight;
layout(location = 5) flat out float IsInterlaced;
layout(location = 6) flat out float OutputFrameWidth;
layout(location = 7) flat out float OutputFrameHeight;
layout(location = 8) flat out vec2 ActiveCenterOffset;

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

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, global.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);

    // Selected target aspect ratio for framing
    maskAR = (ASPECT < 0.5) ? (4.0 / 3.0)
        : (ASPECT < 1.5) ? (16.0 / 9.0)
        : (ASPECT < 2.5) ? (5.0 / 4.0)
        : (16.0 / 10.0);

    // Beam geometry still reasons about the intended displayed raster width,
    // while the stored signal itself remains in the clock-domain width.
    OriginalFrameWidth = contract_display_frame_width(
        config.OriginalSize.xy,
        global.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        H_BLANK_FUZZ);

    double FrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_output_frame_width(
        global.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        DSP_WORKING_FS,
        DSP_OUTPUT_FS), max(DSP_WORKING_FS, DSP_OUTPUT_FS));

    OriginalFrameHeight = contract_frame_height(
        config.OriginalSize.xy,
        global.OriginalFPS,
        V_FREQ_MODE,
        V_FREQ,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);

    OriginalFullFrameHeight = contract_full_frame_height(
        config.OriginalSize.xy,
        global.OriginalFPS,
        V_FREQ_MODE,
        V_FREQ,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
    OriginalFullFrameHeight = timing_profile_full_frame_height(TIMING_PROFILE_MODE, config.OriginalSize.y, OriginalFullFrameHeight);

    IsInterlaced = contract_is_interlaced(
        config.OriginalSize.xy,
        global.OriginalFPS,
        V_FREQ_MODE,
        V_FREQ,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
    if (IsInterlaced > 0.5)
        OriginalFrameHeight = OriginalFullFrameHeight * 0.5;

    float presentation_height = (IsInterlaced > 0.5) ? OriginalFullFrameHeight : OriginalFrameHeight;
    float frame_scale = max(floor(config.SourceSize.y / max(presentation_height, 1.0)), 1.0);
    OutputFrameWidth = float(FrameWidth);
    OutputFrameHeight = presentation_height * frame_scale;

    ActiveCenterOffset = vec2(0.0);
    if (TIMING_PROFILE_MODE > 0) {
        float clocks_per_line = contract_clocks_per_line(
            global.OriginalFPS, SC_FREQ_MODE, SC_FREQ, PIXEL_CLOCK_MODE, PIXEL_CLOCK, H_FREQ_MODE, H_FREQ);
        float clock_factor = contract_clock_factor(
            config.OriginalSize.x, global.OriginalFPS, SC_FREQ_MODE, SC_FREQ,
            PIXEL_CLOCK_MODE, PIXEL_CLOCK, H_FREQ_MODE, H_FREQ, H_BLANK_FUZZ);
        clock_factor = timing_profile_clock_factor(TIMING_PROFILE_MODE, config.OriginalSize.x, clock_factor);
        float source_field_height = config.OriginalSize.y / (IsInterlaced > 0.5 ? 2.0 : 1.0);
        float top = timing_profile_active_top(TIMING_PROFILE_MODE, source_field_height,
            timing_profile_top_blank_lines(TIMING_PROFILE_MODE, 0.0));
        float left = timing_profile_left_blank_cycles(TIMING_PROFILE_MODE, 0.0);
        if (timing_profile_centered_overscan(TIMING_PROFILE_MODE, 0.0) > 0.5) {
            left = timing_profile_active_left(TIMING_PROFILE_MODE, H_FREQ, config.OriginalSize.x, clock_factor, left);
            OriginalFrameWidth = clocks_per_line / clock_factor;
        }
        ActiveCenterOffset = active_center_offset(
            clocks_per_line, OriginalFrameHeight, config.OriginalSize.x, config.OriginalSize.y,
            clock_factor, top, left, IsInterlaced > 0.5);
    }
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float maskAR;
layout(location = 2) flat in float OriginalFrameWidth;
layout(location = 3) flat in float OriginalFrameHeight;
layout(location = 4) flat in float OriginalFullFrameHeight;
layout(location = 5) flat in float IsInterlaced;
layout(location = 6) flat in float OutputFrameWidth;
layout(location = 7) flat in float OutputFrameHeight;
layout(location = 8) flat in vec2 ActiveCenterOffset;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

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
    out vec2 input_tex)
{
    // Start in full-video square space
    vec2 uv_screen = uv * 2.0 - 1.0;  // [-1,1] in texture space
    vec2 sq = vec2(uv_screen.x, uv_screen.y / dar);

    // --- Physical distortions (pincushion and magnetic) ---
    float theta_defl = radians(DEFLECTION_ANGLE / 4.0);
    if (DEFLECTION_ANGLE > 4.0) {
        if (DEFLECTION_ANGLE <= 60.0) {
            sq = pincushion_theta(sq, theta_defl, theta_defl);
        } else {
            sq = pincushion_nl_theta(sq, theta_defl, theta_defl);
        }
    }
    float mag_corr = MAGNETIC_CORRECTION * 0.01;
    if (mag_corr > 0.0) {
        sq = magnetic_correction(sq, mag_corr, 2.0 * theta_defl);
    }

    // --- Electronic positioning/sizing and service corrections (all in square space) ---
    float sx = USER_H_SIZE / 50.0;
    float sy = USER_V_SIZE / 50.0;
    float ox = (USER_H_POS - 50.0) / 50.0;
    float oy = (USER_V_POS - 50.0) / 50.0;
    float underscan_scale = (USER_UNDERSCAN_TOGGLE > 0.5) ? (1.0 - (UNDERSCAN * 0.01)) : 1.0;
    // Offset/scale in display-geometry units (dar for X)
    sq = (sq - vec2(ox * dar, oy)) / (vec2(sx, sy) * underscan_scale);

    // Electronic service corrections (trapezoid, corner, S-corrections)
    float trap = TRAPEZOIDAL_CORRECTION * 0.01;
    float corner = CORNER_CORRECTION * 0.01;
    float s_h = S_CORRECTION_H * 0.01;
    float s_v = S_CORRECTION_V * 0.01;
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
    out vec2 input_tex)
{
    vec2 uv_screen = uv * 2.0 - 1.0;
    vec2 sq = vec2(uv_screen.x, uv_screen.y / dar);

    // --- Electronic positioning/sizing and service corrections (all in square space) ---
    float sx = USER_H_SIZE / 50.0;
    float sy = USER_V_SIZE / 50.0;
    float ox = (USER_H_POS - 50.0) / 50.0;
    float oy = (USER_V_POS - 50.0) / 50.0;
    float underscan_scale = (USER_UNDERSCAN_TOGGLE > 0.5) ? (1.0 - (UNDERSCAN * 0.01)) : 1.0;
    // Offset/scale in display-geometry units (dar for X)
    sq = (sq - vec2(ox * dar, oy)) / (vec2(sx, sy) * underscan_scale);

    vec2 uv_full = vec2(sq.x, sq.y * dar);
    input_tex = uv_full * 0.5 + 0.5;
}

void main()
{
    // Canonical full-frame dimensions from the timing contract.
    float FrameHeight = max(
        (IsInterlaced < 0.5) ? OriginalFrameHeight : OriginalFullFrameHeight,
        1.0);

    // Aspect ratios for full video
    float original_dar = config.OriginalAspect;
    float original_sar = config.OriginalSize.x * config.OriginalSize.w;
    float original_par = original_dar / max(original_sar, EPS);

    float full_dar = original_par * OriginalFrameWidth / FrameHeight;

    vec2 active_uv = vTexCoord;

    // Fill to mask border (zoom): scale so the smaller axis fills the mask border
    vec2 uv_zoom = 2.0 * active_uv - 1.0;
    float content_aspect = full_dar;
    float target_aspect = maskAR;
    vec2 scale = vec2(1.0);

    if (content_aspect > target_aspect) {
        // Content is wider: scale x up (crop sides)
        scale.x = content_aspect / target_aspect;
    } else {
        // Content is taller: scale y up (crop top/bottom)
        scale.y = target_aspect / content_aspect;
    }
    uv_zoom /= scale;
    active_uv = 0.5 * (uv_zoom + 1.0);

    // ---- Geometry pipeline ----
    vec2 geometry_uv;

#ifdef OPTION_FLAT
    apply_geometry_pipeline_nodistort(
        active_uv,
        maskAR,
        geometry_uv);
#else

#ifdef OPTION_DEBUG
    if (GEOMETRY_BYPASS > 0.5) {
        geometry_uv = active_uv;
    } else {
#endif  // OPTION_DEBUG
    apply_geometry_pipeline(
        active_uv,
        maskAR,
        geometry_uv);
#ifdef OPTION_DEBUG
    }
#endif  // OPTION_DEBUG

#endif  // OPTION_FLAT

    // Remap from geometry UVs to the packed source texture. Data starts at
    // (0,0) in the source texture. Shift geometry_uv to centre, scale into
    // the data region, then shift back to the data centre.
    vec2 source_tex_size = max(config.SourceSize.xy, vec2(1.0));
    vec2 stored_frame_size = min(vec2(OutputFrameWidth, OutputFrameHeight), source_tex_size);
    vec2 frame_uv_scale = stored_frame_size / source_tex_size;
    vec2 data_center = frame_uv_scale * 0.5;
    vec2 input_uv = (geometry_uv - 0.5 + ActiveCenterOffset) * frame_uv_scale + data_center;

    // Bloom
    // Derive integrated field power from the terminal mip level (full-field average).

    geometry_uv = 2.0 * geometry_uv - 1.0;
    float bloom = BEAM_BLOOM * 0.07;
    float integrated_bloom = 0.0;
    int n_lod = textureQueryLevels(Source);
    for (int i = 0; i < n_lod; ++i) {
        vec3 field_mean_rgb = textureLod(Source, input_uv, i).rgb;

        // Correct for non-information lines
        field_mean_rgb *= config.SourceSize.y / OriginalFrameHeight;

        float field_drive = dot(field_mean_rgb, vec3(1.0 / 3.0)) / TARGET_NITS;
        float bloom_scale = bloom * field_drive / pow(2.0, float(n_lod - (i + 1)));
        integrated_bloom += bloom_scale;
    }
    geometry_uv /= 1.0 + integrated_bloom;
    geometry_uv = geometry_uv * 0.5 + 0.5;

    input_uv = clamp01((geometry_uv - 0.5 + ActiveCenterOffset) * frame_uv_scale + data_center);

    // Bicubic resample from input texture using BEAM_FOCUS
    float focus = clamp(BEAM_FOCUS * 0.01, 0.0, 1.0);
    float C = -1.0 / 3.0 * focus * focus + 5.0 / 6.0 * focus;
    float B = 1.0 - 2.0 * C;

    vec3 color;
    float alpha = texture(Source, input_uv).a;

#ifdef OPTION_DEBUG
    if (BEAM_FILTER_TYPE < 0.5) {
#endif  // OPTION_DEBUG

    color = sample_bicubic_fast(Source, input_uv, config.SourceSize.zw, B, C);

#ifdef OPTION_DEBUG
    } else if (BEAM_FILTER_TYPE < 1.5) {
        color = sample_bicubic(Source, input_uv, config.SourceSize.zw, B, C);
    } else {
        color = texture(Source, input_uv).rgb;
    }
#endif  // OPTION_DEBUG

    FragColor = vec4(max(color, 0.0), alpha);
}
