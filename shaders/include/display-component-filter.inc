// Filename: display-component-filter.inc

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
#include "color.inc"
#include "decibel.inc"
#include "dsp.inc"
#include "window.inc"
#include "zoh.inc"
#include "filter-taps.inc"
#include "contract.inc"
#include "region-select.inc"
#include "timing-profiles.inc"
#include "raster-mapping.inc"

#ifndef DISPLAY_COMPONENT_FILTER_INC
#define DISPLAY_COMPONENT_FILTER_INC

struct KaiserFilter {
    float fc_norm;
    float taps;
    float beta;
    float gain;
};

struct PolyphaseFilter {
    float Delta;
};

const int MAX_TAPS = DISPLAY_COMPONENT_FILTER_MAX_TAPS;
const float KAISER_ATTEN_DB = 40.0;

// cutoff_mhz/stopband_mhz are in MHz and fs_out is in samples/second. Returns
// normalized cutoff (cycles/sample, capped below Nyquist), beta, odd tap count,
// and an EPS-floored DC gain. A too-narrow transition is widened by the shared
// minimum-transition rule; cutoff is not raised to match that widened stopband.
KaiserFilter design_kaiser_filter(float cutoff_mhz, float stopband_mhz, float fs_out)
{
    KaiserFilter filt;

    float cutoff = cutoff_mhz * 1.0e6;
    float stopband = stopband_mhz * 1.0e6;
    filt.fc_norm = min(cutoff / max(fs_out, EPS), 0.5 - EPS);
    filt.beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
    filt.taps = display_kaiser_taps(
        cutoff, stopband, max(fs_out, EPS), KAISER_ATTEN_DB, float(MAX_TAPS));
    filt.gain = max(kaiser_sinc_gain(filt.fc_norm, filt.taps, filt.beta), EPS);

    return filt;
}

vec3 display_component_to_ybr(vec3 value, vec3 weights, bool ypbpr)
{
    if (!ypbpr)
        return value;
    float pb_scale = 0.5 / (1.0 - weights.b);
    float pr_scale = 0.5 / (1.0 - weights.r);
    return vec3(value.r, value.g / pb_scale, value.b / pr_scale);
}

vec3 display_ypbpr_luma_weights(float input_mode)
{
    if (input_mode == 0.0)
        return vec3(0.299, 0.587, 0.114);
    if (input_mode == 1.0)
        return vec3(0.212, 0.701, 0.087);
    if (input_mode == 2.0)
        return vec3(0.2126, 0.7152, 0.0722);
    float invalid = uintBitsToFloat(0x7fc00000u);
    return vec3(invalid);
}

vec3 display_component_output(vec3 component, vec3 weights, float monochrome)
{
    if (monochrome >= 1.5)
        return YIQ_TO_RGB * vec3(component.r, 0.33 * component.r, 0.0);
    if (monochrome >= 0.5)
        return vec3(component.r);
    return luma_chroma_to_rgb(component, weights);
}

