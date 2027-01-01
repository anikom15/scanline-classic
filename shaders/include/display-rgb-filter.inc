// Filename: display-rgb-filter.inc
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
#include "raster-mapping.inc"
#include "display-sampling.inc"
#include "display-ratio.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-sampling.inc"
#include "timing-raster.inc"
#include "timing-presentation-fast.inc"
#include "timing-presentation.inc"
#include "frameh-state.inc"
#include "sample-geometry.inc"
#include "display-raster-timing.inc"
#include "cfetch-timing.inc"
#include "cfetch-display-rgb-filter-setup.inc"

#include "diagnostic.inc"

#ifndef DISPLAY_RGB_FILTER_INC
#define DISPLAY_RGB_FILTER_INC

const int MAX_TAPS = DISPLAY_RGB_FILTER_MAX_TAPS;
const float KAISER_ATTEN_DB = 40.0;

// Computes the VGA output-to-input width ratio with a corrected quotient.
//
// Parameters:
//   - `output_width`: binary32 output width
//   - `input_width`: binary32 input width, clamped to at least one
//
// Returns: the binary32 filter-design ratio
float display_rgb_delta(float output_width, float input_width)
{
    float denominator = max(input_width, 1.0);
    precise float quotient = output_width / denominator;
    precise float residual = fma(-quotient, denominator, output_width);
    precise float correction = residual / denominator;
    return quotient + correction;
}

// Designs the Kaiser filter for one display output.
//
// Parameters:
//   - `working_sample_rate`: working sample rate in hertz
//   - `native_pixel_rate`: native pixel rate in hertz; positive selects `nominal_delta`
//   - `input_width`, `output_width`: widths used when the VGA or width-derived Delta applies
//   - `vga`: true for the adjusted-width VGA path
//   - `cutoff_mhz`, `stopband_mhz`: filter cutoff and stopband in megahertz
//   - `normalize`: true to compute the DC gain of the taps
//   - `nominal_delta`: output-to-working rate ratio from the nominal rates, used when `vga` is
//     false and `native_pixel_rate` is positive; ignored otherwise
//
// Returns: the Kaiser filter design, with `Delta` set as described
KaiserFilter display_rgb_filter_design(float working_sample_rate, float native_pixel_rate,
    float input_width, float output_width, bool vga, float cutoff_mhz, float stopband_mhz,
    bool normalize, float nominal_delta)
{
    KaiserFilter kfilt;
    kfilt.Delta = !vga && native_pixel_rate > 0.0
        ? nominal_delta : display_rgb_delta(output_width, input_width);
    float cutoff = cutoff_mhz * 1.0e6;
    float stopband = stopband_mhz * 1.0e6;
    kfilt.fc_norm = cutoff / max(working_sample_rate, EPS);
    kfilt.beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
    kfilt.taps = display_kaiser_taps(
        cutoff, stopband, max(working_sample_rate, EPS), KAISER_ATTEN_DB, float(MAX_TAPS));
    kfilt.gain = normalize ? kaiser_sinc_gain(kfilt.fc_norm, kfilt.taps, kfilt.beta) : 0.0;
    return kfilt;
}

