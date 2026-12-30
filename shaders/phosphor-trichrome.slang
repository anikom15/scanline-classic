#version 450

// Filename: phosphor-trichrome.slang
//
// Copyright (C) 2023, 2025, 2026 W. M. Martinez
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
// Trichrome phosphor persistence for linear YrYgYb signals.
// Input: Linear YrYgYb signal
// Output: Linear weighted YrYgYb signal

#pragma name Phosphor3
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/dea-factory-colorimetry.inc"
#include "menus/parameters/dfa-factory-phosphor.inc"
#include "menus/parameters/ada-user-input-common.inc"

#pragma parameter DEBUG_PHOSPHOR_TRICHROME_HEADER " —— Debug Phosphor Trichrome —— " 0.0 0.0 0.0 0.0
#pragma parameter PHOSPHOR_BYPASS "Phosphor trichrome bypass" 0.0 0.0 1.0 1.0

#include "include/region-select.inc"
#include "include/timing-properties.inc"
#include "include/phosphor-trichrome.inc"
#include "include/cfetch-timing.inc"

layout(push_constant) uniform Push
{
    vec4 TimingSize;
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
    float BW_ENABLE;
    float BW_PHOSPHOR;

#ifdef OPTION_DEBUG
    float PHOSPHOR_BYPASS;
#endif

} config;

layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) out vec3 vn;
layout(location = 2) out vec3 vtau;
layout(location = 3) flat out vec3 luma_weights_525;
layout(location = 4) flat out vec3 luma_weights_625;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    if (config.BW_ENABLE < 0.5) {
        phosphor_decay_parameters(
            vec3(config.PHOSPHOR_DECAY_10_R, config.PHOSPHOR_DECAY_10_G, config.PHOSPHOR_DECAY_10_B),
            vec3(config.PHOSPHOR_DECAY_0P1_R, config.PHOSPHOR_DECAY_0P1_G, config.PHOSPHOR_DECAY_0P1_B),
            vn, vtau
        );
        // The vertex stage cannot read Timing, so weigh both line standards.
        for (int i = 0; i < 2; ++i) {
            float preset = region_resolve_colorimetry(
                config.COLORIMETRY_PRESET, i == 0 ? 525.0 : 625.0,
                config.REGION_SELECT_525
            );
            vec3 weights = phosphor_luma_weights(
                preset,
                vec2(config.COLORIMETRY_R_X, config.COLORIMETRY_R_Y),
                vec2(config.COLORIMETRY_G_X, config.COLORIMETRY_G_Y),
                vec2(config.COLORIMETRY_B_X, config.COLORIMETRY_B_Y),
                vec2(config.COLORIMETRY_W_X, config.COLORIMETRY_W_Y)
            );
            if (i == 0)
                luma_weights_525 = weights;
            else
                luma_weights_625 = weights;
        }
    } else {
        luma_weights_525 = vec3(1.0, 0.0, 0.0);
        luma_weights_625 = luma_weights_525;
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
                vec3(1.0, 0.0, 0.0),
                vec3(0.08, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 3.5) {
            phosphor_decay_parameters(
                vec3(0.1, 0.0, 0.0),
                vec3(0.08, 0.0, 0.0),
                vn, vtau
            );
        } else if (config.BW_PHOSPHOR < 4.5) {
            phosphor_decay_parameters(
                vec3(1.0, 0.0, 0.0),
                vec3(0.04, 0.0, 0.0),
                vn, vtau
            );
        }
    }
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) in vec3 vn;
layout(location = 2) in vec3 vtau;
layout(location = 3) flat in vec3 luma_weights_525;
layout(location = 4) flat in vec3 luma_weights_625;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Phosphor3Feedback;
layout(set = 0, binding = 3) uniform sampler2D Timing;

void main()
{
    vec4 src = texture(Source, vTexCoord);
#ifdef OPTION_NOPHOSPHOR
    FragColor = src;
    return;
#endif
#ifdef OPTION_DEBUG
    if (config.PHOSPHOR_BYPASS >= 1.0) {
        FragColor = src;
        return;
    }
#endif
    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 rates = cfetch_timing_field_rates(Timing);
    if (rates.w != 1.0 || !(rates.y > 0.0) || isinf(rates.y)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float line_standard = timing_profile_line_standard(int(header.y));
    if (!(line_standard == 525.0 || line_standard == 625.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec3 luma_weights = line_standard == 625.0 ? luma_weights_625 : luma_weights_525;
    vec3 color1 = texture(Phosphor3Feedback, vTexCoord).rgb;
    vec3 color = max(max((TARGET_NITS * luma_weights) * phosphor_persistence(
        color1 / (TARGET_NITS * luma_weights), vtau * rates.y, vn),
        src.rgb * (TARGET_NITS * luma_weights)), vec3(0.0));
    FragColor = vec4(color, src.a);
}
