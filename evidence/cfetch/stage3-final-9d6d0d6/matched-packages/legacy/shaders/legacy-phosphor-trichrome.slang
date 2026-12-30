#version 450

// Filename: legacy-phosphor-trichrome.slang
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

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/dea-factory-colorimetry.inc"
#include "menus/parameters/dfa-factory-phosphor.inc"
#include "menus/parameters/ada-user-input-common.inc"

#include "include/region-select.inc"
#include "include/phosphor-trichrome.inc"
#include "include/contract-field-rate.inc"
#include "include/timing-selection.inc"

#pragma parameter DEBUG_PHOSPHOR_TRICHROME_HEADER " —— Debug Phosphor Trichrome —— " 0.0 0.0 0.0 0.0
#pragma parameter PHOSPHOR_BYPASS "Phosphor trichrome bypass" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    uint FrameCount;
    float OriginalFPS;
    uint TotalSubFrames;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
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
    float BW_ENABLE;
    float BW_PHOSPHOR;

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

    if (config.BW_ENABLE < 0.5) {
        phosphor_decay_parameters(
            vec3(PHOSPHOR_DECAY_10_R, PHOSPHOR_DECAY_10_G, PHOSPHOR_DECAY_10_B),
            vec3(PHOSPHOR_DECAY_0P1_R, PHOSPHOR_DECAY_0P1_G, PHOSPHOR_DECAY_0P1_B),
            vn, vtau
        );

        luma_weights = phosphor_luma_weights(
            COLORIMETRY_PRESET, vec2(R_X, R_Y), vec2(G_X, G_Y),
            vec2(B_X, B_Y), vec2(W_X, W_Y)
        );
    } else {
        luma_weights = vec3(1.0, 0.0, 0.0);

        if (config.BW_PHOSPHOR < 0.5) {
            phosphor_decay_parameters(
                vec3(0.1, 0.0, 0.0),
                vec3(0.08, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 1.5) {
            phosphor_decay_parameters(
                vec3(0.1, 0.0, 0.0),
                vec3(0.04, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 2.5) {
            phosphor_decay_parameters(
                vec3(4.0, 0.0, 0.0),
                vec3(0.40, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 3.5) {
            phosphor_decay_parameters(
                vec3(1.0, 0.0, 0.0),
                vec3(0.10, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 4.5) {
            phosphor_decay_parameters(
                vec3(2.0, 0.0, 0.0),
                vec3(0.20, 0.0, 0.0),
                vn, vtau
            );
        }
    }
    // Use per-subframe time step for smoother decay
    int timingProfileMode = timing_profile_select(
        config.TIMING_PROFILE,
        config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525,
        config.REGION_SELECT_625, config.TIMING_MODE
    );
    float subframeFieldRate = contract_subframe_field_rate(
        timingProfileMode,
        config.OriginalSize.y, config.FrameCount, config.FIELD_ODD,
        TOTAL_SUBFRAMES
    );
    vtau = vtau * subframeFieldRate;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec3 vn;
layout(location = 2) in vec3 vtau;
layout(location = 3) in vec3 luma_weights;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Phosphor3Feedback;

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

    color = max(max((TARGET_NITS * luma_weights) * phosphor_persistence(color1 / (TARGET_NITS * luma_weights), vtau, vn), color * (TARGET_NITS * luma_weights)), vec3(0.0));

    FragColor = vec4(color, alpha);
}
