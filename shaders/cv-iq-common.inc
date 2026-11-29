// Filename: cv-iq-common.inc
// Copyright (C) 2026 W. M. Martinez
// SPDX-License-Identifier: GPL-3.0-or-later
//
// Packed 32 MHz composite and half-rate analytic stream geometry.
#include "common.inc"
#include "contract.inc"
#include "dsp.inc"
#include "filter-taps.inc"
#pragma include_optional "../config/options.cfg"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"
#include "timing-profiles.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
    float V_FREQ_MODE;
    float V_FREQ;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float PIXEL_CLOCK_MODE;
    float PIXEL_CLOCK_WHOLE;
    float H_FREQ_MODE;
    float H_FREQ;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;
    float PIXEL_CLOCK_FRAC6;
    float PIXEL_CLOCK_FRAC11;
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

