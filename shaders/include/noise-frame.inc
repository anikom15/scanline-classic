// Filename: noise-frame.inc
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

#include "common.inc"
#include "dsp.inc"
#include "contract.inc"
#include "timing-profiles.inc"
#include "noise-frame-data.inc"

#ifndef NOISE_FRAME_INC
#define NOISE_FRAME_INC

// Compute the packed field and allocation checks in the selected sample domain.
NoiseFrame noise_frame(int mode, vec2 original_size, vec2 source_size, vec2 output_size,
    uint frame_count, float field_odd, bool pixel_domain, bool iq_domain, int sample_count)
{
    NoiseFrame frame;
    double frame_width = pixel_domain ? contract_frame_width(mode)
        : contract_working_frame_width(mode, DSP_SD_WORKING_FS / 1.0e6);
    P64Width frame_width_p64 = pixel_domain
        ? p64_width_from_f32(contract_frame_width(mode))
        : p64_width_working(mode, DSP_SD_WORKING_FS / 1.0e6);
    frame.frame_width = frame_width;
    frame.frame_width_p64 = frame_width_p64;
    float frame_height = timing_profile_v_freq(mode, original_size.y, frame_count, field_odd, 59.94);
    float nominal_data_length = ceil(contract_data_length(frame_width, frame_height));
    frame.data_length = max(contract_profile_storage_length(mode, original_size.y,
        frame_count, field_odd, frame_width, nominal_data_length), 1.0);
    if (iq_domain) {
        frame.data_length = ceil(frame.data_length * (DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS));
        frame.frame_width *= double(DSP_SD_IQ_WORKING_FS / DSP_SD_WORKING_FS);
        frame.frame_width_p64 = p64_width_half(frame.frame_width_p64);
    }
    frame.storage_width = contract_pixel_packed_width(frame.data_length);
    frame.texture_fits = contract_pixel_texture_fits(output_size, frame.data_length, frame.storage_width) &&
        contract_pixel_texture_fits(source_size, frame.data_length, frame.storage_width) ? 1.0 : 0.0;
    frame.max_lod = float(dyadic_max_lod(int(ceil(frame.data_length)), sample_count));
    return frame;
}

#endif  // NOISE_FRAME_INC
