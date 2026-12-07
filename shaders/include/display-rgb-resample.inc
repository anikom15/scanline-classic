// Filename: display-rgb-resample.inc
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
#include "common.inc"
#include "dsp.inc"
#include "window.inc"
#include "zoh.inc"
#include "filter-taps.inc"
#include "contract.inc"
#include "timing-profiles.inc"
#include "timing-presentation.inc"
#include "raster-mapping.inc"

#ifndef DISPLAY_RGB_RESAMPLE_INC
#define DISPLAY_RGB_RESAMPLE_INC

struct KaiserFilter {
    float fc_norm;  // Normalized cutoff frequency (0..0.5)
    float taps;     // Number of filter taps (should be odd)
    float beta;     // Kaiser window beta parameter
    float gain;     // Precomputed gain factor for normalization
};

struct PolyphaseFilter {
    float Delta;  // Resampling ratio (output / input)
    float taps;
};

const int MAX_TAPS = DISPLAY_RGB_FILTER_MAX_TAPS;
const float KAISER_ATTEN_DB = 40.0;

void display_rgb_frame(int mode, vec4 original_size, vec4 source_size, vec4 output_size,
    uint frame_count, float field_odd, float working_fs, float output_fs, bool vga,
    float cutoff_mhz, float stopband_mhz, out KaiserFilter kfilt, out PolyphaseFilter pfilt,
    out float OutputFrameHeight, out float InputDataLength, out float OutputDataLength,
    out double InputFrameWidth, out double OutputFrameWidth, out float InputPackedWidth,
    out float InputTextureFits, out float BaseFrameWidthOut, out float DeskewSampleRatio,
    out float LineCarryClocksOut, out float ClockFactorOut, out vec4 vRasterPattern,
    out ivec2 vRasterExceptions)
{
    timing_profile_raster_descriptor(mode, original_size.y, frame_count,
        field_odd, vRasterPattern, vRasterExceptions);

    float BaseFrameWidth = contract_frame_width(mode);
    float InputFrameHeight = timing_profile_v_freq(mode, original_size.y, frame_count, field_odd, 59.94);
    float fs_original = contract_fs_original(mode);
    float LineCarryClocks = 0.0;
    float ClockFactor = timing_profile_clock_factor(mode, original_size.x);
    BaseFrameWidthOut = BaseFrameWidth;
    float WorkingSampleRate = contract_working_sample_rate(mode, working_fs);
    float OutputSampleRate = contract_output_sample_rate(mode, working_fs, output_fs);
    if (vga && output_fs <= 0.0)
        OutputSampleRate = fs_original;

    float fs_out = OutputSampleRate;

    OutputFrameHeight = InputFrameHeight;
    InputFrameWidth = contract_working_frame_width(mode, working_fs);
    OutputFrameWidth = contract_output_frame_width(mode, working_fs, output_fs);
    if (vga)
        OutputFrameWidth = contract_working_frame_width(mode, output_fs);
    InputDataLength = max(timing_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, InputFrameWidth,
        contract_data_length(InputFrameWidth, OutputFrameHeight)), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    InputTextureFits = contract_pixel_texture_fits(source_size.xy, InputDataLength, InputPackedWidth) &&
        timing_profile_presentation_fits(mode, original_size.y, frame_count,
            field_odd, OutputFrameWidth, BaseFrameWidth, OutputFrameHeight, output_size.xy) ? 1.0 : 0.0;
    OutputDataLength = max(timing_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, OutputFrameWidth,
        contract_data_length(OutputFrameWidth, OutputFrameHeight)), 1.0);

    DeskewSampleRatio = fs_out / max(fs_original, EPS);
    LineCarryClocksOut = LineCarryClocks;
    ClockFactorOut = ClockFactor;

    float Delta = float(OutputFrameWidth / max(InputFrameWidth, 1.0lf));

    pfilt.Delta = Delta;

    // Kaiser window design from cutoff and stopband
    float cutoff = cutoff_mhz * 1.0e6;
    float stopband = stopband_mhz * 1.0e6;

    // FIR cutoff is the user cutoff
    kfilt.fc_norm = cutoff / WorkingSampleRate;

    kfilt.beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
    kfilt.taps = display_kaiser_taps(
        cutoff, stopband, WorkingSampleRate, KAISER_ATTEN_DB, float(MAX_TAPS));
    kfilt.gain = kaiser_sinc_gain(kfilt.fc_norm, kfilt.taps, kfilt.beta);

    pfilt.taps = kfilt.taps;
}


