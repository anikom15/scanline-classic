// Filename: display-ybr-filter.inc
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
// Display-side component decoder wrapper include
// ----------------------------------------------
// Input: Unscaled YBR component voltage (Y, B-Y, R-Y)
// Output: Real RGB voltage
//
// Implements a polyphase decimator with Kaiser-windowed sinc low-pass prototypes,
// following the same sample-domain resampling model as `display-rgb.slang`.
// Separate filter designs are used for luma (Y) and chroma (C), based on the
// corresponding cutoff and stopband parameters of the input wrapper.
//
// After resampling/filtering in the component domain, gain/bias are
// applied, the signal is decoded to RGB, and the final RGB amplifier plus
// blue-only toggle are applied.

// lint: allow-stage-template
#include "region-select.inc"
#include "timing-profiles.inc"
#include "raster-mapping.inc"
#define TIMING_PROFILE_MODE timingProfileMode

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float V_FREQ_MODE;
    float V_FREQ;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float PIXEL_CLOCK_MODE;
    float PIXEL_CLOCK_WHOLE;
    float H_FREQ_MODE;
    float H_FREQ;
    float H_BLANK_FUZZ;

    float DISPLAY_CUTOFF_Y;
    float DISPLAY_CUTOFF_C;
    float DISPLAY_STOPBAND_Y;
    float USER_BLUE_ONLY;

    float BW_MODE;
    float PIXEL_CLOCK_FRAC11;
    float PIXEL_CLOCK_FRAC6;
} config;

#define V_FREQ_MODE timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE)
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, global.FIELD_ODD, config.V_FREQ)
#define SC_FREQ_MODE timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625)
#define SC_FREQ timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11))
#define PIXEL_CLOCK_MODE timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE)
#define PIXEL_CLOCK timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, config.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11)))
#define H_FREQ_MODE timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE)
#define H_FREQ timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ)
#define H_BLANK_FUZZ config.H_BLANK_FUZZ
#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)
#define DSP_OUTPUT_FS (DSP_SD_OUTPUT_FS / 1.0e6)

#define DISPLAY_CUTOFF_Y config.DISPLAY_CUTOFF_Y
#define DISPLAY_CUTOFF_C config.DISPLAY_CUTOFF_C
#define DISPLAY_STOPBAND_Y config.DISPLAY_STOPBAND_Y
#define USER_BLUE_ONLY config.USER_BLUE_ONLY

#define BW_MODE config.BW_MODE

layout(std140, set = 0, binding = 0) uniform UBO
{
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    mat4 MVP;
    float SC_FREQ_FRAC6;
    float SC_FREQ_FRAC11;
    float DISPLAY_STOPBAND_C;

    float DISPLAY_GAIN_Y;
    float DISPLAY_GAIN_C;
    float DISPLAY_BIAS_Y;
    float DISPLAY_BIAS_C;

#ifdef COMPONENT_INPUT
    float YPBPR_INPUT_MODE;
#endif

#ifdef OPTION_DEBUG
    float DISPLAY_COMPONENT_FILTER_BYPASS;
    float DISPLAY_COMPONENT_BYPASS;
    float DESKEW_BYPASS;
#endif  // OPTION_DEBUG

} global;

#ifdef OPTION_DEBUG
#define DISPLAY_COMPONENT_FILTER_BYPASS global.DISPLAY_COMPONENT_FILTER_BYPASS
#define DISPLAY_COMPONENT_BYPASS global.DISPLAY_COMPONENT_BYPASS
#define DESKEW_BYPASS global.DESKEW_BYPASS
#endif  // OPTION_DEBUG

#define DISPLAY_STOPBAND_C global.DISPLAY_STOPBAND_C

#define DISPLAY_GAIN_Y global.DISPLAY_GAIN_Y
#define DISPLAY_GAIN_C global.DISPLAY_GAIN_C
#define DISPLAY_BIAS_Y global.DISPLAY_BIAS_Y
#define DISPLAY_BIAS_C global.DISPLAY_BIAS_C

struct KaiserFilter {
    float fc_norm;
    float taps;
    float beta;
    float gain;
};

struct PolyphaseFilter {
    float Delta;
};