void display_component_frame(
    int mode, vec4 original_size, vec4 source_size, vec4 output_size,
    uint frame_count, float field_odd, float original_fps, float region_525, float region_625,
    float cutoff_y, float stopband_y, float cutoff_c, float stopband_c,
    float gain_y, float gain_c, float bias_y, float bias_c, bool svideo,
    out KaiserFilter yfilt, out KaiserFilter cfilt, out PolyphaseFilter pfilt,
    out float OutputFrameHeight, out float InputDataLength, out float OutputDataLength,
    out double InputFrameWidth, out double OutputFrameWidth, out vec3 componentGain,
    out vec3 componentBias, out float DeskewSampleRatio, out float LineCarryClocksOut,
    out float ClockFactorOut, out float InputPackedWidth, out float InputTextureFits,
    out float BaseFrameWidthOut, out vec4 vRasterPattern, out ivec2 vRasterExceptions)
{
    timing_profile_raster_descriptor(mode, original_size.y, frame_count,
        field_odd, vRasterPattern, vRasterExceptions);

    float fs_original = contract_fs_original(mode);
    float LineCarryClocks = 0.0;
    float ClockFactor = timing_profile_clock_factor(mode, original_size.x);
    BaseFrameWidthOut = contract_frame_width(mode);

    OutputFrameHeight = timing_profile_v_freq(mode, original_size.y, frame_count, field_odd, 59.94);

    InputFrameWidth = contract_working_frame_width(mode, (DSP_SD_WORKING_FS / 1.0e6));
    OutputFrameWidth = contract_output_frame_width(mode, (DSP_SD_WORKING_FS / 1.0e6), (DSP_SD_OUTPUT_FS / 1.0e6));

    InputDataLength = max(timing_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, InputFrameWidth,
        contract_data_length(InputFrameWidth, OutputFrameHeight)), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    InputTextureFits = contract_pixel_texture_fits(source_size.xy, InputDataLength, InputPackedWidth) &&
        timing_profile_presentation_fits(mode, original_size.y, frame_count,
            field_odd, OutputFrameWidth, BaseFrameWidthOut, OutputFrameHeight, output_size.xy) ? 1.0 : 0.0;
    OutputDataLength = max(timing_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, OutputFrameWidth,
        contract_data_length(OutputFrameWidth, OutputFrameHeight)), 1.0);
    pfilt.Delta = float(OutputFrameWidth / max(InputFrameWidth, 1.0lf));

    float OutputSampleRate = contract_output_sample_rate(mode, (DSP_SD_WORKING_FS / 1.0e6), (DSP_SD_OUTPUT_FS / 1.0e6));

    DeskewSampleRatio = OutputSampleRate / max(fs_original, EPS);
    LineCarryClocksOut = LineCarryClocks;
    ClockFactorOut = ClockFactor;

    float WorkingSampleRate = contract_working_sample_rate(mode, (DSP_SD_WORKING_FS / 1.0e6));
    yfilt = design_kaiser_filter(cutoff_y, stopband_y, WorkingSampleRate);
    cfilt = design_kaiser_filter(cutoff_c, stopband_c, WorkingSampleRate);

    componentGain = vec3(
        db_to_linear(gain_y),
        db_to_linear(gain_c),
        db_to_linear(gain_c));
    if (svideo) {
        float system_carrier = contract_subcarrier_freq_hz(mode);
        componentGain.gb *= mode < 0 ? uintBitsToFloat(0x7fc00000u)
            : region_color_lock(system_carrier, original_fps,
                region_525, region_625);
    }
    componentBias = vec3(
        bias_y * 10e-3,
        bias_c * 10e-3,
        bias_c * 10e-3);
}

vec4 display_component_sample(
    sampler2D source, vec2 source_size, vec2 pixel, KaiserFilter yfilt,
    KaiserFilter cfilt, PolyphaseFilter pfilt, float OutputFrameHeight,
    float InputDataLength, float OutputDataLength, double InputFrameWidth,
    double OutputFrameWidth, vec3 componentGain, vec3 componentBias,
    float DeskewSampleRatio, float LineCarryClocksOut, float ClockFactorOut,
    float InputPackedWidth, float InputTextureFits, float BaseFrameWidthOut,
    vec4 vRasterPattern, ivec2 vRasterExceptions, vec3 weights, bool ypbpr,
    bool svideo, float bw_mode, float monochrome, float component_bypass, float filter_bypass,
    float deskew_bypass)
{
    vec2 UV = pixel;
    float input_storage_width = InputPackedWidth;
    if (InputTextureFits < 0.5) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }
    if (svideo && (isnan(componentGain.g) || isinf(componentGain.g))) {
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

    float Delta = pfilt.Delta;
    float invDelta = 1.0 / max(Delta, EPS);
    double input_sample_pos = field_output_index * double(InputFrameWidth) / double(OutputFrameWidth);
    double input_pos_floor = floor(input_sample_pos);
    int input_index_int = int(input_pos_floor);
    float frac_offset = float(input_sample_pos - input_pos_floor);
    float input_data_limit = max(ceil(InputDataLength) - 1.0, 0.0);
    float nearest_sample_index = clamp(float(floor(input_sample_pos + 0.5)), 0.0, input_data_limit);
    vec4 center_sample = fetch_input_sample(source, source_size, nearest_sample_index, input_storage_width, input_data_limit);

#ifdef OPTION_DEBUG
    if (component_bypass > 0.5) {
        return center_sample;
    }

    if (filter_bypass > 0.5) {
        if (isnan(weights.r)) {
            return vec4(1.0, 0.0, 1.0, 1.0);
        }
        vec3 component = componentGain * (display_component_to_ybr(center_sample.rgb, weights, ypbpr) + componentBias);
        vec3 color = display_component_output(component, weights, monochrome);

        return vec4(color, 1.0);
    }
#endif  // OPTION_DEBUG

    if (isnan(weights.r)) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }

    vec3 filtered_component;
