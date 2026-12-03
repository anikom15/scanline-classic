// Filename: rf-filter-common.inc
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
// Complex RF-envelope channel filters, sampled at DSP_SD_IQ_WORKING_FS.
#define IQ_FILTER_DOMAIN
#include "rf-common.inc"
#include "region-select.inc"
#include "rf-region.inc"
#include "window.inc"
#include "../menus/parameters/rf-filter.inc"

#ifndef RF_FILTER_COMMON_INC
#define RF_FILTER_COMMON_INC

const float IQ_RF_HAMMING_TRANSITION = 3.3;
const float IQ_RF_CONSUMER_SHELF_OFFSET_MHZ = 0.15;

#ifdef IQ_TX_STAGE
const bool IQ_RF_TRANSMITTER = true;
#else
const bool IQ_RF_TRANSMITTER = false;
#endif

// rolloff_mhz is the transition width in MHz. Returns the smallest odd tap count
// from the configured Hamming transition estimate; callers must provide a
// positive rolloff to avoid division by zero.
float iq_rf_taps(float rolloff_mhz)
{
    return float(int(ceil(IQ_RF_HAMMING_TRANSITION *
        (DSP_SD_IQ_WORKING_FS / 1.0e6) / rolloff_mhz)) | 1);
}

// percent is the user shelf amount in percent. Returns its 0.02-scaled gain only
// in transmitter builds and for non-VSB modulation; otherwise returns zero.
float iq_rf_tracking(bool vsb, float percent)
{
    return IQ_RF_TRANSMITTER && !vsb ? percent * 0.02 : 0.0;
}

// offset is a tap displacement in samples; upper and vestige are normalized
// frequency limits, and their tap counts set each window's support. vsb selects
// the single-sideband form; tracking adds the transmitter-only shelf correction.
// Returns (real, imaginary) kernel weight, with an explicit finite center-tap
// value at offset zero. This helper has no state side effects.
vec2 iq_rf_kernel(float offset, float upper, float vestige, float upper_taps,
                  float vestige_taps, bool vsb, float tracking)
{
    float upper_window = abs(offset) <= 0.5 * (upper_taps - 1.0)
        ? hamming(offset, upper_taps) : 0.0;
    float vestige_window = abs(offset) <= 0.5 * (vestige_taps - 1.0)
        ? hamming(offset, vestige_taps) : 0.0;
    float shelf = vestige + IQ_RF_CONSUMER_SHELF_OFFSET_MHZ / (DSP_SD_IQ_WORKING_FS / 1.0e6);
    if (offset == 0.0) {
        float center = vsb ? 2.0 * upper : upper + vestige;
        return vec2(center + tracking * (upper - shelf), 0.0);
    }
    float real_part = vsb
        ? sin(2.0 * PI * upper * offset) * upper_window / (PI * offset)
        : (sin(2.0 * PI * upper * offset) * upper_window +
           sin(2.0 * PI * vestige * offset) * vestige_window) / (2.0 * PI * offset);
    float imaginary_part = (cos(2.0 * PI * vestige * offset) * vestige_window -
                            cos(2.0 * PI * upper * offset) * upper_window) / (PI * offset);
    imaginary_part = vsb ? imaginary_part : 0.5 * imaginary_part;
    if (tracking > 0.0) {
        // Add an upper-sideband shelf without boosting the carrier or lower sideband.
        real_part += tracking * (sin(2.0 * PI * upper * offset) * upper_window -
                      sin(2.0 * PI * shelf * offset) * vestige_window) / (2.0 * PI * offset);
        imaginary_part += tracking * (cos(2.0 * PI * shelf * offset) * vestige_window -
                           cos(2.0 * PI * upper * offset) * upper_window) / (2.0 * PI * offset);
    }
    return vec2(real_part, imaginary_part);
}

#endif  // RF_FILTER_COMMON_INC
