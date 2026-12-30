#version 450

// Filename: crt-curve.slang
//
// Copyright (C) 2025 W. M. Martinez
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
// CRT Curvature
//
// Input: Linear YrYgYb signal
// Output: Linear YrYgYb signal

#pragma name Curve
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/geometry.inc"
#include "include/texture.inc"
#include "include/zebra.inc"

#include "menus/parameters/baa-output-viewport.inc"
#include "menus/parameters/dca-factory-geometry.inc"

#pragma include_optional "../config/options.cfg"

#pragma parameter DEBUG_CURVE_HEADER " —— Debug Curve —— " 0.0 0.0 0.0 0.0
#pragma parameter CURVE_BYPASS "Bypass Curvature" 0 0 1.0 1.0
#pragma parameter CURVE_FILTER "Curvature filter (fast, accurate, dir bilinear, bilinear)" 2.0 0.0 3.0 1.0
#pragma parameter DEBUG_BARREL_SURROUND "Debug: Show surround outside barrel" 0.0 0.0 1.0 1.0
#pragma parameter CURVE_DEBUG_OUT_OF_RANGE "Curve: Show out-of-range colors" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    // IO
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;

    // Control
    float SCREEN_FOCUS;
    float ZOOM;

    // Factory geometry (angles in degrees)
    float ASPECT;
    float SCREEN_ANGLE_H;
    float SCREEN_ANGLE_V;

#ifdef OPTION_DEBUG
    float CURVE_BYPASS;
    float CURVE_FILTER;
    float DEBUG_BARREL_SURROUND;
    float CURVE_DEBUG_OUT_OF_RANGE;
#endif  // OPTION_DEBUG

} config;

// Macro bindings for consistency with code style

#ifdef OPTION_DEBUG
#define CURVE_BYPASS config.CURVE_BYPASS
#define CURVE_FILTER config.CURVE_FILTER
#endif  // OPTION_DEBUG

#define SCREEN_FOCUS config.SCREEN_FOCUS
#define ZOOM config.ZOOM

#ifdef OPTION_DEBUG
#define DEBUG_BARREL_SURROUND config.DEBUG_BARREL_SURROUND
#endif  // OPTION_DEBUG

#define ASPECT config.ASPECT
#define SCREEN_ANGLE_H config.SCREEN_ANGLE_H
#define SCREEN_ANGLE_V config.SCREEN_ANGLE_V

#ifdef OPTION_DEBUG
#define CURVE_DEBUG_OUT_OF_RANGE config.CURVE_DEBUG_OUT_OF_RANGE
#endif  // OPTION_DEBUG

// MVP / matrix UBO (matches project convention)
layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
} global;

// ---- Vertex Shader ----

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

// ---- Fragment Shader ----

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

// ---- Helpers ----

// Lightweight anisotropic-like fallback for spatial transforms.
// Uses two bilinear samples along the local major distortion axis.
vec3 sample_directional_bilinear(sampler2D source, vec2 uv, vec2 stepxy)
{
    vec2 dx = dFdx(uv);
    vec2 dy = dFdy(uv);

    float dx2 = dot(dx, dx);
    float dy2 = dot(dy, dy);
    vec2 major = (dx2 > dy2) ? dx : dy;
    float major_len = sqrt(max((dx2 > dy2) ? dx2 : dy2, EPS));

    vec2 dir = major / max(major_len, EPS);
    float texel = max(stepxy.x, stepxy.y);
    float footprint = major_len / max(texel, EPS);
    float spread = clamp((footprint - 1.0) * 0.5, 0.0, 1.5);
    vec2 offset = dir * spread * stepxy;

    return 0.5 * (
        texture(source, uv - offset).rgb +
                  texture(source, uv + offset).rgb
    );
}

// Parameterized barrel distortion using anisotropic angles (radians)
vec2 barrel_theta(vec2 uv, const float theta_h, const float theta_v)
{
    if (theta_h < EPS && theta_v < EPS) return uv;

    // Use small value (0.001) instead of 0 to preserve cross-axis coupling
    // This matches scanline-advanced.slang's approach for cylindrical curvature
    float safe_theta_h = max(theta_h, 0.001);
    float safe_theta_v = max(theta_v, 0.001);

    vec2 t = uv * vec2(safe_theta_h, safe_theta_v);
    float x = t.x;
    float y = t.y;

    // barrel formula: dx = tan(x)/cos(y), dy = tan(y)/cos(x)
    float dx = tan(x) / cos(y);
    float dy = tan(y) / cos(x);

    vec2 out_uv = vec2(dx / safe_theta_h, dy / safe_theta_v);
    return out_uv;
}

