// Filename: rf-frame.inc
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
#include "dsp.inc"
#include "contract-storage-api.inc"
#include "contract-sampling.inc"

#ifndef RF_FRAME_INC
#define RF_FRAME_INC

struct RfFrame
{
    float cv_length;
    float iq_length;
    float cv_width;
    float iq_width;
    float texture_fits;
};

// Derive IQ geometry and allocation fit from the validated CV data length.
RfFrame rf_frame_from_cv_length(
    float cv_length, vec2 source_size, vec2 output_size,
    bool source_is_iq, bool output_is_iq
)
{
    RfFrame frame;
    frame.cv_length = cv_length;
    frame.iq_length = ceil(frame.cv_length * (DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS));
    frame.cv_width = contract_pixel_packed_width(frame.cv_length);
    frame.iq_width = contract_pixel_packed_width(frame.iq_length);
    float source_length = source_is_iq ? frame.iq_length : frame.cv_length;
    float source_width = source_is_iq ? frame.iq_width : frame.cv_width;
    float output_length = output_is_iq ? frame.iq_length : frame.cv_length;
    float output_width = output_is_iq ? frame.iq_width : frame.cv_width;
    frame.texture_fits = contract_pixel_texture_fits(source_size, source_length, source_width) &&
        contract_pixel_texture_fits(output_size, output_length, output_width) ? 1.0 : 0.0;
    return frame;
}

// Derive packed lengths and check both allocations for their signal domains.
RfFrame rf_frame(
    int mode, vec2 original_size, vec2 source_size,
    vec2 output_size, uint frame_count, float field_odd,
    bool source_is_iq, bool output_is_iq
)
{
    float frame_width = contract_working_frame_width_f32(mode, DSP_SD_WORKING_FS / 1.0e6);
    float length = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, frame_width), 1.0);
    return rf_frame_from_cv_length(length, source_size, output_size, source_is_iq, output_is_iq);
}

#endif  // RF_FRAME_INC
