// Filename: display-beam-frame.inc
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
#include "cfetch-timing.inc"
#include "contract-sampling.inc"

#ifndef DISPLAY_BEAM_FRAME_INC
#define DISPLAY_BEAM_FRAME_INC

struct DisplayBeamFrame {
    float mask_aspect;
    float original_width;
    float original_height;
    float full_height;
    float interlaced;
    float output_width;
    float output_height;
    vec2 active_center;
};

DisplayBeamFrame display_beam_frame_from_timing(vec4 header, vec4 geometry,
    vec4 storage, vec4 placement, float output_width, float active_top,
    vec4 original_size, vec4 source_size, float aspect)
{
    DisplayBeamFrame frame;
    frame.mask_aspect = (aspect < 0.5) ? (4.0 / 3.0)
        : (aspect < 1.5) ? (16.0 / 9.0)
        : (aspect < 2.5) ? (5.0 / 4.0) : (16.0 / 10.0);
    frame.full_height = storage.w;
    frame.interlaced = geometry.x;
    frame.original_height = frame.interlaced > 0.5
        ? frame.full_height * 0.5 : header.w;
    float presentation_height = frame.interlaced > 0.5
        ? frame.full_height : frame.original_height;
    float scale = max(floor(source_size.y / max(presentation_height, 1.0)), 1.0);
    frame.output_width = output_width;
    frame.output_height = presentation_height * scale;
    frame.original_width = 1.0;
    frame.active_center = vec2(0.0);
    if (header.y > 0.0) {
        frame.original_width = header.z / geometry.w;
        frame.active_center = active_center_offset(header.z, frame.original_height,
            original_size.x, original_size.y, geometry.w, active_top,
            placement.x, frame.interlaced > 0.5);
    }
    return frame;
}

bool display_beam_frame_from_timing_texture(sampler2D timing, vec2 timing_size,
    vec4 original_size, vec2 source_size, float aspect, float output_fs,
    out DisplayBeamFrame frame)
{
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return false;
    vec4 header = texelFetch(timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout))
        return false;

    vec4 geometry = cfetch_timing_frame_geometry(timing);
    vec4 storage = cfetch_timing_frame_storage(timing);
    vec4 placement = cfetch_timing_active_placement(timing);
    vec4 sample_geometry = cfetch_timing_sample_geometry(timing);
    vec4 working_geometry = cfetch_timing_working_geometry(timing);
    vec4 signal = cfetch_timing_yc_signal(timing);
    float active_top = cfetch_timing_beam_active_top(timing);
    vec2 output_geometry = sample_geometry_from_values(signal.y, header.z,
        vec4(sample_geometry.x, working_geometry.z, sample_geometry.y, sample_geometry.z),
        output_fs);
    if (!(header.y >= 0.0 && header.y < 2147483648.0 && header.y == floor(header.y))
        || !(header.z > 0.0) || isinf(header.z)
        || !(header.w > 0.0) || isinf(header.w)
        || !(storage.w > 0.0) || isinf(storage.w)
        || !(geometry.x == 0.0 || geometry.x == 1.0)
        || !(geometry.w > 0.0) || isinf(geometry.w)
        || isnan(placement.x) || isinf(placement.x)
        || isnan(active_top) || isinf(active_top)
        || !(sample_geometry.x > 0.0) || !(sample_geometry.y > 0.0)
        || !(sample_geometry.z > 0.0) || any(isnan(sample_geometry))
        || any(isinf(sample_geometry)) || sample_geometry.w != 0.0
        || !(signal.y > 0.0) || isnan(signal.y) || isinf(signal.y)
        || !(output_fs >= 0.0) || isnan(output_fs) || isinf(output_fs)
        || !(output_geometry.x > 0.0) || !(output_geometry.y > 0.0)
        || any(isnan(output_geometry)) || any(isinf(output_geometry))
        || !(working_geometry.z > 0.0) || isinf(working_geometry.z)
        || !(original_size.x > 0.0) || isinf(original_size.x)
        || !(original_size.y > 0.0) || isinf(original_size.y)
        || !(source_size.y > 0.0) || isinf(source_size.y))
        return false;

    frame = display_beam_frame_from_timing(header, geometry, storage, placement,
        output_geometry.x, active_top, original_size, vec4(source_size, 0.0, 0.0), aspect);
    return true;
}

#endif  // DISPLAY_BEAM_FRAME_INC
