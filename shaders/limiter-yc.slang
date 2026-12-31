#version 450

// Filename: limiter-yc.slang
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
//
// Voltage limiter
// ------------------------
// Input: Real voltage
// Output: Real voltage
//
// Applies a soft knee compression using a hyperbolic tangent function.
// Negative luma is limited to half the positive limits; chroma is symmetric.

#pragma name LimiterYC
#pragma format R16G16_SFLOAT

#include "include/common.inc"

#include "menus/parameters/dgb-factory-limiter-yc.inc"

#pragma include_optional "../config/options.cfg"

// Debug section header in the parameter menu.
#pragma parameter DEBUG_LIMITER_YC_HEADER " —— Debug Y/C Limiter —— " 0.0 0.0 0.0 0.0
// Debug bypass: 1 passes the signal through without limiting.
#pragma parameter LIMITER_YC_BYPASS "Bypass Y/C limiter" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

#include "include/mvp-ubo.inc"

// Push constants: output size, limiter type, compression points and maxima
// (IRE), and the debug bypass when enabled.
layout(push_constant) uniform Push
{
    vec4 OutputSize;
    float LIMITER_YC_TYPE;
    float LIMITER_Y_COMPRESSION_POINT;
    float LIMITER_C_COMPRESSION_POINT;
    float LIMITER_Y_MAX_OUTPUT;
    float LIMITER_C_MAX_OUTPUT;

#ifdef OPTION_DEBUG
    float LIMITER_YC_BYPASS;
#endif  // OPTION_DEBUG

#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

// Aliases for the push constant fields used by the limiter.
#define LIMITER_TYPE config.LIMITER_YC_TYPE
#define LIMITER_Y_COMPRESSION_POINT config.LIMITER_Y_COMPRESSION_POINT
#define LIMITER_C_COMPRESSION_POINT config.LIMITER_C_COMPRESSION_POINT
#define LIMITER_Y_MAX_OUTPUT config.LIMITER_Y_MAX_OUTPUT
#define LIMITER_C_MAX_OUTPUT config.LIMITER_C_MAX_OUTPUT

#ifdef OPTION_DEBUG
// Debug bypass alias; compiled only with OPTION_DEBUG.
#define LIMITER_BYPASS config.LIMITER_YC_BYPASS
#endif  // OPTION_DEBUG


#pragma stage vertex
// Vertex position from the quad geometry.
layout(location = 0) in vec4 Position;
// Texture coordinate from the quad geometry.
layout(location = 1) in vec2 TexCoord;
// Texture coordinate passed to the fragment stage.
layout(location = 0) out vec2 vTexCoord;
// Compression point in volts (x = Y, y = C), not above the peak.
layout(location = 1) flat out vec2 compression;
// Maximum output in volts (x = Y, y = C).
layout(location = 2) flat out vec2 peak;

// Vertex stage: transforms the quad and computes the per-channel limits.
void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;

    compression = vec2(LIMITER_Y_COMPRESSION_POINT, LIMITER_C_COMPRESSION_POINT) * 10e-3; // Convert IRE to V
    peak = vec2(LIMITER_Y_MAX_OUTPUT, LIMITER_C_MAX_OUTPUT) * 10e-3; // Convert IRE to V

    // Ensure compression is not greater than peak
    compression = min(compression, peak);
}

#pragma stage fragment
// Texture coordinate from the vertex stage.
layout(location = 0) in vec2 vTexCoord;
// Compression point in volts from the vertex stage.
layout(location = 1) flat in vec2 compression;
// Maximum output in volts from the vertex stage.
layout(location = 2) flat in vec2 peak;
// Output: limited luma in R, limited chroma in G, zero in B, alpha 1.
layout(location = 0) out vec4 FragColor;
// Input: Y/C signal in R (luma) and G (chroma).
layout(set = 0, binding = 1) uniform sampler2D Source;

// Limits luma and chroma around the compression point.
// Negative luma uses half the positive limits; chroma is symmetric.
//
// Parameters:
//   - `yc`: input in volts, x = Y and y = C
//   - `compression`: compression points in volts, x = Y and y = C
//   - `peak`: maximum outputs in volts, x = Y and y = C
//   - `hard`: true for a hard knee, false for a soft knee
//
// Returns: limited vec2(Y, C) in volts
vec2 limit_yc(vec2 yc, vec2 compression, vec2 peak, bool hard)
{
    // Negative luma gets half the positive limits; chroma stays symmetric.
    vec2 negative_scale = vec2(0.5, 1.0);
    vec2 negative_compression = compression * negative_scale;
    if (hard)
        return clamp(yc, -negative_compression, compression);

    vec2 positive_range = peak - compression;
    vec2 negative_range = positive_range * negative_scale;
    vec2 soft_p = positive_range * tanh((yc - compression) / positive_range) + compression;
    vec2 soft_n = negative_range * tanh((yc + negative_compression) / negative_range)
        - negative_compression;
    yc = mix(yc, soft_p, greaterThan(yc, compression));
    return mix(yc, soft_n, lessThan(yc, -negative_compression));
}

// Fragment stage: applies the limiter to the sampled Y/C signal.
void main()
{
    vec2 yc = texture(Source, vTexCoord).rg;

#ifdef OPTION_DEBUG
    if (LIMITER_BYPASS > 0.5) {
        FragColor = vec4(yc, 0.0, 1.0);  // Strip sync or any other metadata
        return;
    }
#endif  // OPTION_DEBUG

    FragColor = vec4(limit_yc(yc, compression, peak, LIMITER_TYPE > 0.5), 0.0, 1.0);
}
