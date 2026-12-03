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
// Uses high for blanking-active and low for blanking-off
// For Sync on Y, use sys-sync-y.slang
// For CVBS, use sys-sync-cvbs.slang

#pragma name SysSync
#pragma format R16G16B16A16_SFLOAT

#include "include/common.inc"
#include "include/contract.inc"

#pragma include_optional "../config/options.cfg"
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
    float V_FREQ_MODE;
    float V_FREQ;
    float SC_FREQ_MODE;
    float SC_FREQ_WHOLE;
    float PIXEL_CLOCK_MODE;
    float PIXEL_CLOCK_WHOLE;
    float H_FREQ_MODE;
    float H_FREQ;
    float H_BLANK_FUZZ;
    float FIELD_ODD;
    float SYS_SYNC_TYPE;
    float PIXEL_CLOCK_FRAC11;
    float PIXEL_CLOCK_FRAC6;
    float SC_FREQ_FRAC11;
    float SC_FREQ_FRAC6;
} config;

#define V_FREQ_MODE timing_profile_v_mode(TIMING_PROFILE_MODE, config.OriginalSize.y, config.V_FREQ_MODE)
#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD, config.V_FREQ)
#define SC_FREQ_MODE timing_profile_sc_mode(TIMING_PROFILE_MODE, config.SC_FREQ_MODE, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625)
#define SC_FREQ timing_decimal_value(vec3(config.SC_FREQ_WHOLE, config.SC_FREQ_FRAC6, config.SC_FREQ_FRAC11))
#define PIXEL_CLOCK_MODE timing_profile_pixel_mode(TIMING_PROFILE_MODE, config.PIXEL_CLOCK_MODE)
#define PIXEL_CLOCK timing_profile_pixel_value(TIMING_PROFILE_MODE, timing_decimal_value(vec3(config.PIXEL_CLOCK_WHOLE, config.PIXEL_CLOCK_FRAC6, config.PIXEL_CLOCK_FRAC11)))
#define H_FREQ_MODE timing_profile_h_mode(TIMING_PROFILE_MODE, config.H_FREQ_MODE)
#define H_FREQ timing_profile_h_freq(TIMING_PROFILE_MODE, config.H_FREQ)
#define H_BLANK_FUZZ config.H_BLANK_FUZZ
#define FIELD_ODD config.FIELD_ODD
#define SYS_SYNC_TYPE config.SYS_SYNC_TYPE

layout(std140, set = 0, binding = 0) uniform UBO
{
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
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

    state.base_frame_width = contract_frame_width(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
    state.frame_height = contract_frame_height(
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
    state.data_length = timing_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, FIELD_ODD, state.base_frame_width,
        ceil(contract_data_length(state.base_frame_width, state.frame_height)));
    state.packed_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(config.OutputSize.xy, state.data_length, state.packed_width) &&
        contract_pixel_texture_fits(config.SourceSize.xy, state.data_length, state.packed_width) ? 1.0 : 0.0;
    state.clocks_per_line = contract_clocks_per_line(
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ);
    state.clock_factor = contract_clock_factor(
        config.OriginalSize.x,
        config.OriginalFPS,
        SC_FREQ_MODE,
        SC_FREQ,
        PIXEL_CLOCK_MODE,
        PIXEL_CLOCK,
        H_FREQ_MODE,
        H_FREQ,
        H_BLANK_FUZZ);
    state.clock_factor = timing_profile_clock_factor(TIMING_PROFILE_MODE, config.OriginalSize.x, state.clock_factor);

    float frame_height_int = ceil(state.frame_height);
    float is_interlaced = contract_is_interlaced(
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
    float field_parity = (is_interlaced > 0.5)
        ? contract_field_parity(config.FrameCount, FIELD_ODD, config.OriginalFPS, SC_FREQ_MODE, SC_FREQ,
                                timing_profile_first_field_odd(TIMING_PROFILE_MODE, -1.0))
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
    vTimingProfileMode = timing_profile_select(global.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, global.REGION_SELECT_525, global.REGION_SELECT_625, global.TIMING_MODE);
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

    float h_blanking_active = (!in_active_x && in_frame_x && in_h_blanking_window) ? 1.0 : 0.0;
    float v_blanking_active = (!in_active_y && in_frame_y && in_v_blanking_window) ? 1.0 : 0.0;
    float blanking_active = (h_blanking_active > 0.5 || v_blanking_active > 0.5) ? 1.0 : 0.0;
    if (TIMING_PROFILE_MODE > 0) {
        bool h_sync = in_frame && base_x < SyncDimensions.x;
        bool v_sync = in_frame && output_y < SyncDimensions.y;
        blanking_active = (h_sync || v_sync) ? 1.0 : 0.0;
    }

    vec3 color = sample_in.rgb;
    float alpha = sample_in.a;

    const float sync_ref_low = 0.0;
    const float sync_ref_ttl = -1.4;
    const float sync_ref_csync = -0.4;

    if (SYS_SYNC_TYPE < 0.5) {
        // CSync/RGBHV: Alpha channel carries sync information
        alpha = blanking_active * sync_ref_csync;
    } else if (SYS_SYNC_TYPE < 1.5) {
        // TTL: Alpha channel carries sync information
        alpha = blanking_active * sync_ref_ttl;
    } else {
        // RGsB: sync rides on green; alpha passes through unchanged.
        color.g += blanking_active * sync_ref_csync;
        alpha = sync_ref_low;
    }

    FragColor = vec4(color, alpha);
}