vec4 display_rgb_sample(sampler2D source, vec2 source_size, vec2 pixel,
    KaiserFilter kfilt, PolyphaseFilter pfilt, float OutputFrameHeight, float InputDataLength,
    float OutputDataLength, double InputFrameWidth, double OutputFrameWidth, float InputPackedWidth,
    float InputTextureFits, float BaseFrameWidthOut, float DeskewSampleRatio,
    float LineCarryClocksOut, float ClockFactorOut, vec4 vRasterPattern,
    ivec2 vRasterExceptions, float filter_bypass, float deskew_bypass, float bw_mode)
{
    vec2 UV = pixel;
    float input_storage_width = InputPackedWidth;
    if (InputTextureFits < 0.5) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);

    vec2 line_range = raster_line_range(vRasterPattern, vRasterExceptions, output_y, OutputFrameWidth);
    vec2 clock_range = raster_line_range(vRasterPattern, vRasterExceptions, output_y, double(BaseFrameWidthOut));
    double line_width = double(clock_range.y) * OutputFrameWidth / double(BaseFrameWidthOut);
    if (double(output_x) >= ceil(line_width) || output_y >= OutputFrameHeight) {
        return vec4(0.0);
    }

    float Delta = pfilt.Delta;
    float invDelta = 1.0 / max(Delta, EPS);
    int n_taps = int(pfilt.taps);
    int center = (n_taps - 1) / 2;

    float row_shift_output = contract_row_carry_sample_offset(
        output_y_i, LineCarryClocksOut, ClockFactorOut, DeskewSampleRatio);
#ifdef OPTION_DEBUG
    row_shift_output = mix(row_shift_output, 0.0, deskew_bypass);
#endif
    {
        float sync_shift = contract_hsync_sample_offset(clock_range.x, BaseFrameWidthOut, OutputFrameWidth, line_range.x);
#ifdef OPTION_DEBUG
        sync_shift = mix(sync_shift, 0.0, deskew_bypass);
#endif
        row_shift_output += sync_shift;
    }

    double field_output_index = double(line_range.x) + double(output_x) + double(row_shift_output);
    if (field_output_index < 0.0 || field_output_index >= OutputDataLength) {
        return vec4(0.0);
    }

    double input_sample_pos = field_output_index * double(InputFrameWidth) / double(OutputFrameWidth);
    double input_pos_floor = floor(input_sample_pos);
    int input_index_int = int(input_pos_floor);
    float frac_offset = float(input_sample_pos - input_pos_floor);
    float input_data_limit = max(ceil(InputDataLength) - 1.0, 0.0);

    vec3 color = vec3(0.0);

#ifdef OPTION_DEBUG
    if (filter_bypass > 0.5) {
        float sample_index = clamp(float(floor(input_sample_pos + 0.5)), 0.0, input_data_limit);
        color = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;
    } else {
#endif  // OPTION_DEBUG

#ifdef OPTION_CRISPY
    float Tout = max(invDelta, EPS);
    float zoh_sum = 0.0;
    int zoh_taps = max(int(ceil(Tout)) + 1, 1);
    for (int k = 0; k < zoh_taps; ++k) {
        float coeff = zoh_area(float(k) - frac_offset, 1.0, Tout);
        float sample_index = clamp(float(input_index_int + k), 0.0, input_data_limit);
        vec3 rgb = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;

        color += coeff * rgb;
        zoh_sum += coeff;
    }
    color /= max(zoh_sum, EPS);
#else
    // Standard FIR convolution (Kaiser)
    for (int k = 0; k < n_taps; ++k) {
        int tap_offset = k - center;
        float w = kaiser(float(tap_offset), kfilt.taps, kfilt.beta);
        float coeff = sinc(float(tap_offset - frac_offset), kfilt.fc_norm) * w;
        float sample_index = clamp(float(input_index_int + tap_offset), 0.0, input_data_limit);
        vec3 rgb = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;

        color += coeff * rgb;
    }
    color /= kfilt.gain;
#endif  // OPTION_CRISPY

#ifdef OPTION_DEBUG
    }  // end filter bypass
#endif  // OPTION_DEBUG

    if (bw_mode < 0.5) {
        // RGB
    } else if (bw_mode < 1.5) {
        // R only
        color.gb = vec2(0.0);
    } else if (bw_mode < 2.5) {
        // G only
        color.rb = vec2(0.0);
    } else if (bw_mode < 3.5) {
        // B only
         color.rg = vec2(0.0);
    } else if (bw_mode < 4.5) {
        // R+G
        color.b = 0.0;
    } else if (bw_mode < 5.5) {
        // R+B
        color.g = 0.0;
    } else {
        // G+B
        color.r = 0.0;
    }

    return vec4(color, 1.0);
}

#endif  // DISPLAY_RGB_RESAMPLE_INC
