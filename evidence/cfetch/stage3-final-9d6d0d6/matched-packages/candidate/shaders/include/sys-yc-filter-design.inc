// Filename: sys-yc-filter-design.inc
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
#include "gaussian.inc"
#include "bandpass.inc"
#include "lowpass.inc"
#include "filter-taps.inc"

#ifndef SYS_YC_FILTER_DESIGN_INC
#define SYS_YC_FILTER_DESIGN_INC

const float SYS_YC_FILTER_ATTENUATION_DB = 3.0;
const float SYS_YC_TRAP_MIN_WIDTH_MHZ = 0.3;

struct SysYCLumaFilterDesign
{
    float filter_param;
    float taps;
    float filter_gain;
    float delay;
};

SysYCLumaFilterDesign sys_yc_luma_filter_design(float fs, float filter_type,
    float bandwidth_mhz)
{
    SysYCLumaFilterDesign design;
    float bandwidth = 1.0e6 * bandwidth_mhz;
    float sigma_seconds = gaussian_sigma(bandwidth, SYS_YC_FILTER_ATTENUATION_DB);
    float max_taps = float(SYS_YC_LUMA_FILTER_MAX_TAPS);
    if (filter_type < 0.5) {
        design.filter_param = sigma_seconds * fs;
        float support = gaussian_decay_time(sigma_seconds, FILTER_THRESHOLD_ANALOG) * fs;
        design.taps = min(2.0 * ceil(support) + 1.0, max_taps);
    } else {
        float cutoff = butterworth_matched_cutoff(
            bandwidth, SYS_YC_FILTER_ATTENUATION_DB, sigma_seconds, EPS);
        float K = tan(PI * clamp(cutoff / max(fs, EPS), 0.0, 0.25));
        design.filter_param = clamp(butterworth_alpha_from_prewarp(K), 0.0, 1.0 - EPS);
        design.taps = clamp(
            ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(design.filter_param, EPS))),
            1.0, max_taps);
    }

    float gain = 0.0;
    float moment = 0.0;
    for (int k = 0; k < int(design.taps); ++k) {
        float t = filter_type < 0.5 ? float(k) - (design.taps - 1.0) / 2.0 : float(k);
        float h = filter_type < 0.5
            ? gaussian(t, design.filter_param)
            : pow(max(design.filter_param, EPS), t);
        gain += h;
        moment += t * h;
    }
    design.filter_gain = max(gain, EPS);
    design.delay = filter_type < 0.5 ? 0.0 : moment / design.filter_gain;
    return design;
}

struct SysYCFilterState
{
    float filter_param;
    float filter_gain;
    float chroma_frequency;
    float trap_frequency;
    float taps;
    float chroma_delay;
    float trap_filter_param;
    float trap_taps;
};

vec2 sys_yc_filter_carrier_frequencies(
    float carrier_hz, float bandpass_error_percent, float trap_error_percent)
{
    float rounded_carrier_hz = ceil(carrier_hz / 1.0e6) * 1.0e6;
    float max_error_hz = abs(rounded_carrier_hz - carrier_hz);
    float bandpass_error_hz = max_error_hz *
        clamp(bandpass_error_percent, -100.0, 100.0) * 0.01;
    float trap_error_hz = max_error_hz *
        clamp(trap_error_percent, -100.0, 100.0) * 0.01;
    return vec2(carrier_hz + bandpass_error_hz, carrier_hz + trap_error_hz);
}

float sys_yc_trap_prototype_bandwidth(float trap_width_mhz, float bandpass_width_mhz)
{
    return trap_width_mhz <= 0.0
        ? bandpass_width_mhz
        : max(trap_width_mhz, SYS_YC_TRAP_MIN_WIDTH_MHZ);
}

float sys_yc_filter_gaussian_taps(float sigma_seconds, float fs)
{
    float support = gaussian_decay_time(sigma_seconds, FILTER_THRESHOLD_ANALOG) * fs;
    return min(2.0 * ceil(support) + 1.0, float(SYS_YC_CHROMA_FILTER_MAX_TAPS));
}

