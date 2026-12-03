#version 450

// Filename: display-ypbpr.slang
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
// Display-side component decoder
// ------------------------------
// Input: Real YPbPr voltage
// Output: Real RGB voltage
//
// Implements a polyphase decimator with Kaiser-windowed sinc low-pass prototypes,
// following the same sample-domain resampling model as `display-rgb.slang`.
// Separate filter designs are used for luma (Y) and chroma (Pb/Pr), based on
// the corresponding cutoff and stopband parameters in `display-ypbpr.inc`.
//
// YPbPr is converted to unscaled color differences before filtering.
// The selected standard also determines the luma weights used for RGB.

#pragma name DisplayComponent
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/window.inc"
#include "include/zoh.inc"

#include "menus/parameters/display-ypbpr.inc"
#include "menus/parameters/display-rgb-amp.inc"
#pragma include_optional "../config/options.cfg"
#include "include/contract.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/user-uncommon.inc"


#pragma parameter DEBUG_DISPLAY_COMPONENT_HEADER " —— Debug Display Component —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_COMPONENT_BYPASS "Bypass display component stage" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_COMPONENT_FILTER_BYPASS "Bypass display component filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

#define COMPONENT_INPUT

vec3 display_ypbpr_luma_weights(float input_mode)
{
    if (input_mode == 0.0)
        return vec3(0.299, 0.587, 0.114);
    if (input_mode == 1.0)
        return vec3(0.212, 0.701, 0.087);
    if (input_mode == 2.0)
        return vec3(0.2126, 0.7152, 0.0722);
    float invalid = uintBitsToFloat(0x7fc00000u);
    return vec3(invalid);
}

vec3 display_ypbpr_to_ybr(vec3 ypbpr, vec3 weights)
{
    float pb_scale = 0.5 / (1.0 - weights.b);
    float pr_scale = 0.5 / (1.0 - weights.r);
    return vec3(ypbpr.r, ypbpr.g / pb_scale, ypbpr.b / pr_scale);
}

#define DISPLAY_LUMA_WEIGHTS display_ypbpr_luma_weights(global.YPBPR_INPUT_MODE)
#define DISPLAY_TO_YBR(sample, weights) display_ypbpr_to_ybr(sample, weights)

#include "display-ybr-filter.inc"