bool display_rgb_filter_design_from_timing(sampler2D timing_texture, vec2 timing_size,
    float cutoff_mhz, float stopband_mhz, bool vga, float vga_output_fs,
    bool normalize, out KaiserFilter kfilt)
{
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return false;
    vec4 header = texelFetch(timing_texture, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(timing_texture, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout))
        return false;

    vec4 sample_geometry = cfetch_timing_sample_geometry(timing_texture);
    vec4 working_geometry = cfetch_timing_working_geometry(timing_texture);
    vec4 yc_signal = cfetch_timing_yc_signal(timing_texture);

    vec2 output_geometry = sample_geometry.yz;
    if (vga) {
        vec4 vga_input = vec4(sample_geometry.x, working_geometry.z,
            sample_geometry.y, sample_geometry.z);
        output_geometry = sample_geometry_from_values(
            yc_signal.y, header.z, vga_input, vga_output_fs);
        if (!(output_geometry.x > 0.0)
            || isinf(output_geometry.x) || isnan(output_geometry.x))
            return false;
        kfilt = display_rgb_filter_design(yc_signal.y, yc_signal.y,
            header.z, output_geometry.x, vga, cutoff_mhz, stopband_mhz, normalize, 0.0);
        return !(isnan(kfilt.fc_norm) || isinf(kfilt.fc_norm)
            || isnan(kfilt.taps) || isinf(kfilt.taps)
            || isnan(kfilt.beta) || isinf(kfilt.beta)
            || isnan(kfilt.gain) || isinf(kfilt.gain)
            || isnan(kfilt.Delta) || isinf(kfilt.Delta));
    }
    if (!(output_geometry.x > 0.0)
        || isinf(output_geometry.x) || isnan(output_geometry.x))
        return false;

    int ratio_num;
    int ratio_den;
    if (!display_ratio_from_rates(working_geometry.z, sample_geometry.z, ratio_num, ratio_den))
        return false;
    kfilt = display_rgb_filter_design(working_geometry.z, yc_signal.y,
        sample_geometry.x, output_geometry.x, vga, cutoff_mhz, stopband_mhz, normalize,
        float(ratio_den) / float(ratio_num));
    return !(isnan(kfilt.fc_norm) || isinf(kfilt.fc_norm)
        || isnan(kfilt.taps) || isinf(kfilt.taps)
        || isnan(kfilt.beta) || isinf(kfilt.beta)
        || isnan(kfilt.gain) || isinf(kfilt.gain)
        || isnan(kfilt.Delta) || isinf(kfilt.Delta));
}

// Derives the legacy frame state from the mode and frame inputs, and designs its filter.
//
// Parameters:
//   - `mode`: timing mode
//   - `original_size`, `source_size`, `output_size`: source and output sizes
//   - `frame_count`, `field_odd`: frame counter and field parity
//   - `working_fs`, `output_fs`: working and output sample rates in megahertz
//   - `vga`: true for the adjusted-width VGA path
//   - `cutoff_mhz`, `stopband_mhz`: filter cutoff and stopband in megahertz
//   - `kfilt`: receives the Kaiser filter design
//   - remaining `out` values: receive the frame state used by `display_rgb_sample`
//   - `SampleRatioOut`: receives the working-to-output ratio as integers, or 0 0 when the
//     rates give no allowed ratio
void display_rgb_frame(int mode, vec4 original_size, vec4 source_size, vec4 output_size,
    uint frame_count, float field_odd, float working_fs, float output_fs, bool vga,
    float cutoff_mhz, float stopband_mhz, out KaiserFilter kfilt,
    out float OutputFrameHeight, out float InputDataLength, out float OutputDataLength,
    out float InputFrameWidth, out float OutputFrameWidth, out float InputPackedWidth,
    out float InputTextureFits, out float BaseFrameWidthOut, out float DeskewSampleRatio,
    out float LineCarryClocksOut, out float ClockFactorOut, out vec4 vRasterPattern,
    out ivec2 vRasterException, out ivec2 SampleRatioOut)
{
    timing_profile_raster_descriptor(mode, original_size.y, frame_count,
        field_odd, vRasterPattern, vRasterException);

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
    InputFrameWidth = contract_working_frame_width_f32(mode, working_fs);
    OutputFrameWidth = contract_output_frame_width_f32(mode, working_fs, output_fs);
    if (vga)
        OutputFrameWidth = contract_working_frame_width_f32(mode, output_fs);
    InputDataLength = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, InputFrameWidth), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    InputTextureFits = contract_pixel_texture_fits(source_size.xy, InputDataLength, InputPackedWidth) &&
        timing_profile_presentation_fits_maximum(OutputFrameWidth, BaseFrameWidth,
            OutputFrameHeight, output_size.xy,
            raster_max_line_clocks(OutputFrameHeight, BaseFrameWidth, vRasterPattern, vRasterException))
        ? 1.0 : 0.0;
    OutputDataLength = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, OutputFrameWidth), 1.0);

    DeskewSampleRatio = fs_out / max(fs_original, EPS);
    LineCarryClocksOut = LineCarryClocks;
    ClockFactorOut = ClockFactor;

    int ratio_num;
    int ratio_den;
    bool ratio_ok = display_ratio_from_rates(WorkingSampleRate, fs_out, ratio_num, ratio_den);
    SampleRatioOut = ratio_ok ? ivec2(ratio_num, ratio_den) : ivec2(0);
    float nominal_delta = ratio_ok
        ? float(ratio_den) / float(ratio_num) : display_rgb_delta(OutputFrameWidth, InputFrameWidth);
    kfilt = display_rgb_filter_design(WorkingSampleRate, fs_original,
        InputFrameWidth, OutputFrameWidth, vga, cutoff_mhz, stopband_mhz, true, nominal_delta);
}