#include "filter-taps.inc"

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

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 2) flat out KaiserFilter yfilt;
layout(location = 6) flat out KaiserFilter cfilt;
layout(location = 10) flat out PolyphaseFilter pfilt;
layout(location = 11) flat out float OutputFrameHeight;
layout(location = 12) flat out float InputDataLength;
layout(location = 13) flat out float OutputDataLength;
layout(location = 14) flat out double InputFrameWidth;
layout(location = 15) flat out double OutputFrameWidth;
layout(location = 16) flat out vec3 componentGain;
layout(location = 17) flat out vec3 componentBias;
layout(location = 18) flat out float DeskewSampleRatio;
layout(location = 19) flat out float LineCarryClocksOut;
layout(location = 20) flat out float ClockFactorOut;
layout(location = 21) flat out float InputPackedWidth;
layout(location = 22) flat out float InputTextureFits;
layout(location = 23) flat out float BaseFrameWidthOut;
layout(location = 24) flat out vec4 vRasterPattern;
layout(location = 25) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        global.FIELD_ODD, vRasterPattern, vRasterExceptions);

    float fs_original = contract_fs_original(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK);
    float LineCarryClocks = contract_line_carry_clocks(
        config.OriginalSize.xy,
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        H_BLANK_FUZZ);
    float ClockFactor = contract_clock_factor(
        config.OriginalSize.x,
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        H_BLANK_FUZZ);
    if (TIMING_PROFILE_MODE > 0)
        LineCarryClocks = 0.0;
    BaseFrameWidthOut = contract_frame_width(
        config.OriginalFPS, SC_FREQ_MODE, SC_FREQ, PIXEL_CLOCK_MODE, PIXEL_CLOCK, H_FREQ_MODE, H_FREQ);

    OutputFrameHeight = contract_frame_height(
        config.OriginalSize.xy,
        config.OriginalFPS,
        V_FREQ_MODE,
        V_FREQ,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);

    InputFrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_working_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        DSP_WORKING_FS), DSP_WORKING_FS);
    OutputFrameWidth = timing_profile_rate_width(TIMING_PROFILE_MODE, contract_output_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        DSP_WORKING_FS,
        DSP_OUTPUT_FS), max(DSP_WORKING_FS, DSP_OUTPUT_FS));

    InputDataLength = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, global.FIELD_ODD, InputFrameWidth,
        contract_data_length(InputFrameWidth, OutputFrameHeight)), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    InputTextureFits = contract_pixel_texture_fits(config.SourceSize.xy, InputDataLength, InputPackedWidth) &&
        timing_profile_presentation_fits(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
            global.FIELD_ODD, OutputFrameWidth, BaseFrameWidthOut, OutputFrameHeight, config.OutputSize.xy) ? 1.0 : 0.0;
    OutputDataLength = max(timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, global.FIELD_ODD, OutputFrameWidth,
        contract_data_length(OutputFrameWidth, OutputFrameHeight)), 1.0);
    pfilt.Delta = float(OutputFrameWidth / max(InputFrameWidth, 1.0lf));

    float OutputSampleRate = contract_output_sample_rate(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        DSP_WORKING_FS,
        DSP_OUTPUT_FS);

    DeskewSampleRatio = OutputSampleRate / max(fs_original, EPS);
    LineCarryClocksOut = LineCarryClocks;
    ClockFactorOut = ClockFactor;

    float WorkingSampleRate = contract_working_sample_rate(config.OriginalFPS, SC_FREQ_MODE, SC_FREQ,
        PIXEL_CLOCK_MODE, PIXEL_CLOCK, H_FREQ_MODE, H_FREQ, DSP_WORKING_FS);
    yfilt = design_kaiser_filter(DISPLAY_CUTOFF_Y, DISPLAY_STOPBAND_Y, WorkingSampleRate);
    cfilt = design_kaiser_filter(DISPLAY_CUTOFF_C, DISPLAY_STOPBAND_C, WorkingSampleRate);

    componentGain = vec3(
        db_to_linear(DISPLAY_GAIN_Y),
        db_to_linear(DISPLAY_GAIN_C),
        db_to_linear(DISPLAY_GAIN_C));
#ifdef SVIDEO_INPUT
    float system_carrier = contract_subcarrier_freq_hz(config.OriginalFPS, SC_FREQ_MODE, SC_FREQ);
    componentGain.gb *= timingProfileMode < 0 ? uintBitsToFloat(0x7fc00000u)
        : region_color_lock(system_carrier, config.OriginalFPS,
            global.REGION_SELECT_525, global.REGION_SELECT_625);
#endif
    componentBias = vec3(
        DISPLAY_BIAS_Y * 10e-3,
        DISPLAY_BIAS_C * 10e-3,
        DISPLAY_BIAS_C * 10e-3);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 2) flat in KaiserFilter yfilt;
layout(location = 6) flat in KaiserFilter cfilt;
layout(location = 10) flat in PolyphaseFilter pfilt;
layout(location = 11) flat in float OutputFrameHeight;
layout(location = 12) flat in float InputDataLength;
layout(location = 13) flat in float OutputDataLength;
layout(location = 14) flat in double InputFrameWidth;
layout(location = 15) flat in double OutputFrameWidth;
layout(location = 16) flat in vec3 componentGain;
layout(location = 17) flat in vec3 componentBias;
layout(location = 18) flat in float DeskewSampleRatio;
layout(location = 19) flat in float LineCarryClocksOut;
layout(location = 20) flat in float ClockFactorOut;
layout(location = 21) flat in float InputPackedWidth;
layout(location = 22) flat in float InputTextureFits;
layout(location = 23) flat in float BaseFrameWidthOut;
layout(location = 24) flat in vec4 vRasterPattern;
layout(location = 25) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

