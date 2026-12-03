#version 450

// Filename: display-yc-filter.slang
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
// Display-side S-Video decoder II, filter
// ---------------------------------------
// Input: Real YBR voltage
// Output: Real RGB voltage
//
// Implements a polyphase decimator with Kaiser-windowed sinc low-pass prototypes,
// following the same sample-domain resampling model as `display-rgb.slang`.
// Separate filter designs are used for luma (Y) and chroma (C), based on the
// corresponding cutoff and stopband parameters in `display-yc.inc`.
//
// After resampling/filtering in the YBR domain, component gain/bias are
// applied, the signal is decoded to RGB, and the final RGB amplifier plus
// blue-only toggle are applied.

#pragma name DisplaySVideo
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/color.inc"
#include "include/contract.inc"
#include "include/dsp.inc"
#include "include/window.inc"
#include "include/zoh.inc"

#include "menus/parameters/display-yc.inc"
#include "menus/parameters/display-rgb-amp.inc"
#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "menus/parameters/user-uncommon.inc"


#pragma parameter DEBUG_DISPLAY_SVIDEO_FILTER_HEADER " —— Debug Display S-Video Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_COMPONENT_BYPASS "Bypass display S-Video stage" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_COMPONENT_FILTER_BYPASS "Bypass display S-Video filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

#define SVIDEO_INPUT

#define DISPLAY_LUMA_WEIGHTS RGB_TO_Y_601
#define DISPLAY_TO_YBR(sample, weights) (sample)

#include "display-ybr-filter.inc"