// Derives the frame state from the Timing texture records, and the RGB filter design inputs.
//
// Parameters:
//   - `timing`: decoded frame state from the Timing texture
//   - `source_size`, `output_size`: source texture and output sizes
//   - `sample_geometry`, `working_geometry`, `yc_signal`: Timing records 8, 9 and 7
//   - `output_fs`: VGA output rate in megahertz; zero uses the native rate
//   - `vga`: true for the adjusted-width VGA path
//   - `kfilt`: the filter design, used only to pass its values through
//   - remaining `out` values: receive the frame state used by `display_rgb_sample`
//   - `SampleRatioOut`: receives the working-to-output ratio as integers, or 0 0 when the
//     rates give no allowed ratio
void display_rgb_frame_from_timing(FrameHState timing, vec4 source_size,
    vec4 output_size, vec4 sample_geometry, vec4 working_geometry, vec4 yc_signal,
    float output_fs, bool vga, KaiserFilter kfilt,
    out float OutputFrameHeight, out float InputDataLength,
    out float OutputDataLength, out float InputFrameWidth, out float OutputFrameWidth,
    out float InputPackedWidth, out float InputTextureFits, out float BaseFrameWidthOut,
    out float DeskewSampleRatio, out float LineCarryClocksOut, out float ClockFactorOut,
    out vec4 vRasterPattern, out ivec2 vRasterException, out ivec2 SampleRatioOut)
{
    vRasterPattern = timing.pattern;
    vRasterException = timing.exception;

    float line_count = timing.height;
    float base_frame_width = timing.width;
    float native_pixel_rate = yc_signal.y;
    float output_sample_rate = sample_geometry.z;
    if (vga && output_fs <= 0.0)
        output_sample_rate = native_pixel_rate;

    OutputFrameHeight = line_count;
    InputFrameWidth = vga ? timing.width : sample_geometry.x;
    OutputFrameWidth = vga ? sample_geometry.y : sample_geometry.y;
    InputDataLength = vga ? timing.data_length : working_geometry.x;
    InputPackedWidth = vga ? timing.packed_width : working_geometry.y;
    OutputDataLength = display_raster_output_length(
        line_count, base_frame_width, OutputFrameWidth, vRasterPattern, vRasterException);
    if (OutputDataLength < 1.0)
        OutputDataLength = 1.0;

    InputTextureFits = contract_pixel_texture_fits(source_size.xy,
        InputDataLength, InputPackedWidth)
        && timing_profile_presentation_fits_maximum(
            OutputFrameWidth, base_frame_width, OutputFrameHeight,
            output_size.xy,
            raster_max_line_clocks(OutputFrameHeight, base_frame_width,
                vRasterPattern, vRasterException))
        ? 1.0 : 0.0;
    BaseFrameWidthOut = base_frame_width;
    DeskewSampleRatio = output_sample_rate / max(native_pixel_rate, EPS);
    LineCarryClocksOut = 0.0;
    ClockFactorOut = timing.factor;
    int ratio_num;
    int ratio_den;
    SampleRatioOut = display_ratio_from_rates(working_geometry.z, output_sample_rate, ratio_num, ratio_den)
        ? ivec2(ratio_num, ratio_den) : ivec2(0);
}

