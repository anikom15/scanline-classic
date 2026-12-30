// Filename: famicom-raster.inc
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
#include "raster-mapping.inc"
#include "timing-properties.inc"
#include "contract-timing.inc"
#include "contract-storage-api.inc"
#include "contract-phase.inc"
#include "timing-raster.inc"

#ifndef FAMICOM_RASTER_INC
#define FAMICOM_RASTER_INC

struct FamicomRaster {
    float frame_width;
    float data_length;
    float storage_width;
    float texture_fits;
    float clock_factor;
    vec4 active_placement;
    vec4 pattern;
    ivec2 exceptions;
};

float famicom_active_left(vec4 active_placement, float line_width, float native_width)
{
    return active_placement.x + (active_placement.w > 0.5
        ? line_width - native_width : 0.0);
}

FamicomRaster famicom_raster_state(int mode, vec2 original_size, vec2 source_size, vec2 output_size,
    uint frame_count, float field_odd)
{
    FamicomRaster state;
    state.frame_width = contract_frame_width(mode);
    float frame_height = contract_frame_height(mode, original_size.y, frame_count, field_odd);
    float interlaced = contract_is_interlaced(mode, original_size.y);
    float field = interlaced > 0.5
        ? contract_field_parity(mode, frame_count, field_odd)
        : 0.0;
    state.clock_factor = timing_profile_clock_factor(mode, original_size.x);
    state.data_length = contract_profile_storage_length(mode, original_size.y, frame_count, field_odd,
        state.frame_width);
    state.storage_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(output_size, state.data_length, state.storage_width)
        && contract_pixel_texture_fits(source_size, state.data_length, state.storage_width) ? 1.0 : 0.0;
    float active_height = interlaced > 0.5
        ? max(floor((original_size.y - field + 1.0) * 0.5), 0.0) : original_size.y;
    float left = timing_profile_left_blank_cycles(mode, (state.frame_width - original_size.x * state.clock_factor) * 0.5);
    float top = timing_profile_top_blank_lines(mode, floor((ceil(frame_height) - active_height) * 0.5));
    top = timing_profile_active_top(mode, active_height, top);
    if (timing_profile_centered_overscan(mode, 0.0) > 0.5)
        left = timing_profile_active_left(mode, state.frame_width, original_size.x, state.clock_factor, left);
    else if (mode > 0
        && (left + original_size.x * state.clock_factor > state.frame_width || top + active_height > frame_height))
        state.texture_fits = 0.0;
    state.active_placement = vec4(left, top, active_height, timing_profile_active_left_tracks_line(mode, 0.0));
    timing_profile_raster_descriptor(mode, original_size.y, frame_count, field_odd, state.pattern, state.exceptions);
    return state;
}

FamicomRaster famicom_raster_state_from_timing(vec2 original_size, vec2 source_size, vec2 output_size,
    vec4 geometry, vec4 storage, vec4 placement, vec4 pattern, ivec2 exceptions)
{
    FamicomRaster state;
    state.frame_width = geometry.z;
    state.data_length = storage.y;
    state.storage_width = storage.x;
    state.texture_fits = storage.z;
    state.clock_factor = geometry.w;
    state.active_placement = placement;
    state.pattern = pattern;
    state.exceptions = exceptions;
    state.texture_fits = storage.z > 0.5
        && contract_pixel_texture_fits(output_size, state.data_length, state.storage_width)
        && contract_pixel_texture_fits(source_size, state.data_length, state.storage_width) ? 1.0 : 0.0;
    return state;
}

bool famicom_raster_in_active_region(vec2 raster, float source_width, float frame_width,
    float clock_factor, vec4 active_placement, float left, int mode)
{
    int factor = max(int(floor(clock_factor + 0.5)), 1);
    int phase_step = int(floor(frame_width + 0.5)) % factor;
    float phase_clocks = mode == 0 ? float((int(raster.y) * phase_step) % factor) : 0.0;
    float source_x = (raster.x - left - phase_clocks) / float(factor);
    return source_x >= 0.0 && source_x < source_width
        && raster.y >= active_placement.y && raster.y < active_placement.y + active_placement.z;
}

bool famicom_raster_active(vec2 raster, float source_width, float frame_width, float clock_factor,
    vec4 active_placement, int mode, vec4 pattern, ivec2 exceptions)
{
    float left = active_placement.x;
    if (active_placement.w > 0.5) {
        float line_width = raster_pixel_line_range(frame_width, pattern, exceptions, raster.y).y;
        left = timing_profile_active_left(mode, line_width, source_width, clock_factor, left);
    }
    return famicom_raster_in_active_region(
        raster, source_width, frame_width, clock_factor, active_placement, left, mode);
}

bool famicom_raster_active_from_timing(vec2 raster, float source_width, float frame_width,
    float clock_factor, vec4 active_placement, float native_width, int mode,
    vec4 pattern, ivec2 exceptions)
{
    float left = active_placement.x;
    if (active_placement.w > 0.5) {
        float line_width = raster_pixel_line_range(frame_width, pattern, exceptions, raster.y).y;
        left = famicom_active_left(active_placement, line_width, native_width);
    }
    return famicom_raster_in_active_region(
        raster, source_width, frame_width, clock_factor, active_placement, left, mode);
}

#endif  // FAMICOM_RASTER_INC
