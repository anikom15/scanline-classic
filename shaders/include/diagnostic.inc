// Filename: diagnostic.inc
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

#include "common.inc"
#include "rf-modulation.inc"

#ifndef DIAGNOSTIC_INC
#define DIAGNOSTIC_INC

// Stage diagnostics. A failed stage shows magenta, written in the units of the signal the
// stage outputs so that the later passes decode it like any other picture.
//
// Alpha is metadata (sync level or make-up gain). A diagnostic does not change it: every
// helper takes the value the stage's normal output would carry. The two exceptions are a
// failure of the stage that produces that metadata: no sync level for the sync stage, and
// unity gain for the gain stage.

// Rec. 601 luma of magenta.
const float DIAGNOSTIC_LUMA = 0.413;

// Normalized RGB signal and linear light.
vec4 diagnostic_rgb(float alpha)
{
    return vec4(VIOLET, alpha);
}

// Component signal as (Y, B-Y, R-Y).
vec4 diagnostic_ybr(float alpha)
{
    return vec4(DIAGNOSTIC_LUMA, 1.0 - DIAGNOSTIC_LUMA, 1.0 - DIAGNOSTIC_LUMA, alpha);
}

// Y/C and composite signals. Chroma needs a valid subcarrier phase, which a failed stage
// cannot assume, so only the luma of magenta is carried.
vec4 diagnostic_luma(float alpha)
{
    return vec4(DIAGNOSTIC_LUMA, 0.0, 0.0, alpha);
}

// RF and IQ signals: the carrier amplitude of the diagnostic luma, in phase.
vec4 diagnostic_rf(float alpha)
{
    return vec4(rf_cv_modulation_amplitude(DIAGNOSTIC_LUMA), 0.0, 0.0, alpha);
}

// Luminance in nits per primary (YrYgYb), used after the phosphor stage. The source
// colorimetry is unknown when timing is invalid, so Rec. 601 weights set the balance.
vec4 diagnostic_nits(float alpha)
{
    return vec4(vec3(0.299, 0.0, 0.114) * TARGET_NITS, alpha);
}

// Alpha of the input texel under an output pixel, for stages that pass it through. The
// position is clamped, so a diagnostic never reads outside the texture.
float diagnostic_input_alpha(sampler2D source, vec2 pixel)
{
    ivec2 limit = textureSize(source, 0) - ivec2(1);
    return texelFetch(source, clamp(ivec2(pixel), ivec2(0), limit), 0).a;
}

#endif  // DIAGNOSTIC_INC