#ifdef OPTION_CRISPY
    float Tout = max(invDelta, EPS);
    float zoh_sum = 0.0;
    filtered_component = vec3(0.0);
    int zoh_taps = max(int(ceil(Tout)) + 1, 1);
    for (int k = 0; k < zoh_taps; ++k) {
        float coeff = zoh_area(float(k) - frac_offset, 1.0, Tout);
        float sample_index = clamp(float(input_index_int + k), 0.0, input_data_limit);
        vec3 sample_value = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;
        filtered_component += coeff * display_component_to_ybr(sample_value, weights, ypbpr);
        zoh_sum += coeff;
    }
    filtered_component /= max(zoh_sum, EPS);
#else
    float y_out = 0.0;
    int n_taps_y = int(yfilt.taps);
    int center_y = (n_taps_y - 1) / 2;
    for (int k = 0; k < n_taps_y; ++k) {
        int tap_offset = k - center_y;
        float w = kaiser(float(tap_offset), yfilt.taps, yfilt.beta);
        float coeff = sinc(float(tap_offset) - frac_offset, yfilt.fc_norm) * w;
        float sample_index = clamp(float(input_index_int + tap_offset), 0.0, input_data_limit);
        y_out += coeff * fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).r;
    }
    y_out /= yfilt.gain;

    vec2 c_out = vec2(0.0);
    int n_taps_c = int(cfilt.taps);
    int center_c = (n_taps_c - 1) / 2;
    for (int k = 0; k < n_taps_c; ++k) {
        int tap_offset = k - center_c;
        float w = kaiser(float(tap_offset), cfilt.taps, cfilt.beta);
        float coeff = sinc(float(tap_offset) - frac_offset, cfilt.fc_norm) * w;
        float sample_index = clamp(float(input_index_int + tap_offset), 0.0, input_data_limit);
        vec3 sample_value = fetch_input_sample(source, source_size, sample_index, input_storage_width, input_data_limit).rgb;
        c_out += coeff * display_component_to_ybr(sample_value, weights, ypbpr).gb;
    }
    c_out /= cfilt.gain;

    filtered_component = vec3(y_out, c_out);
#endif  // OPTION_CRISPY

    vec3 component = componentGain * (filtered_component + componentBias);

    if (bw_mode < 0.5) {
        // component (full color)
    } else if (bw_mode < 1.5) {
        // Y only
        component.gb = vec2(0.0);
    } else if (bw_mode < 2.5) {
        // B-Y only
        component.rb = vec2(0.0);
    } else if (bw_mode < 3.5) {
        // R-Y only
        component.rg = vec2(0.0);
    } else if (bw_mode < 4.5) {
        // Y + B-Y
        component.b = 0.0;
    } else if (bw_mode < 5.5) {
        // Y + R-Y
        component.g = 0.0;
    } else {
        // B-Y + R-Y
        component.r = 0.0;
    }

    vec3 color = display_component_output(component, weights, monochrome);

    return vec4(color, 1.0);
}

#endif  // DISPLAY_COMPONENT_FILTER_INC
