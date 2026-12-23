// Filename: display-ybr-filter.inc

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
// YBR filter functions

#include "common.inc"
#include "color.inc"
#include "decibel.inc"
#include "dsp.inc"
#include "window.inc"
#include "zoh.inc"
#include "filter-taps.inc"
#include "contract-storage.inc"
#include "raster-mapping.inc"
#include "p64-raster.inc"
#include "p64-sampling.inc"

#ifndef DISPLAY_YBR_FILTER_INC
#define DISPLAY_YBR_FILTER_INC

const int MAX_TAPS = DISPLAY_YBR_FILTER_MAX_TAPS;
const float KAISER_ATTEN_DB = 40.0;

// cutoff_mhz/stopband_mhz are in MHz and fs_out is in samples/second. Returns
// normalized cutoff (cycles/sample, capped below Nyquist), beta, odd tap count,
// an EPS-floored DC gain, and the input-to-output sample ratio. A too-narrow
// transition is widened by the shared minimum-transition rule; cutoff is not
// raised to match that widened stopband.
KaiserFilter design_kaiser_filter(float cutoff_mhz, float stopband_mhz, float fs_out, float delta)
{
    KaiserFilter filt;

    float cutoff = cutoff_mhz * 1.0e6;
    float stopband = stopband_mhz * 1.0e6;
    filt.fc_norm = min(cutoff / max(fs_out, EPS), 0.5 - EPS);
    filt.beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
    filt.taps = display_kaiser_taps(
        cutoff, stopband, max(fs_out, EPS), KAISER_ATTEN_DB, float(MAX_TAPS));
    filt.gain = max(kaiser_sinc_gain(filt.fc_norm, filt.taps, filt.beta), EPS);
    filt.Delta = delta;

    return filt;
}

// The supported input encodings are YPbPr when selected, otherwise unscaled YBR.
vec3 display_ycc_to_ybr(vec3 value, vec3 weights, bool ypbpr)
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
        return RGB_TO_Y_601;
    if (input_mode == 1.0)
        return RGB_TO_Y_HV;
    if (input_mode == 2.0)
        return RGB_TO_Y_709;
    float invalid = uintBitsToFloat(0x7fc00000u);
    return vec3(invalid);
}

vec3 display_ybr_output(vec3 ybr, vec3 weights, float monochrome)
{
    if (monochrome >= 1.5)
        return YIQ_TO_RGB * vec3(ybr.r, 0.33 * ybr.r, 0.0);
    if (monochrome >= 0.5)
        return vec3(ybr.r);
    return luma_chroma_to_rgb(ybr, weights);
}

vec4 display_ycc_sample(
    sampler2D source, vec2 source_size, vec2 pixel,
    KaiserFilter yfilt, KaiserFilter cfilt, float OutputFrameHeight,
    float InputDataLength, float OutputDataLength, double InputFrameWidth,
    double OutputFrameWidth, vec3 ybrGain, vec3 ybrBias,
    float DeskewSampleRatio, float LineCarryClocksOut, float ClockFactorOut,
    float InputPackedWidth, float InputTextureFits, float BaseFrameWidthOut,
    vec4 vRasterPattern, ivec2 vRasterExceptions, vec3 weights, bool ypbpr,
    bool svideo, float monochrome, float ycc_bypass, float filter_bypass,
    float deskew_bypass
)
{
    vec2 UV = pixel;
    float input_storage_width = InputPackedWidth;
    if (InputTextureFits < 0.5) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }
    if (svideo && (isnan(ybrGain.g) || isinf(ybrGain.g))) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);

    vec2 line_range = p64_raster_line_range(
        frame_width_from_double(OutputFrameWidth), vRasterPattern, vRasterExceptions, output_y);
    vec2 clock_range = p64_raster_line_range(
        p64_width_from_f32(BaseFrameWidthOut), vRasterPattern, vRasterExceptions, output_y);
    P64Real line_width = p64_real_div(
        p64_real_mul(
            p64_real_from_f32(clock_range.y),
            p64_width_to_real(frame_width_from_double(OutputFrameWidth))),
        p64_real_from_f32(BaseFrameWidthOut));
    if (p64_real_ge(p64_real_from_f32(output_x), p64_real_ceil(line_width))
        || output_y >= OutputFrameHeight) {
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
    P64Real field_output_index = p64_real_add(
        p64_real_add(
            p64_real_from_f32(line_range.x),
            p64_real_from_f32(output_x)),
        p64_real_from_f32(row_shift_output));
    if (p64_real_lt(field_output_index, P64Real(0u, 0u))
        || p64_real_ge(field_output_index, p64_real_from_f32(OutputDataLength))) {
        return vec4(0.0);
    }

    float Delta = yfilt.Delta;
    float invDelta = 1.0 / max(Delta, EPS);
    P64SamplePosition input_position = p64_display_sample_position(
        line_range.x, output_x, row_shift_output,
        frame_width_from_double(InputFrameWidth),
        frame_width_from_double(OutputFrameWidth));
    int input_index_int = input_position.floor_index;
    float frac_offset = input_position.fraction;
    float input_data_limit = max(ceil(InputDataLength) - 1.0, 0.0);
    float nearest_sample_index = clamp(
        input_position.nearest_index, 0.0, input_data_limit);
    vec4 center_sample = fetch_input_sample(source, source_size, nearest_sample_index, input_storage_width, input_data_limit);

#ifdef OPTION_DEBUG
    if (ycc_bypass > 0.5) {
        return center_sample;
    }

    if (filter_bypass > 0.5) {
        if (isnan(weights.r)) {
            return vec4(1.0, 0.0, 1.0, 1.0);
        }
        vec3 ybr = ybrGain * (display_ycc_to_ybr(center_sample.rgb, weights, ypbpr) + ybrBias);
        vec3 color = display_ybr_output(ybr, weights, monochrome);

        return vec4(color, 1.0);
    }
#endif  // OPTION_DEBUG

    if (isnan(weights.r)) {
        return vec4(1.0, 0.0, 1.0, 1.0);
    }

    vec3 filtered_ybr;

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
        c_out += coeff * display_ycc_to_ybr(sample_value, weights, ypbpr).gb;
    }
    c_out /= cfilt.gain;

    filtered_ybr = vec3(y_out, c_out);

    vec3 ybr = ybrGain * (filtered_ybr + ybrBias);
    vec3 color = display_ybr_output(ybr, weights, monochrome);

    return vec4(color, 1.0);
}

#endif  // DISPLAY_YBR_FILTER_INC
