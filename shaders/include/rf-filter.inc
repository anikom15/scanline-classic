// Filename: rf-filter.inc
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
#include "dsp.inc"
#include "filter-taps.inc"
#include "window.inc"

#ifndef RF_FILTER_INC
#define RF_FILTER_INC

const float IQ_RF_HAMMING_TRANSITION = 3.3;
const float IQ_RF_CONSUMER_SHELF_OFFSET_MHZ = 0.15;

// rolloff_mhz is the transition width in MHz. Returns the smallest odd tap count
// from the configured Hamming transition estimate; callers must provide a
// positive rolloff to avoid division by zero.
float iq_rf_taps(float rolloff_mhz)
{
    return float(int(ceil(IQ_RF_HAMMING_TRANSITION *
        (DSP_SD_IQ_WORKING_FS / 1.0e6) / rolloff_mhz)) | 1);
}

// percent is the user shelf amount in percent. Returns its 0.02-scaled gain only
// for a transmitter using non-VSB modulation; otherwise returns zero.
float iq_rf_tracking(bool transmitter, bool vsb, float percent)
{
    return transmitter && !vsb ? percent * 0.02 : 0.0;
}

// offset is a tap displacement in samples; upper and vestige are normalized
// frequency limits, and their tap counts set each window's support. vsb selects
// the single-sideband form; tracking adds the transmitter-only shelf correction.
// Returns (real, imaginary) kernel weight, with an explicit finite center-tap
// value at offset zero. This helper has no state side effects.
vec2 iq_rf_kernel(
    float offset, float upper, float vestige, float upper_taps,
    float vestige_taps, bool vsb, float tracking
)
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
    float imaginary_part =
        (cos(2.0 * PI * vestige * offset) * vestige_window
            - cos(2.0 * PI * upper * offset) * upper_window)
        / (PI * offset);
    imaginary_part = vsb ? imaginary_part : 0.5 * imaginary_part;
    if (tracking > 0.0) {
        // Add an upper-sideband shelf without boosting the carrier or lower sideband.
        real_part += tracking
            * (sin(2.0 * PI * upper * offset) * upper_window
                - sin(2.0 * PI * shelf * offset) * vestige_window)
            / (2.0 * PI * offset);
        imaginary_part += tracking
            * (cos(2.0 * PI * shelf * offset) * vestige_window
                - cos(2.0 * PI * upper * offset) * upper_window)
            / (2.0 * PI * offset);
    }
    return vec2(real_part, imaginary_part);
}

// Return false for unsupported settings or carrier gain at or below EPS.
bool rf_filter_design(
    vec2 upper_parameters, float vestige_bandwidth,
    float vestige_rolloff, float tracking_percent,
    bool transmitter, bool vsb, out vec4 design
)
{
    float fs_mhz = DSP_SD_IQ_WORKING_FS / 1.0e6;
    bool valid = upper_parameters.x > vestige_bandwidth &&
        vestige_bandwidth > 0.0 &&
        upper_parameters.y >= 0.25 && vestige_rolloff >= 0.25 &&
        upper_parameters.x + 0.5 * upper_parameters.y < 0.5 * fs_mhz;
    if (transmitter && !vsb)
        valid = valid && tracking_percent >= 0.0 && tracking_percent <= 100.0;
    if (!valid) {
        design = vec4(0.0);
        return false;
    }

    float upper = upper_parameters.x / fs_mhz;
    float vestige = vestige_bandwidth / fs_mhz;
    float upper_taps = iq_rf_taps(upper_parameters.y);
    float vestige_taps = iq_rf_taps(vestige_rolloff);
    int radius = int((max(upper_taps, vestige_taps) - 1.0) * 0.5);
    float tracking = iq_rf_tracking(transmitter, vsb, tracking_percent);
    float gain = 0.0;
    for (int k = 0; k < IQ_RF_FILTER_MAX_TAPS; ++k) {
        int offset = k - radius;
        if (offset > radius)
            break;
        gain += iq_rf_kernel(
            float(offset), upper, vestige, upper_taps, vestige_taps,
            vsb, tracking
        ).x;
    }
    design = vec4(upper_taps, vestige_taps, gain, vsb ? 1.0 : 0.0);
    return !(gain <= EPS);
}

// Filter one packed IQ sample; invalid allocations are magenta and padding is zero.
vec4 rf_filter_sample(
    sampler2D source, vec2 source_size, vec2 pixel,
    float iq_width, float iq_length, float texture_fits,
    vec4 design, vec2 upper_parameters, float vestige_bandwidth,
    float tracking_percent, bool transmitter
)
{
    float index = pixel.y * iq_width + pixel.x;
    if (texture_fits < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    if (pixel.x >= iq_width || index >= iq_length)
        return vec4(0.0);

    float fs_mhz = DSP_SD_IQ_WORKING_FS / 1.0e6;
    float upper = upper_parameters.x / fs_mhz;
    float vestige = vestige_bandwidth / fs_mhz;
    int radius = int((max(design.x, design.y) - 1.0) * 0.5);
    bool vsb = design.w > 0.5;
    float tracking = iq_rf_tracking(transmitter, vsb, tracking_percent);
    vec2 filtered = vec2(0.0);
    for (int k = 0; k < IQ_RF_FILTER_MAX_TAPS; ++k) {
        int offset = k - radius;
        if (offset > radius)
            break;
        vec2 tap = iq_rf_kernel(
            float(offset), upper, vestige, design.x, design.y,
            vsb, tracking
        );
        vec2 signal = fetch_input_sample(
            source, source_size, index - float(offset),
            iq_width, iq_length - 1.0
        ).rg;
        filtered += vec2(
            tap.x * signal.x - tap.y * signal.y,
            tap.x * signal.y + tap.y * signal.x
        );
    }
    return vec4(filtered / design.z, 0.0, 1.0);
}

#endif  // RF_FILTER_INC
