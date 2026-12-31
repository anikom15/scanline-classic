// Filename: display-yc-sharpen-setup.inc
//
// Copyright (C) 2025-2026 W. M. Martinez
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
#include "gaussian.inc"
#include "filter-taps.inc"

#ifndef DISPLAY_YC_SHARPEN_SETUP_INC
#define DISPLAY_YC_SHARPEN_SETUP_INC

const float SHARPNESS_MAX_TAPS = float(SHARPEN_MAX_TAPS);
const float SHARPNESS_PRIMARY_BANDWIDTH_HZ = 3.0e6;
const float SHARPNESS_SECONDARY_BANDWIDTH_HZ = 2.0e6;
const float SHARPNESS_ATTEN_DB = 40.0;

vec4 display_yc_sharpen_filters(float fs)
{
    float emphasis_sigma = gaussian_sigma(SHARPNESS_PRIMARY_BANDWIDTH_HZ / fs, SHARPNESS_ATTEN_DB);
    float emphasis2_sigma = gaussian_sigma(SHARPNESS_SECONDARY_BANDWIDTH_HZ / fs, SHARPNESS_ATTEN_DB);
    return vec4(3.0e6, emphasis_sigma, 8.0e6, emphasis2_sigma);
}

vec4 display_yc_sharpen_params(vec4 filters)
{
    float emphasis_sigma = filters.y;
    float emphasis2_sigma = filters.w;
    float tap_radius1 = gaussian_decay_time(emphasis_sigma, FILTER_THRESHOLD_ANALOG);
    float tap_count1 = min(2.0 * ceil(tap_radius1) + 1.0, SHARPNESS_MAX_TAPS);
    float tap_radius2 = gaussian_decay_time(emphasis2_sigma, FILTER_THRESHOLD_ANALOG);
    float tap_count2 = min(2.0 * ceil(tap_radius2) + 1.0, SHARPNESS_MAX_TAPS);

    float gain1 = 0.0;
    for (int k = 0; k < int(tap_count1); ++k) {
        float n = float(k) - (tap_count1 - 1.0) / 2.0;
        gain1 += gaussian(n, emphasis_sigma);
    }
    float gain2 = 0.0;
    for (int k = 0; k < int(tap_count2); ++k) {
        float n = float(k) - (tap_count2 - 1.0) / 2.0;
        gain2 += gaussian(n, emphasis2_sigma);
    }
    return vec4(tap_count1, gain1, tap_count2, gain2);
}

#endif  // DISPLAY_YC_SHARPEN_SETUP_INC