// Convert the row's wrapped integer-clock carry into output samples. Debug
// deskew bypass suppresses the shift.
float compute_row_shift_output_samples(int output_y_i)
{
    int carry_clocks = int(LineCarryClocksOut);
    int clock_factor = int(ClockFactorOut);
    int row_carry_clocks = (clock_factor > 0)
        ? (output_y_i * carry_clocks) % clock_factor
        : 0;

#ifdef OPTION_DEBUG
    return mix(float(row_carry_clocks) * DeskewSampleRatio, 0.0, DESKEW_BYPASS);
#else
    return float(row_carry_clocks) * DeskewSampleRatio;
#endif  // OPTION_DEBUG
}

void main()
{
    vec2 UV = vTexCoord * config.OutputSize.xy;
    float input_storage_width = InputPackedWidth;
    if (InputTextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef SVIDEO_INPUT
    if (isnan(componentGain.g) || isinf(componentGain.g)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#endif
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = float(output_x_i);
    float output_y = float(output_y_i);

    vec2 line_range = raster_line_range(vRasterPattern, vRasterExceptions, output_y, OutputFrameWidth);
    vec2 clock_range = raster_line_range(vRasterPattern, vRasterExceptions, output_y, double(BaseFrameWidthOut));
    double line_width = double(clock_range.y) * OutputFrameWidth / double(BaseFrameWidthOut);
    if (double(output_x) >= ceil(line_width) || output_y >= OutputFrameHeight) {
        FragColor = vec4(0.0);
        return;
    }

    float row_shift_output = compute_row_shift_output_samples(output_y_i);
    {
        float sync_shift = contract_hsync_sample_offset(clock_range.x, BaseFrameWidthOut, OutputFrameWidth, line_range.x);
#ifdef OPTION_DEBUG
        sync_shift = mix(sync_shift, 0.0, DESKEW_BYPASS);
#endif
        row_shift_output += sync_shift;
    }
    double field_output_index = double(line_range.x) + double(output_x) + double(row_shift_output);
    if (field_output_index < 0.0 || field_output_index >= OutputDataLength) {
        FragColor = vec4(0.0);
        return;
    }

    float Delta = pfilt.Delta;
    float invDelta = 1.0 / max(Delta, EPS);
    double input_sample_pos = field_output_index * double(InputFrameWidth) / double(OutputFrameWidth);
    double input_pos_floor = floor(input_sample_pos);
    int input_index_int = int(input_pos_floor);
    float frac_offset = float(input_sample_pos - input_pos_floor);
    float input_data_limit = max(ceil(InputDataLength) - 1.0, 0.0);
    float nearest_sample_index = clamp(float(floor(input_sample_pos + 0.5)), 0.0, input_data_limit);
    vec4 center_sample = fetch_input_sample(Source, config.SourceSize.xy, nearest_sample_index, input_storage_width, input_data_limit);

#ifdef OPTION_DEBUG
    if (DISPLAY_COMPONENT_BYPASS > 0.5) {
        FragColor = center_sample;
        return;
    }

    if (DISPLAY_COMPONENT_FILTER_BYPASS > 0.5) {
        vec3 weights = DISPLAY_LUMA_WEIGHTS;
        if (isnan(weights.r)) {
            FragColor = vec4(1.0, 0.0, 1.0, 1.0);
            return;
        }
        vec3 component = componentGain * (DISPLAY_TO_YBR(center_sample.rgb, weights) + componentBias);
        vec3 color = luma_chroma_to_rgb(component, weights);

        FragColor = vec4(color, 1.0);
        return;
    }
#endif  // OPTION_DEBUG

    vec3 weights = DISPLAY_LUMA_WEIGHTS;
    if (isnan(weights.r)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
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
        vec3 sample_value = fetch_input_sample(Source, config.SourceSize.xy, sample_index, input_storage_width, input_data_limit).rgb;
        filtered_component += coeff * DISPLAY_TO_YBR(sample_value, weights);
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
        y_out += coeff * fetch_input_sample(Source, config.SourceSize.xy, sample_index, input_storage_width, input_data_limit).r;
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
        vec3 sample_value = fetch_input_sample(Source, config.SourceSize.xy, sample_index, input_storage_width, input_data_limit).rgb;
        c_out += coeff * DISPLAY_TO_YBR(sample_value, weights).gb;
    }
    c_out /= cfilt.gain;

    filtered_component = vec3(y_out, c_out);
#endif  // OPTION_CRISPY

    vec3 component = componentGain * (filtered_component + componentBias);

    if (BW_MODE < 0.5) {
        // component (full color)
    } else if (BW_MODE < 1.5) {
        // Y only
        component.gb = vec2(0.0);
    } else if (BW_MODE < 2.5) {
        // B-Y only
        component.rb = vec2(0.0);
    } else if (BW_MODE < 3.5) {
        // R-Y only
        component.rg = vec2(0.0);
    } else if (BW_MODE < 4.5) {
        // Y + B-Y
        component.b = 0.0;
    } else if (BW_MODE < 5.5) {
        // Y + R-Y
        component.g = 0.0;
    } else {
        // B-Y + R-Y
        component.r = 0.0;
    }

    vec3 color = luma_chroma_to_rgb(component, weights);

    FragColor = vec4(color, 1.0);
}