float curve_zoom_factor()
{
    float zoom = clamp(ZOOM, 50.0, 200.0) / 100.0; // 1.0 = 100%

#ifdef OPTION_NOBEZEL
#ifdef OPTION_NOBEZEL_ZOOM
    zoom *= OPTION_NOBEZEL_ZOOM; // Compensate for bezel cropping when zooming
#endif  // OPTION_NOBEZEL_ZOOM
#endif  // OPTION_NOBEZEL

    return zoom;
}

vec2 apply_curve_zoom(vec2 tex)
{
    return (tex - 0.5) / curve_zoom_factor() + 0.5;
}

bool curve_tex_out_of_bounds(vec2 tex)
{
    return tex.x < 0.0 || tex.x > 1.0 || tex.y < 0.0 || tex.y > 1.0;
}

void curve_filter_coefficients(out float B, out float C)
{
    float focus = clamp(SCREEN_FOCUS * 0.01, 0.0, 1.0);
    C = -1.0 / 3.0 * focus * focus + 5.0 / 6.0 * focus;
    B = 1.0 - 2.0 * C;
}

// Sample normalized tex using the configured debug filter, or directional
// bilinear normally. B and C are bicubic coefficients used by debug modes.
vec3 sample_curve_source(sampler2D source, vec2 tex, float B, float C)
{

#ifdef OPTION_DEBUG
    if (CURVE_FILTER < 0.5) {
        return sample_bicubic_fast(source, tex, config.SourceSize.zw, B, C);
    }
    if (CURVE_FILTER < 1.5) {
        return sample_bicubic(source, tex, config.SourceSize.zw, B, C);
    }
    if (CURVE_FILTER < 2.5) {
        return sample_directional_bilinear(source, tex, config.SourceSize.zw);
    }

    // Plain bilinear reference
    return texture(source, tex).rgb;
#endif  // OPTION_DEBUG

    return sample_directional_bilinear(source, tex, config.SourceSize.zw);
}

vec3 apply_curve_debug(vec3 color, vec2 tex)
{

#ifdef OPTION_DEBUG
    if (CURVE_DEBUG_OUT_OF_RANGE > 0.5) {
        return zebra(color, 0.0, 10000.0, tex, config.OutputSize.xy, config.FrameCount, 1.0);
    }
#endif  // OPTION_DEBUG

    return color;
}

void main()
{
    // Simple bypass

#ifdef OPTION_DEBUG
    if (CURVE_BYPASS > 0.5) {
        FragColor = vec4(texture(Source, vTexCoord).rgb, texture(Source, clamp01(vTexCoord)).a);
        return;
    }
#endif  // OPTION_DEBUG

    vec2 tex;

#ifdef OPTION_FLAT
    tex = vTexCoord;
#else
    // Selected target aspect ratio for framing
    float maskAR = (ASPECT < 0.5)   ? (4.0 / 3.0)
                   : (ASPECT < 1.5) ? (16.0 / 9.0)
                   : (ASPECT < 2.5) ? (5.0 / 4.0)
                                    : (16.0 / 10.0);

    // Convert output coordinate to normalized [-1,1]
    vec2 uv = vTexCoord * 2.0 - 1.0;

    // To square space for isotropic distortions
    vec2 sq = vec2(uv.x * maskAR, uv.y);

    // Physical CRT geometry pipeline
    float theta_h = radians(SCREEN_ANGLE_H / 2.0);
    float theta_v = radians(SCREEN_ANGLE_V / 2.0);

    // Barrel from screen curvature
    sq = barrel_theta(sq, theta_h, theta_v);

    // Back to texture space
    vec2 uv2 = vec2(sq.x / maskAR, sq.y);
    tex = uv2 * 0.5 + 0.5;
#endif  // OPTION_FLAT

    tex = apply_curve_zoom(tex);

    // Shared debug path for flat and curved sampling outside source bounds.

#ifdef OPTION_DEBUG
    if (DEBUG_BARREL_SURROUND > 0.5 && curve_tex_out_of_bounds(tex)) {
        float alpha = texture(Source, clamp01(tex)).a;
        FragColor = vec4(0.0, 0.0, 0.5, alpha); // Blue
        return;
    }
#endif  // OPTION_DEBUG

    float B;
    float C;
    curve_filter_coefficients(B, C);

    float alpha = texture(Source, clamp01(tex)).a;
    vec3 color = sample_curve_source(Source, tex, B, C);
    color = apply_curve_debug(color, tex);

    FragColor = vec4(max(color, 0.0), alpha);
}
