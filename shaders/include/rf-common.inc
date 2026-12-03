// Filename: rf-common.inc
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
// Packed 32 MHz composite and half-rate analytic stream geometry.
#include "common.inc"
#include "dsp.inc"
#include "filter-taps.inc"
#pragma include_optional "../config/options.cfg"
#include "contract.inc"
#include "../menus/parameters/region-select.inc"
#include "../menus/parameters/sys-timing.inc"
#include "timing-profiles.inc"

#ifndef RF_COMMON_INC
#define RF_COMMON_INC

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
#ifdef IQ_FILTER_DOMAIN
    float IQ_TX_FILTER_MODE;
    float IQ_RF_REGION_MODE;
    float IQ_RF_TRACKING;
    float IQ_RF_UPPER_BANDWIDTH;
    float IQ_RF_VESTIGE_BANDWIDTH;
    float IQ_RF_UPPER_ROLLOFF;
    float IQ_RF_VESTIGE_ROLLOFF;
#endif
} global;

#if defined(CV_RF_IQ_ANALYSIS) || defined(IQ_RF_CV_SYNTHESIS)
float rf_iq_interpolation_tap(int k)
{
    float offset = float(2 * k - (CV_IQ_MAX_TAPS - 1));
    return CV_IQ_H[k] * sin(0.5 * PI * offset);
}
#endif

#endif  // RF_COMMON_INC

