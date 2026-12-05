#version 450

// Filename: sys-sync.slang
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

#include "include/common.inc"

#pragma include_optional "../config/options.cfg"
#include "include/contract.inc"
#include "menus/parameters/region-select.inc"
#include "menus/parameters/sys-timing.inc"


#include "include/timing-profiles.inc"
#include "include/raster-mapping.inc"
#define TIMING_PROFILE_MODE vTimingProfileMode
#include "menus/parameters/sys-sync.inc"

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
    state.data_length = timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, FIELD_ODD, state.base_frame_width,
        ceil(contract_data_length(state.base_frame_width, state.frame_height)));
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

const float BLANKING_APPROX_FRACTION = 0.07;

vec4 fetch_source_texel(int x, int y)
{
    if (x < 0 || y < 0 || x >= int(config.SourceSize.x) || y >= int(config.SourceSize.y))
        return vec4(0.0);

    return texelFetch(Source, ivec2(x, y), 0);
}

void main()
{
    vec2 UV = vTexCoord * config.OutputSize.xy;
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = floor(UV.x);
    float output_y = floor(UV.y);

    vec4 sample_in = fetch_source_texel(output_x_i, output_y_i);

    if (vSyncState.texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float sample_index = output_y * vSyncState.packed_width + output_x;
    if (output_x >= vSyncState.packed_width || sample_index >= vSyncState.data_length) {
        FragColor = vec4(0.0);
        return;
    }
    vec2 raster = raster_position(vRasterPattern, vRasterExceptions, sample_index, vSyncState.base_frame_width);
    output_x = raster.x;
    output_y = raster.y;
    output_y_i = int(output_y);

    float frame_height_int = ceil(vSyncState.frame_height);
    bool in_frame_x = output_x >= 0.0;
    bool in_frame_y = output_y >= 0.0 && output_y < frame_height_int;
    bool in_frame = in_frame_x && in_frame_y;

    int clock_factor_int = max(int(floor(vSyncState.clock_factor + 0.5)), 1);
    int phase_step_clocks_int = int(floor(vSyncState.clocks_per_line + 0.5)) % clock_factor_int;
    int row_phase_clocks_int = (output_y_i * phase_step_clocks_int) % clock_factor_int;
    float phase_clocks = TIMING_PROFILE_MODE == 0 ? float(row_phase_clocks_int) : 0.0;

    float base_x = output_x;
    float source_x_base = (base_x - vSyncState.active_left_base - phase_clocks) / max(vSyncState.clock_factor, 1.0);
    bool in_active_x = source_x_base >= 0.0 && source_x_base < config.OriginalSize.x;
    bool in_active_y = output_y >= vSyncState.active_top
        && output_y < vSyncState.active_top + vSyncState.active_source_height;
    bool in_active = in_frame && in_active_x && in_active_y;

    float h_phase = base_x / max(vSyncState.base_frame_width, 1.0);
    float v_phase = output_y / max(vSyncState.frame_height, 1.0);

    bool in_h_blanking_window = h_phase >= 0.0 && h_phase < BLANKING_APPROX_FRACTION;
    bool in_v_blanking_window = v_phase >= 0.0 && v_phase < BLANKING_APPROX_FRACTION;

    bool h_sync = !in_active_x && in_frame_x && in_h_blanking_window;
    bool v_sync = !in_active_y && in_frame_y && in_v_blanking_window;
    if (TIMING_PROFILE_MODE > 0) {
        h_sync = in_frame && base_x < SyncDimensions.x;
        v_sync = in_frame && output_y < SyncDimensions.y;
    }
    bool blanking_active = h_sync || v_sync;
    bool sync_pulse = h_sync != v_sync;

    vec3 color = blanking_active ? vec3(0.0) : sample_in.rgb;
    float alpha = sample_in.a;

    const float sync_ref_low = 0.0;
    const float sync_ref_ttl = -1.4;
    const float sync_ref_csync = -0.4;

    if (SYS_SYNC_TYPE < 0.5) {
        // CSync/RGBHV: Alpha channel carries sync information
        alpha = sync_pulse ? sync_ref_csync : sync_ref_low;
    } else if (SYS_SYNC_TYPE < 1.5) {
        // TTL: Alpha channel carries sync information
        alpha = sync_pulse ? sync_ref_ttl : sync_ref_low;
    } else {
        // RGsB: sync rides on green; alpha is zero.
        color.g += sync_pulse ? sync_ref_csync : sync_ref_low;
        alpha = sync_ref_low;
    }

    FragColor = vec4(color, alpha);
}
