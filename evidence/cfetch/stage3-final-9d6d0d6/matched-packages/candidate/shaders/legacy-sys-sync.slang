#version 450

// Filename: legacy-sys-sync.slang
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
// System sync processing in the pixel-clock domain
// --------------------------------------------
// Input: RGB voltage
// Output: RGB voltage
//   CSync/RGBHV, TTL - Alpha channel carries sync information
//   RGsB - Green channel carries sync information
//
// Processes system sync signals
// Supports RGBHV, CSync, TTL, and RGsB
// Input color is black during sync; RGsB then adds sync to green.
// Horizontal sync returns the sync output to its low reference during vertical sync.
// Uses high for blanking-active and low for blanking-off
// For Sync on Y, use sys-sync-y.slang
// For CVBS, use sys-sync-cvbs.slang

#pragma name SysSync
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/kaa-sys-sync.inc"

#include "include/common.inc"
#include "include/raster-mapping.inc"
#include "include/sys-sync-render.inc"
#include "include/timing-properties.inc"
#include "include/contract-timing.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-phase.inc"
#include "include/timing-selection.inc"
#include "include/timing-raster.inc"

#define TIMING_PROFILE_MODE vTimingProfileMode

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float FIELD_ODD;
    float SYS_SYNC_TYPE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
} config;

#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD, 59.94)
#define FIELD_ODD config.FIELD_ODD
#define SYS_SYNC_TYPE config.SYS_SYNC_TYPE

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

struct SyncState {
    float base_frame_width;
    float frame_height;
    float active_left_base;
    float active_top;
    float active_source_height;
    float clock_factor;
    float clocks_per_line;
    float data_length;
    float packed_width;
    float texture_fits;
};

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out SyncState vSyncState;
layout(location = 11) flat out int vTimingProfileMode;
layout(location = 12) flat out vec2 SyncDimensions;
layout(location = 13) flat out vec4 vRasterPattern;
layout(location = 14) flat out ivec2 vRasterExceptions;

// Derive field, packed-storage and active-area timing from the selected profile.
// texture_fits also flags active video that cannot fit a non-centered profile.
SyncState compute_sync_state()
{
    SyncState state;

    state.base_frame_width = contract_frame_width(TIMING_PROFILE_MODE);
    state.frame_height = contract_frame_height(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD);
    state.data_length = contract_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, FIELD_ODD, state.base_frame_width);
    state.packed_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(config.OutputSize.xy, state.data_length, state.packed_width) &&
        contract_pixel_texture_fits(config.SourceSize.xy, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.clocks_per_line = state.base_frame_width;
    state.clock_factor = timing_profile_clock_factor(TIMING_PROFILE_MODE, config.OriginalSize.x);

    float frame_height_int = ceil(state.frame_height);
    float is_interlaced = contract_is_interlaced(TIMING_PROFILE_MODE, config.OriginalSize.y);
    float field_parity = (is_interlaced > 0.5)
        ? contract_field_parity(TIMING_PROFILE_MODE, config.FrameCount, FIELD_ODD)
        : 0.0;

    state.active_source_height = (is_interlaced > 0.5)
        ? max(floor((config.OriginalSize.y - field_parity + 1.0) * 0.5), 0.0)
        : config.OriginalSize.y;
    state.active_top = timing_profile_top_blank_lines(TIMING_PROFILE_MODE, floor((frame_height_int - state.active_source_height) * 0.5));
    state.active_top = timing_profile_active_top(TIMING_PROFILE_MODE, state.active_source_height, state.active_top);

    float active_width_base = config.OriginalSize.x * max(state.clock_factor, 1.0);
    state.active_left_base = timing_profile_left_blank_cycles(TIMING_PROFILE_MODE, (state.base_frame_width - active_width_base) * 0.5);
    state.active_left_base = timing_profile_active_left(TIMING_PROFILE_MODE, state.base_frame_width,
        config.OriginalSize.x, state.clock_factor, state.active_left_base);
    if (TIMING_PROFILE_MODE > 0 && timing_profile_centered_overscan(TIMING_PROFILE_MODE, 0.0) < 0.5
        && (state.active_left_base + active_width_base > state.base_frame_width
        || state.active_top + state.active_source_height > state.frame_height))
        state.texture_fits = 0.0;
    return state;
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vTimingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        FIELD_ODD, vRasterPattern, vRasterExceptions);
    SyncDimensions = vec2(timing_profile_horizontal_sync_cycles(TIMING_PROFILE_MODE, 0.0),
        timing_profile_vertical_sync_lines(TIMING_PROFILE_MODE, 0.0));
    vSyncState = compute_sync_state();
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in SyncState vSyncState;
layout(location = 11) flat in int vTimingProfileMode;
layout(location = 12) flat in vec2 SyncDimensions;
layout(location = 13) flat in vec4 vRasterPattern;
layout(location = 14) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    SyncRenderParameters p;
    p.source_size = config.SourceSize.xy;
    p.output_size = config.OutputSize.xy;
    p.original_width = config.OriginalSize.x;
    p.base_frame_width = vSyncState.base_frame_width;
    p.frame_height = vSyncState.frame_height;
    p.active_left_base = vSyncState.active_left_base;
    p.active_top = vSyncState.active_top;
    p.active_source_height = vSyncState.active_source_height;
    p.clock_factor = vSyncState.clock_factor;
    p.clocks_per_line = vSyncState.clocks_per_line;
    p.data_length = vSyncState.data_length;
    p.packed_width = vSyncState.packed_width;
    p.texture_fits = vSyncState.texture_fits;
    p.timing_mode = vTimingProfileMode;
    p.sync_dimensions = SyncDimensions;
    p.raster_pattern = vRasterPattern;
    p.raster_exceptions = vRasterExceptions;
    p.sync_type = SYS_SYNC_TYPE;
    FragColor = sys_sync_render(Source, vTexCoord, p);
}
