#version 450

// Filename: send-timing.slang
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

#pragma name Timing
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/common.inc"
#include "include/frameh-state.inc"
#include "include/signal-standard.inc"
#include "include/sys-yc-frame.inc"
#include "include/timing-send.inc"
#include "include/timing-properties.inc"
#include "include/contract-timing.inc"
#include "include/contract-field-rate.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"
#include "include/timing-selection.inc"
#include "include/timing-raster.inc"
#include "include/timing-famicom-state.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    uint TotalSubFrames;
    float FIELD_ODD;
    float PHASE_ZERO;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out FrameHState vFrameH;
layout(location = 15) flat out vec4 vRasterSync;
layout(location = 16) flat out vec4 vFamicomGate;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy,
        config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    vFrameH = get_frameh_state(mode, config.OriginalSize.xy, config.FrameCount, config.FIELD_ODD);
    vFamicomGate = timing_famicom_gate_state(mode, vFrameH.interlaced);
    ivec2 exception = vFrameH.exception.x > 0 ? vFrameH.exception : ivec2(0);
    vRasterSync = vec4(timing_profile_horizontal_sync_cycles(mode, 0.0),
        timing_profile_vertical_sync_lines(mode, 0.0), vec2(exception));
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in FrameHState vFrameH;
layout(location = 15) flat in vec4 vRasterSync;
layout(location = 16) flat in vec4 vFamicomGate;
layout(location = 0) out vec4 FragColor;

void main()
{
    // Records 7 to 9 and the record 6 extras are computed for every texel, because the
    // verdict needs them. The texture is 11 texels, so this costs little.
    SysYCFrame yc_frame = sys_yc_frame(vFrameH.mode, config.OriginalSize.xy,
        config.FrameCount, config.FIELD_ODD, config.PHASE_ZERO, true);
    vec4 yc = vec4(yc_frame.phase, yc_frame.fs, yc_frame.fsc,
        signal_pal(vFrameH.mode, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD, 0.0));
    float width = contract_working_frame_width_f32(vFrameH.mode, DSP_SD_WORKING_FS / 1.0e6);
    vec4 sample_geometry = vec4(width,
        contract_output_frame_width_f32(vFrameH.mode, DSP_SD_WORKING_FS / 1.0e6, DSP_SD_OUTPUT_FS / 1.0e6),
        contract_output_sample_rate(vFrameH.mode, DSP_SD_WORKING_FS / 1.0e6, DSP_SD_OUTPUT_FS / 1.0e6),
        0.0);
    float working_length = contract_profile_storage_length(vFrameH.mode, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, width);
    float stored_length = max(working_length, 1.0);
    vec4 working_geometry = vec4(stored_length, contract_pixel_packed_width(stored_length),
        contract_working_sample_rate(vFrameH.mode, DSP_SD_WORKING_FS / 1.0e6),
        contract_h_frequency(vFrameH.mode));
    float porch_end = timing_profile_horizontal_clamp_porch_end(vFrameH.mode, vFrameH.width);
    float source_field_height = config.OriginalSize.y / (vFrameH.interlaced > 0.5 ? 2.0 : 1.0);
    float active_top = vFrameH.mode > 0 ? timing_profile_active_top(vFrameH.mode,
        source_field_height, timing_profile_top_blank_lines(vFrameH.mode, 0.0)) : 0.0;

    // The one verdict. A false verdict writes zero to every texel, so the version check fails.
    // Mode 0 is not a catalog mode, so it has no catalog timing to send.
    if (vFrameH.mode <= 0 || !timing_send_valid(vFrameH, working_length, yc, sample_geometry, working_geometry,
            vec2(porch_end, active_top), vRasterSync.xy)) {
        FragColor = vec4(0.0);
        return;
    }

    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record >= 11) {
        int exception_index = record - 11;
        int exception_count = vFrameH.exception.x > 0 ? 1 : 0;
        if (exception_index == exception_count)
            FragColor = vFamicomGate;
        else if (exception_index > exception_count)
            FragColor = vec4(0.0);
        else
            FragColor = vec4(vec2(vFrameH.exception), 0.0, 0.0);
    } else if (record == 7) {
        FragColor = yc;
    } else if (record == 8) {
        FragColor = sample_geometry;
    } else if (record == 9) {
        FragColor = working_geometry;
    } else if (record == 10) {
        float field_rate = contract_subframe_field_rate(vFrameH.mode, config.OriginalSize.y,
            config.FrameCount, config.FIELD_ODD, 1u);
        float subframe_rate = contract_subframe_field_rate(vFrameH.mode, config.OriginalSize.y,
            config.FrameCount, config.FIELD_ODD, config.TotalSubFrames);
        bool field_valid = field_rate > 0.0 && !isinf(field_rate);
        bool subframe_valid = subframe_rate > 0.0 && !isinf(subframe_rate);
        FragColor = vec4(field_valid ? field_rate : 0.0, subframe_valid ? subframe_rate : 0.0,
            field_valid ? 1.0 : 0.0, subframe_valid ? 1.0 : 0.0);
    } else {
        FragColor = timing_send_frameh_record(vFrameH, vRasterSync.xy, ivec2(vRasterSync.zw), record);
        if (record == 6)
            FragColor.zw = vec2(porch_end, active_top);
    }
}