float sys_yc_filter_butterworth_taps(float alpha)
{
    return clamp(
        ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(alpha, EPS))),
        1.0, float(SYS_YC_CHROMA_FILTER_MAX_TAPS));
}

SysYCFilterState sys_yc_filter_design(float fs, float carrier_hz,
    float filter_type, float bandwidth_br, float trap_width,
    float tracking_error, float trap_error, bool trap_enabled)
{
    SysYCFilterState state;
    vec2 carrier_frequencies = sys_yc_filter_carrier_frequencies(
        carrier_hz, tracking_error, trap_error);
    state.chroma_frequency = 2.0 * PI * carrier_frequencies.x / max(fs, EPS);
    state.trap_frequency = 0.0;
    state.trap_filter_param = 0.0;
    state.trap_taps = 0.0;

    float bandwidth = 1.0e6 * bandwidth_br;
    float sigma_seconds = gaussian_sigma(bandwidth, SYS_YC_FILTER_ATTENUATION_DB);
    if (filter_type < 0.5) {
        state.filter_param = sigma_seconds * fs;
        state.taps = sys_yc_filter_gaussian_taps(sigma_seconds, fs);
    } else {
        float cutoff = butterworth_matched_cutoff(
            bandwidth, SYS_YC_FILTER_ATTENUATION_DB, sigma_seconds, EPS);
        float K = tan(PI * clamp(cutoff / max(fs, EPS), 0.0, 0.25));
        state.filter_param = clamp(butterworth_alpha_from_prewarp(K), 0.0, 1.0 - EPS);
        state.taps = sys_yc_filter_butterworth_taps(state.filter_param);
    }

    float gain = 0.0;
    vec2 image = vec2(0.0);
    for (int k = 0; k < int(state.taps); ++k) {
        float t = filter_type < 0.5 ? float(k) - (state.taps - 1.0) / 2.0 : float(k);
        float h = filter_type < 0.5
            ? gaussian(t, state.filter_param)
            : pow(max(state.filter_param, EPS), t);
        gain += h;
        vec2 image_tap = h * vec2(
            cos(2.0 * state.chroma_frequency * t),
            sin(2.0 * state.chroma_frequency * t));
        image += image_tap;
    }
    vec2 carrier_response = vec2(gain + image.x, image.y);
    state.filter_gain = filter_type < 0.5
        ? gaussian_carrier_bandpass_gain(state.filter_param, state.chroma_frequency, state.taps)
        : max(length(carrier_response) * 0.5, EPS);
    state.chroma_delay = filter_type < 0.5
        ? 0.0
        : -atan(carrier_response.y, carrier_response.x) / max(state.chroma_frequency, EPS);

    if (trap_enabled) {
        vec2 trap_frequencies = sys_yc_filter_carrier_frequencies(
            carrier_hz, tracking_error, trap_error);
        state.trap_frequency = 2.0 * PI * trap_frequencies.y / max(fs, EPS);
        float trap_bandwidth = 1.0e6 * sys_yc_trap_prototype_bandwidth(
            trap_width, bandwidth_br);
        float trap_sigma_seconds = gaussian_sigma(
            trap_bandwidth, SYS_YC_FILTER_ATTENUATION_DB);
        if (filter_type < 0.5) {
            state.trap_filter_param = trap_sigma_seconds * fs;
            state.trap_taps = sys_yc_filter_gaussian_taps(trap_sigma_seconds, fs);
        } else {
            float trap_cutoff = butterworth_matched_cutoff(
                trap_bandwidth, SYS_YC_FILTER_ATTENUATION_DB, trap_sigma_seconds, EPS);
            float trap_K = tan(PI * clamp(trap_cutoff / max(fs, EPS), 0.0, 0.25));
            state.trap_filter_param = clamp(
                butterworth_alpha_from_prewarp(trap_K), 0.0, 1.0 - EPS);
            state.trap_taps = sys_yc_filter_butterworth_taps(state.trap_filter_param);
        }
    }
    return state;
}

#endif  // SYS_YC_FILTER_DESIGN_INC
