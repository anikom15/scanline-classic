// Filename: cv-iq-vertex.inc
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

layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float CVLength;
layout(location = 2) flat out float IQLength;
layout(location = 3) flat out float CVWidth;
layout(location = 4) flat out float IQWidth;
layout(location = 5) flat out float TextureFits;
#if defined(CV_RF_IQ_ANALYSIS) || defined(IQ_RF_CV_SYNTHESIS)
layout(location = 6) flat out float InterpGain;
#endif
#ifdef IQ_FILTER_DOMAIN
layout(location = 6) flat out vec4 RFDesign;
#endif

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
    float sc_mode = timing_profile_sc_mode(mode, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625);
    float sc_freq = timing_decimal_value(vec3(config.SC_FREQ_WHOLE, global.SC_FREQ_FRAC6, global.SC_FREQ_FRAC11));
    float pixel_mode = timing_profile_pixel_mode(mode, config.PIXEL_CLOCK_MODE);
    float pixel_freq = timing_profile_pixel_value(mode, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, global.PIXEL_CLOCK_FRAC6, global.PIXEL_CLOCK_FRAC11)));
    float h_mode = timing_profile_h_mode(mode, config.H_FREQ_MODE);
    float h_freq = timing_profile_h_freq(mode, config.H_FREQ);
    double frame_width = timing_profile_rate_width(mode, contract_working_frame_width(
        config.OriginalFPS, sc_mode, sc_freq, pixel_mode, pixel_freq, h_mode, h_freq,
        DSP_SD_WORKING_FS / 1.0e6), DSP_SD_WORKING_FS / 1.0e6);
    float height = contract_frame_height(config.OriginalSize.xy, config.OriginalFPS,
        timing_profile_v_mode(mode, config.OriginalSize.y, config.V_FREQ_MODE),
        timing_profile_v_freq(mode, config.OriginalSize.y, global.FrameCount, global.FIELD_ODD, config.V_FREQ),
        sc_mode, sc_freq, pixel_mode, pixel_freq, h_mode, h_freq);
    CVLength = max(timing_profile_storage_length(mode, config.OriginalSize.y,
        global.FrameCount, global.FIELD_ODD, frame_width, contract_data_length(frame_width, height)), 1.0);
    IQLength = ceil(CVLength * (DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS));
    CVWidth = contract_pixel_packed_width(CVLength);
    IQWidth = contract_pixel_packed_width(IQLength);
#ifdef IQ_FILTER_DOMAIN
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, IQLength, IQWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, IQLength, IQWidth) ? 1.0 : 0.0;
#elif defined(CV_IQ_ANALYSIS)
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, CVLength, CVWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, IQLength, IQWidth) ? 1.0 : 0.0;
#else
    TextureFits = contract_pixel_texture_fits(config.SourceSize.xy, IQLength, IQWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, CVLength, CVWidth) ? 1.0 : 0.0;
#endif
#if defined(CV_RF_IQ_ANALYSIS) || defined(IQ_RF_CV_SYNTHESIS)
    InterpGain = 0.0;
    for (int k = 0; k < CV_IQ_MAX_TAPS; ++k)
        InterpGain += rf_iq_interpolation_tap(k);
#endif
#ifdef IQ_FILTER_DOMAIN
    vec2 rf_upper_parameters = iq_rf_upper_parameters(config.OriginalFPS);
    float fs_mhz = DSP_SD_IQ_WORKING_FS / 1.0e6;
    bool valid = rf_upper_parameters.x > global.IQ_RF_VESTIGE_BANDWIDTH &&
        global.IQ_RF_VESTIGE_BANDWIDTH > 0.0 &&
        rf_upper_parameters.y >= 0.25 && global.IQ_RF_VESTIGE_ROLLOFF >= 0.25 &&
        rf_upper_parameters.x + 0.5 * rf_upper_parameters.y < 0.5 * fs_mhz;
#ifdef IQ_TX_STAGE
    valid = valid && (global.IQ_TX_FILTER_MODE > 0.5 ||
        (global.IQ_RF_TRACKING >= 0.0 && global.IQ_RF_TRACKING <= 100.0));
#endif
    if (!valid) {
        TextureFits = 0.0;
        RFDesign = vec4(0.0);
        return;
    }
    float upper = rf_upper_parameters.x / fs_mhz;
    float vestige = global.IQ_RF_VESTIGE_BANDWIDTH / fs_mhz;
    float upper_taps = iq_rf_taps(rf_upper_parameters.y);
    float vestige_taps = iq_rf_taps(global.IQ_RF_VESTIGE_ROLLOFF);
    int radius = int((max(upper_taps, vestige_taps) - 1.0) * 0.5);
    bool vsb = false;
#ifdef IQ_TX_STAGE
    vsb = global.IQ_TX_FILTER_MODE > 0.5;
#endif
    float tracking = iq_rf_tracking(vsb, global.IQ_RF_TRACKING);
    float gain = 0.0;
    for (int k = 0; k < IQ_RF_FILTER_MAX_TAPS; ++k) {
        int offset = k - radius;
        if (offset > radius)
            break;
        gain += iq_rf_kernel(float(offset), upper, vestige, upper_taps, vestige_taps,
                             vsb, tracking).x;
    }
    RFDesign = vec4(upper_taps, vestige_taps, gain, vsb ? 1.0 : 0.0);
    if (gain <= EPS)
        TextureFits = 0.0;
#endif
}