// Renders one output pixel of the RGB filter from the resolved frame state.
//
// Parameters:
//   - `source`, `window_setup`, `cached_window`: filter input, and the cached window weights
//     when `cached_window` is true
//   - `source_size`: source texture size in samples
//   - `pixel`: output pixel coordinate
//   - `kfilt`: the Kaiser filter design
//   - remaining frame values: as returned by `display_rgb_frame` or `display_rgb_frame_from_timing`
//   - `sample_ratio`: working-to-output ratio as integers, from the same frame call; 0 0 when
//     the rates give no allowed ratio, which renders the diagnostic on the non-VGA path
//   - `vga`: true for the adjusted-width VGA sampling
//   - `filter_bypass`, `deskew_bypass`: debug bypass switches, used only with OPTION_DEBUG
//
// Returns: the filtered RGB sample, or zero outside the field, or the diagnostic colour
vec4 display_rgb_sample(
    sampler2D source, sampler2D window_setup, bool cached_window, vec2 source_size, vec2 pixel,
    KaiserFilter kfilt, float OutputFrameHeight, float InputDataLength,
    float OutputDataLength, float InputFrameWidth, float OutputFrameWidth, float InputPackedWidth,
    float InputTextureFits, float BaseFrameWidthOut, float DeskewSampleRatio,
    float LineCarryClocksOut, float ClockFactorOut, vec4 vRasterPattern,
    ivec2 vRasterException, ivec2 sample_ratio, bool vga, float filter_bypass, float deskew_bypass
)
{
    vec2 UV = pixel;
    float input_storage_width = InputPackedWidth;
    if (InputTextureFits < 0.5) {
        return diagnostic_rgb(1.0);
    }
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);
    if (output_y >= OutputFrameHeight)
        return vec4(0.0);

    vec2 line_range;
    if (vga)
        line_range = raster_uniform_split_line_range(OutputFrameWidth, output_y);
    else if (!raster_working_line_range(
            OutputFrameWidth, vRasterPattern, vRasterException, output_y, line_range))
        return diagnostic_rgb(1.0);
    vec2 clock_range = raster_pixel_line_range(
        BaseFrameWidthOut, vRasterPattern, vRasterException, output_y);
    float line_width;
    if (!raster_scaled_line_width(clock_range.y, OutputFrameWidth, BaseFrameWidthOut, line_width))
        return diagnostic_rgb(1.0);
    if (output_x >= line_width) {
        return vec4(0.0);
    }

    float Delta = kfilt.Delta;
    float invDelta = 1.0 / max(Delta, EPS);
    int n_taps = int(kfilt.taps);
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

    DisplaySamplePosition input_position;
    bool in_field;
    if (vga && !(InputFrameWidth == OutputFrameWidth && row_shift_output == 0.0)) {
        if (!display_vga_sample_position(
            line_range.x, output_x, row_shift_output,
            OutputDataLength, InputFrameWidth, OutputFrameWidth, in_field, input_position))
            return diagnostic_rgb(1.0);
    } else if (vga) {
        if (!display_fixed_sample_position(line_range.x, output_x, row_shift_output,
                OutputDataLength, InputFrameWidth, OutputFrameWidth, in_field, input_position))
            return diagnostic_rgb(1.0);
    } else {
        // The ratio comes from the nominal rates, so it is exact for 4/3 and 3/2 as well as 2.
        if (!display_ratio_sample_position(line_range.x, output_x, row_shift_output,
                OutputDataLength, sample_ratio.x, sample_ratio.y, in_field, input_position))
            return diagnostic_rgb(1.0);
    }
    if (!in_field)
        return vec4(0.0);
    int input_index_int = input_position.floor_index;
    float frac_offset = input_position.fraction;
    float input_data_limit = max(ceil(InputDataLength) - 1.0, 0.0);

    vec3 color = vec3(0.0);

#ifdef OPTION_DEBUG
    if (filter_bypass > 0.5) {
        float sample_index = clamp(input_position.nearest_index, 0.0, input_data_limit);
        color = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;
    } else {
#endif  // OPTION_DEBUG

    // Standard FIR convolution (Kaiser)
    for (int k = 0; k < n_taps; ++k) {
        int tap_offset = k - center;
        float w = cached_window ? cfetch_display_rgb_filter_setup_tap(window_setup, k)
            : kaiser(float(tap_offset), kfilt.taps, kfilt.beta);
        float coeff = sinc(float(tap_offset - frac_offset), kfilt.fc_norm) * w;
        float sample_index = clamp(float(input_index_int + tap_offset), 0.0, input_data_limit);
        vec3 rgb = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;

        color += coeff * rgb;
    }
    color /= kfilt.gain;

#ifdef OPTION_DEBUG
    }  // end filter bypass
#endif  // OPTION_DEBUG

    return vec4(color, 1.0);
}

#endif  // DISPLAY_RGB_FILTER_INC
