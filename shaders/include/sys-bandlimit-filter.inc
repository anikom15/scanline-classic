// Filename: sys-bandlimit-filter.inc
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
#include "decibel.inc"
#include "gaussian.inc"
#include "lowpass.inc"
#include "filter-taps.inc"
#include "dsp.inc"
#include "fp32x-sampling.inc"

#include "diagnostic.inc"

#ifndef SYS_BANDLIMIT_FILTER_INC
#define SYS_BANDLIMIT_FILTER_INC

void sys_bandlimit_design(float pixel_clock, float fs_out, float attenuation,
    float compensate_sinc, float filter_type, out GaussianFilter gfilt)
{
    float cutoff_freq = 0.5 * min(pixel_clock, fs_out);
    float zoh_ratio = clamp(cutoff_freq / max(pixel_clock, EPS), 0.0, 0.5);
    float zoh_mag = (zoh_ratio < EPS) ? 1.0 : abs(sin(PI * zoh_ratio) / (PI * zoh_ratio));
    float cutoff_atten = attenuation + linear_to_db(zoh_mag) * compensate_sinc;
    float max_taps = float(SYS_BANDLIMIT_MAX_TAPS);

    if (filter_type < 0.5) {
        float sigma_seconds = gaussian_sigma(cutoff_freq, cutoff_atten);
        float t_limit_seconds = gaussian_decay_time(sigma_seconds, FILTER_THRESHOLD_ANALOG);
        gfilt.sigma = sigma_seconds * pixel_clock;
        gfilt.t_limit = t_limit_seconds * pixel_clock;
        gfilt.taps = min(2.0 * ceil(gfilt.t_limit) + 1.0, max_taps);
        gfilt.gain = gaussian_lowpass_gain(gfilt.sigma, gfilt.taps);
    } else {
        float butterworth_cutoff_freq;
        if (cutoff_atten <= 3.0) {
            butterworth_cutoff_freq = cutoff_freq;
        } else {
            float sigma_seconds = gaussian_sigma(cutoff_freq, cutoff_atten);
            butterworth_cutoff_freq = butterworth_matched_cutoff(cutoff_freq, cutoff_atten, sigma_seconds, 0.0);
        }
        float K = tan(PI * butterworth_cutoff_freq / pixel_clock);
        float alpha = butterworth_alpha_from_prewarp(K);
        gfilt.sigma = alpha;
        gfilt.taps = min(ceil(log(FILTER_THRESHOLD_ANALOG) / log(max(alpha, EPS))), max_taps);
        float num = 0.0;
        float denom = 0.0;
        for (int k = 0; k < int(gfilt.taps); ++k) {
            float h = (1.0 - alpha) * pow(alpha, float(k));
            num += float(k) * h;
            denom += h;
        }
        gfilt.t_limit = num / max(denom, EPS);
        gfilt.gain = 0.0;
    }
}

vec4 sys_bandlimit_output(vec4 sample_value, bool cv)
{
    return cv ? vec4(sample_value.r, 0.0, 0.0, 1.0) : sample_value;
}

// Maps an output sample to the input sample domain.
//
// Parameters:
//   - `field_output_index`: binary32 output-domain sample index
//   - `input_frame_width`, `output_frame_width`: input and output line widths
//   - `index`, `fraction`, `nearest`: tap origin, fractional offset and nearest index
//
// Returns: true for a supported mapping; false for unsupported unequal-width inputs
bool sys_bandlimit_sample_position(float field_output_index, float input_frame_width,
    float output_frame_width, out int index, out float fraction, out float nearest)
{
    if (input_frame_width == output_frame_width && input_frame_width > 0.0
        && !isinf(input_frame_width) && field_output_index >= 0.0
        && field_output_index < 2147483648.0 && field_output_index == floor(field_output_index)) {
        index = int(field_output_index);
        fraction = 0.0;
        nearest = field_output_index;
        return true;
    }
    if (!(field_output_index >= 0.0 && field_output_index < 1048576.0))
        return false;
    FP32X_SamplePosition mapped;
    if (!fp32x_sample_position(field_output_index, 0.0, input_frame_width,
        output_frame_width, mapped))
        return false;
    index = mapped.floor_index;
    fraction = mapped.fraction;
    nearest = mapped.nearest_index;
    return true;
}

// A failed band-limit stage; `cv` selects the composite signal.
vec4 sys_bandlimit_diagnostic(float alpha, bool cv)
{
    return cv ? diagnostic_luma(alpha) : diagnostic_rgb(alpha);
}

vec4 sys_bandlimit_sample(sampler2D source, vec2 source_size, vec2 pixel,
    float input_width, float output_width, float input_length, float output_length,
    float input_frame_width, float output_frame_width, float texture_fits,
    GaussianFilter gfilt, float filter_type, bool cv, bool bypass)
{
    if (texture_fits < 0.5)
        return sys_bandlimit_diagnostic(diagnostic_input_alpha(source, pixel), cv);
    float output_x = floor(pixel.x);
    float output_y = floor(pixel.y);
    if (output_x >= output_width)
        return vec4(0.0);
    float field_output_index = output_y * output_width + output_x;
    if (field_output_index >= output_length)
        return vec4(0.0);

    int n_taps = int(gfilt.taps);
    int center = (n_taps - 1) / 2;
    int input_index_int;
    float frac_offset;
    float nearest_sample_index;
    if (!sys_bandlimit_sample_position(field_output_index, input_frame_width, output_frame_width,
            input_index_int, frac_offset, nearest_sample_index))
        return sys_bandlimit_diagnostic(diagnostic_input_alpha(source, pixel), cv);
    float input_data_limit = max(ceil(input_length) - 1.0, 0.0);

    if (bypass) {
        float sample_index = clamp(nearest_sample_index, 0.0, input_data_limit);
        return sys_bandlimit_output(fetch_input_sample(source, source_size, sample_index,
            input_width, input_data_limit), cv);
    }

    vec4 color = vec4(0.0);
    if (filter_type < 0.5) {
        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = k - center;
            float dt = float(tap_offset) - frac_offset;
            float coeff = gaussian(dt, gfilt.sigma);
            float sample_index = clamp(float(input_index_int + tap_offset), 0.0, input_data_limit);
            color += coeff * fetch_input_sample(source, source_size, sample_index, input_width, input_data_limit);
        }
        color /= gfilt.gain;
    } else {
        float gain = 0.0;
        int centroid_offset = int(gfilt.t_limit + 0.5);
        float alpha = gfilt.sigma;
        input_index_int -= centroid_offset - (n_taps - 1) / 2;
        for (int k = 0; k < n_taps; ++k) {
            int tap_offset = n_taps - 1 - k;
            float dt = float(tap_offset) + frac_offset;
            float coeff = (1.0 - alpha) * pow(alpha, dt);
            float sample_index = clamp(float(input_index_int - tap_offset), 0.0, input_data_limit);
            color += coeff * fetch_input_sample(source, source_size, sample_index, input_width, input_data_limit);
            gain += coeff;
        }
        color /= max(gain, EPS);
    }
    return sys_bandlimit_output(color, cv);
}

#endif  // SYS_BANDLIMIT_FILTER_INC
