#version 450

// Filename: phosphor-trichrome.slang
//
// Copyright (C) 2023, 2025 W. M. Martinez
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
// Trichrome phosphor simulation
// ------------------------------------------------
// Input: Linear YrYgYb signal
// Output: Linear YrYgYb signal

#pragma name Phosphor3
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/color.inc"

#pragma include_optional "../config/options.cfg"
#include "include/contract.inc"
#include "include/region-select.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/colorimetry.inc"
#include "menus/parameters/phosphor.inc"


#pragma parameter DEBUG_PHOSPHOR_TRICHROME_HEADER " —— Debug Phosphor Trichrome —— " 0.0 0.0 0.0 0.0
#pragma parameter PHOSPHOR_BYPASS "Phosphor trichrome bypass" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    uint FrameCount;
    float OriginalFPS;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    uint TotalSubFrames;
    float PHOSPHOR_DECAY_10_R;
    float PHOSPHOR_DECAY_10_G;
    float PHOSPHOR_DECAY_10_B;

    float PHOSPHOR_DECAY_0P1_R;
    float PHOSPHOR_DECAY_0P1_G;
    float PHOSPHOR_DECAY_0P1_B;

    float COLORIMETRY_R_X;
    float COLORIMETRY_R_Y;
    float COLORIMETRY_G_X;
    float COLORIMETRY_G_Y;
    float COLORIMETRY_B_X;
    float COLORIMETRY_B_Y;
    float COLORIMETRY_W_X;
    float COLORIMETRY_W_Y;
    float COLORIMETRY_PRESET;
    float REGION_SELECT_525;
    float REGION_SELECT_625;

#ifdef OPTION_DEBUG
    float PHOSPHOR_BYPASS;
#endif  // OPTION_DEBUG

} config;

#ifdef OPTION_DEBUG
#define PHOSPHOR_BYPASS config.PHOSPHOR_BYPASS
#endif  // OPTION_DEBUG

// Subframe support
#define TOTAL_SUBFRAMES config.TotalSubFrames

#define PHOSPHOR_DECAY_10_R config.PHOSPHOR_DECAY_10_R
#define PHOSPHOR_DECAY_10_G config.PHOSPHOR_DECAY_10_G
#define PHOSPHOR_DECAY_10_B config.PHOSPHOR_DECAY_10_B

#define PHOSPHOR_DECAY_0P1_R config.PHOSPHOR_DECAY_0P1_R
#define PHOSPHOR_DECAY_0P1_G config.PHOSPHOR_DECAY_0P1_G
#define PHOSPHOR_DECAY_0P1_B config.PHOSPHOR_DECAY_0P1_B

#define COLORIMETRY_PRESET region_resolve_colorimetry(config.COLORIMETRY_PRESET, config.OriginalFPS, config.REGION_SELECT_525)
#define R_X config.COLORIMETRY_R_X
#define R_Y config.COLORIMETRY_R_Y
#define G_X config.COLORIMETRY_G_X
#define G_Y config.COLORIMETRY_G_Y
#define B_X config.COLORIMETRY_B_X
#define B_Y config.COLORIMETRY_B_Y
#define W_X config.COLORIMETRY_W_X
#define W_Y config.COLORIMETRY_W_Y

layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec3 vn;
layout(location = 2) out vec3 vtau;
layout(location = 3) flat out vec3 luma_weights;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    vec3 t10 = 0.001 * vec3(
        PHOSPHOR_DECAY_10_R,
        PHOSPHOR_DECAY_10_G,
        PHOSPHOR_DECAY_10_B);
    vec3 t0p1 = vec3(
        PHOSPHOR_DECAY_0P1_R,
        PHOSPHOR_DECAY_0P1_G,
        PHOSPHOR_DECAY_0P1_B);

    // Ensure that t10 is greater than zero
    t10 = max(t10, vec3(EPS));

    // Ensure t0p1 is bounded
    t0p1 = max(t0p1, vec3(0.01));

    // R and a from the system of equations for phosphor decay
    // from 10% and 0.1% decay time constants
    vec3 R = t0p1 / t10;
    vec3 a = (-1.0 + sqrt(4.0 * R - 3.0)) / 2.0;
    vn = log(10.0) / log(a);
    vtau = t10 / (pow(vec3(10.0), 1.0 / vn) - 1.0);

    // Use per-subframe time step for smoother decay
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE,
        config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525,
        config.REGION_SELECT_625, config.TIMING_MODE);
    float subframeFieldRate = contract_subframe_field_rate(timingProfileMode,
        config.OriginalSize.y, config.FrameCount, config.FIELD_ODD,
        TOTAL_SUBFRAMES, config.OriginalFPS);
    vtau = vtau * subframeFieldRate;

    mat3 RGB_to_XYZ;

#ifdef OPTION_NOCOLOR
    RGB_to_XYZ = sRGB_TO_XYZ;
#else
    if (COLORIMETRY_PRESET < 0.5) {
        vec3 ref_XYZ = xyY_to_XYZ(vec3(W_X, W_Y, 1.0));
        vec3 red_XYZ = xyY_to_XYZ(vec3(R_X, R_Y, 1.0));
        vec3 green_XYZ = xyY_to_XYZ(vec3(G_X, G_Y, 1.0));
        vec3 blue_XYZ = xyY_to_XYZ(vec3(B_X, B_Y, 1.0));

        RGB_to_XYZ = get_RGB_to_XYZ(red_XYZ, green_XYZ, blue_XYZ, ref_XYZ);
    } else if (COLORIMETRY_PRESET < 1.5) {
        RGB_to_XYZ = SMPTE_C_TO_XYZ;
    } else if (COLORIMETRY_PRESET < 2.5) {
        RGB_to_XYZ = NTSC_J_TO_XYZ;
    } else if (COLORIMETRY_PRESET < 3.5) {
        RGB_to_XYZ = EBU_TO_XYZ;
    } else {
        RGB_to_XYZ = sRGB_TO_XYZ;
    }
#endif // OPTION_NOCOLOR

    luma_weights = vec3(RGB_to_XYZ[0][1], RGB_to_XYZ[1][1], RGB_to_XYZ[2][1]);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec3 vn;
layout(location = 2) in vec3 vtau;
layout(location = 3) in vec3 luma_weights;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Phosphor3Feedback;

vec3 persistence(vec3 x, vec3 tau, vec3 n)
{
    vec3 decay = pow(1.0 + 1.0 / tau * pow(x, 1.0 / n), n);

    return min(x / max(decay, vec3(EPS)), x * (1.0 - EPS));
}

void main()
{
    vec2 Tex = vTexCoord;

    vec4 src = texture(Source, Tex);
    vec3 color = src.rgb;
    float alpha = src.a;

    // Early exit for full bypass

#ifdef OPTION_NOPHOSPHOR
    FragColor = vec4(color, alpha);
    return;
#endif  // OPTION_NOPHOSPHOR

#ifdef OPTION_DEBUG
    if (PHOSPHOR_BYPASS >= 1.0) {
        FragColor = vec4(color, alpha);
        return;
    }
#endif  // OPTION_DEBUG

    vec3 color1 = texture(Phosphor3Feedback, Tex).rgb;

    color = max(max((TARGET_NITS * luma_weights) * persistence(color1 / (TARGET_NITS * luma_weights), vtau, vn), color * (TARGET_NITS * luma_weights)), vec3(0.0));

    FragColor = vec4(color, alpha);
}
