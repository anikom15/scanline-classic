// Filename: display-ycc-frame.inc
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

#include "region-select.inc"
#include "display-ybr-filter.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-sampling.inc"
#include "timing-raster.inc"
#include "timing-presentation-fast.inc"
#include "timing-presentation.inc"

#ifndef DISPLAY_YCC_FRAME_INC
#define DISPLAY_YCC_FRAME_INC

// Shared frame setup for YBR and YPbPr display inputs.
void display_ycc_frame(
    int mode, vec4 original_size, vec4 source_size, vec4 output_size,
    uint frame_count, float field_odd, float original_fps, float region_525, float region_625,
    float cutoff_y, float stopband_y, float cutoff_c, float stopband_c,
    float gain_y, float gain_c, float bias_y, float bias_c, bool svideo,
    out KaiserFilter yfilt, out KaiserFilter cfilt,
    out float OutputFrameHeight, out float InputDataLength, out float OutputDataLength,
    out float InputFrameWidth, out float OutputFrameWidth, out vec3 ybrGain,
    out vec3 ybrBias, out float DeskewSampleRatio, out float LineCarryClocksOut,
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

    InputFrameWidth = contract_working_frame_width_f32(mode, (DSP_SD_WORKING_FS / 1.0e6));
    OutputFrameWidth = contract_output_frame_width_f32(mode, (DSP_SD_WORKING_FS / 1.0e6), (DSP_SD_OUTPUT_FS / 1.0e6));

    InputDataLength = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, InputFrameWidth), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    InputTextureFits = contract_pixel_texture_fits(source_size.xy, InputDataLength, InputPackedWidth) &&
        timing_profile_presentation_fits_maximum(OutputFrameWidth, BaseFrameWidthOut,
            OutputFrameHeight, output_size.xy,
            raster_max_line_clocks(OutputFrameHeight, BaseFrameWidthOut, vRasterPattern, vRasterExceptions))
        ? 1.0 : 0.0;
    OutputDataLength = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, OutputFrameWidth), 1.0);
    float Delta = fs_original > 0.0 ? 0.5 : uintBitsToFloat(0x7fc00000u);

    float OutputSampleRate = contract_output_sample_rate(mode, (DSP_SD_WORKING_FS / 1.0e6), (DSP_SD_OUTPUT_FS / 1.0e6));

    DeskewSampleRatio = OutputSampleRate / max(fs_original, EPS);
    LineCarryClocksOut = LineCarryClocks;
    ClockFactorOut = ClockFactor;

    float WorkingSampleRate = contract_working_sample_rate(mode, (DSP_SD_WORKING_FS / 1.0e6));
    yfilt = design_kaiser_filter(cutoff_y, stopband_y, WorkingSampleRate, Delta);
    cfilt = design_kaiser_filter(cutoff_c, stopband_c, WorkingSampleRate, Delta);

    ybrGain = vec3(
        db_to_linear(gain_y),
        db_to_linear(gain_c),
        db_to_linear(gain_c));
    if (svideo) {
        float system_carrier = contract_subcarrier_freq_hz(mode);
        ybrGain.gb *= mode < 0 ? uintBitsToFloat(0x7fc00000u)
            : region_color_lock(system_carrier, original_fps,
                region_525, region_625);
    }
    ybrBias = vec3(
        bias_y * 10e-3,
        bias_c * 10e-3,
        bias_c * 10e-3);
}

#endif  // DISPLAY_YCC_FRAME_INC
