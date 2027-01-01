// Filename: sys-yc-frame.inc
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

#include "dsp.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-sampling.inc"
#include "contract-phase.inc"

#ifndef SYS_YC_FRAME_INC
#define SYS_YC_FRAME_INC

struct SysYCFrame
{
    float width;
    float data_length;
    float phase;
    float fs;
    float fsc;
};

SysYCFrame sys_yc_frame_from_timing(
    vec4 sample_geometry, vec4 working_geometry, vec4 signal)
{
    SysYCFrame frame;
    frame.width = sample_geometry.x;
    frame.data_length = working_geometry.x;
    frame.phase = signal.x;
    frame.fs = working_geometry.z;
    frame.fsc = signal.z;
    return frame;
}

SysYCFrame sys_yc_frame(int mode, vec2 original_size, uint frame_count,
    float field_odd, float phase_zero, bool pixel_domain)
{
    SysYCFrame frame;
    // The profile offset and the user offset can add up to more than a half turn.
    float offset = phase_zero + timing_profile_initial_phase(mode, 0.0);
    if (abs(offset) > 180.0)
        offset -= sign(offset) * 360.0;
    frame.phase = contract_initial_subcarrier_phase_frac(mode, original_size.y, frame_count,
        field_odd, offset, vec3(-1.0));
    float working_fs = DSP_SD_WORKING_FS / 1.0e6;
    frame.width = pixel_domain ? contract_frame_width(mode)
        : contract_working_frame_width_f32(mode, working_fs);
    frame.data_length = max(contract_profile_storage_length(mode, original_size.y, frame_count,
        field_odd, frame.width), 1.0);
    frame.fs = pixel_domain ? contract_fs_original(mode) : contract_working_sample_rate(mode, working_fs);
    frame.fsc = contract_subcarrier_freq_hz(mode);
    return frame;
}

#endif  // SYS_YC_FRAME_INC
