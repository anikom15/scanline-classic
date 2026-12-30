// Filename: beam-frame.inc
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

#include "beam-render.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-sampling.inc"

#ifndef BEAM_FRAME_INC
#define BEAM_FRAME_INC

void beam_frame(int mode, vec4 original_size, vec4 source_size, uint frame_count,
    float field_odd, float working_fs, float output_fs, float aspect, out float maskAR,
    out float OriginalFrameWidth, out float OriginalFrameHeight, out float OriginalFullFrameHeight,
    out float IsInterlaced, out float OutputFrameWidth, out float OutputFrameHeight,
    out vec2 ActiveCenterOffset)
{
    maskAR = (aspect < 0.5) ? (4.0 / 3.0)
        : (aspect < 1.5) ? (16.0 / 9.0)
        : (aspect < 2.5) ? (5.0 / 4.0)
        : (16.0 / 10.0);
    OriginalFrameWidth = mode < 0 ? uintBitsToFloat(0x7fc00000u) : 1.0;
    float FrameWidth = contract_output_frame_width_f32(mode, working_fs, output_fs);
    OriginalFrameHeight = contract_frame_height(mode, original_size.y, frame_count, field_odd);
    OriginalFullFrameHeight = contract_full_frame_height_for_field(
        mode, original_size.y, OriginalFrameHeight);
    IsInterlaced = contract_is_interlaced(mode, original_size.y);
    if (IsInterlaced > 0.5)
        OriginalFrameHeight = OriginalFullFrameHeight * 0.5;
    float presentation_height = (IsInterlaced > 0.5) ? OriginalFullFrameHeight : OriginalFrameHeight;
    float frame_scale = max(floor(source_size.y / max(presentation_height, 1.0)), 1.0);
    OutputFrameWidth = FrameWidth;
    OutputFrameHeight = presentation_height * frame_scale;
    ActiveCenterOffset = vec2(0.0);
    if (mode > 0) {
        float clocks_per_line = contract_clocks_per_line(mode);
        float clock_factor = timing_profile_clock_factor(mode, original_size.x);
        OriginalFrameWidth = clocks_per_line / clock_factor;
        float source_field_height = original_size.y / (IsInterlaced > 0.5 ? 2.0 : 1.0);
        float top = timing_profile_active_top(mode, source_field_height,
            timing_profile_top_blank_lines(mode, 0.0));
        float left = timing_profile_left_blank_cycles(mode, 0.0);
        if (timing_profile_centered_overscan(mode, 0.0) > 0.5) {
            left = timing_profile_active_left(mode, clocks_per_line, original_size.x, clock_factor, left);
        }
        ActiveCenterOffset = active_center_offset(
            clocks_per_line, OriginalFrameHeight, original_size.x, original_size.y,
            clock_factor, top, left, IsInterlaced > 0.5);
    }
}

#endif  // BEAM_FRAME_INC
