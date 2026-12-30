// Filename: sys-component-filter.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#include "common.inc"
#include "gaussian.inc"
#include "lowpass.inc"
#include "filter-taps.inc"

#ifndef SYS_COMPONENT_FILTER_INC
#define SYS_COMPONENT_FILTER_INC

const float SYS_COMPONENT_FILTER_ATTENUATION_DB = 3.0;

void sys_component_filter_design(float fs_current, float filter_type,
    float bandwidth_y, float bandwidth_br, out vec3 sigma,
    out float taps, out vec3 kernel_gain)
{
    float max_taps = float(SYS_COMPONENT_MAX_TAPS);
    if (filter_type < 0.5) {
        vec3 sigma_seconds = vec3(
            gaussian_sigma(bandwidth_y * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(bandwidth_br * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(bandwidth_br * 1.0e6, SYS_COMPONENT_FILTER_ATTENUATION_DB));
        float sigma_max_seconds = max(sigma_seconds.x, max(sigma_seconds.y, sigma_seconds.z));
        float t_support_seconds = gaussian_decay_time(sigma_max_seconds, FILTER_THRESHOLD_ANALOG);
        sigma = sigma_seconds * fs_current;
        taps = max(1.0, min(2.0 * ceil(t_support_seconds * fs_current) + 1.0, max_taps));
        kernel_gain = gaussian_lowpass_gain(sigma, taps);
    } else {
        vec2 gaussian_cutoff_freq = 1e6 * vec2(bandwidth_y, bandwidth_br);
        vec2 sigma_seconds = vec2(
            gaussian_sigma(gaussian_cutoff_freq.x, SYS_COMPONENT_FILTER_ATTENUATION_DB),
            gaussian_sigma(gaussian_cutoff_freq.y, SYS_COMPONENT_FILTER_ATTENUATION_DB));
        vec2 butterworth_cutoff_freq = vec2(
            butterworth_matched_cutoff(gaussian_cutoff_freq.x,
                SYS_COMPONENT_FILTER_ATTENUATION_DB, sigma_seconds.x, EPS),
            butterworth_matched_cutoff(gaussian_cutoff_freq.y,
                SYS_COMPONENT_FILTER_ATTENUATION_DB, sigma_seconds.y, EPS));
        vec2 K = tan(PI * butterworth_cutoff_freq / fs_current);
        vec2 alpha = butterworth_alpha_from_prewarp(K);
        sigma = vec3(alpha.x, alpha.y, alpha.y);
        taps = min(ceil(log(FILTER_THRESHOLD_ANALOG)
            / log(max(max(alpha.x, alpha.y), EPS))), max_taps);

        vec2 numerator = vec2(0.0);
        vec2 denominator = vec2(0.0);
        for (int k = 0; k < int(taps); ++k) {
            vec2 h = (1.0 - alpha) * pow(alpha, vec2(float(k)));
            numerator += float(k) * h;
            denominator += h;
        }
        vec2 centroid_offset = numerator / vec2(max(denominator.x, EPS), max(denominator.y, EPS));
        kernel_gain = vec3(max(max(centroid_offset.x, centroid_offset.y), centroid_offset.y));
    }
}

#endif  // SYS_COMPONENT_FILTER_INC
