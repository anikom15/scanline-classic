// Filename: display-cv-setup.inc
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

#include "common.inc"
#include "modulation.inc"
#include "gaussian.inc"
#include "bandpass.inc"
#include "filter-taps.inc"
#include "region-select.inc"

#ifndef DISPLAY_CV_SETUP_INC
#define DISPLAY_CV_SETUP_INC

const float DISPLAY_COMPOSITE_FILTER_ATTENUATION_DB = 3.0;

vec2 display_cv_setup_sigma(float fs, float display_bandpass_width)
{
    vec2 bandwidth = 0.5e6 * vec2(display_bandpass_width, display_bandpass_width);
    return fs * vec2(
        gaussian_sigma(bandwidth.x, DISPLAY_COMPOSITE_FILTER_ATTENUATION_DB),
        gaussian_sigma(bandwidth.y, DISPLAY_COMPOSITE_FILTER_ATTENUATION_DB));
}

float display_cv_setup_taps(vec2 sigma)
{
    float support = gaussian_decay_time(max(sigma.x, sigma.y), FILTER_THRESHOLD_ANALOG);
    return min(2.0 * ceil(support) + 1.0, float(DISPLAY_COMPOSITE_MAX_TAPS));
}

vec4 display_cv_setup_filter(float fs, float display_bandpass_width, float chroma_frequency)
{
    vec2 sigma = display_cv_setup_sigma(fs, display_bandpass_width);
    float taps = display_cv_setup_taps(sigma);
    vec2 gain = max(vec2(
        gaussian_inphase_bandpass_gain(sigma.x, chroma_frequency, taps),
        gaussian_inphase_bandpass_gain(sigma.y, chroma_frequency, taps)), vec2(EPS));
    return vec4(sigma, gain);
}

vec4 display_cv_setup_signal(float system_carrier_hz, float fs, float horizontal_frequency,
    float original_fps, float region_525, float region_625)
{
    float color_lock = region_color_lock(system_carrier_hz, original_fps, region_525, region_625);
    float receiver_mode = region_display_carrier_mode(original_fps, region_525, region_625);
    float display_carrier_hz = compute_receiver_subcarrier_freq(receiver_mode, system_carrier_hz);
    float chroma_frequency = 2.0 * PI * display_carrier_hz / max(fs, EPS);
    return vec4(chroma_frequency, horizontal_frequency, color_lock, display_carrier_hz);
}

#endif  // DISPLAY_CV_SETUP_INC
