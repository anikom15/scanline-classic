#version 450

// Filename: beam.slang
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

#pragma name CRTBeam
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/dca-factory-geometry.inc"
#include "menus/parameters/cba-service-scanraster.inc"
#include "menus/parameters/caa-service-geometry.inc"
#include "menus/parameters/aca-user-pro.inc"

#define FRAMEH_STATE_DATA_ONLY

#include "include/beam-render.inc"
#include "include/display-output-width.inc"
#include "include/timing-send.inc"

#pragma parameter DEBUG_BEAM_HEADER " —— Debug Beam —— " 0.0 0.0 0.0 0.0
#pragma parameter GEOMETRY_BYPASS "Bypass beam geometry" 0.0 0.0 1.0 1.0
#pragma parameter BEAM_FILTER_TYPE "Beam filter type (fast, accurate, bilinear)" 0.0 0.0 2.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OriginalSize;
    float OriginalAspect;
    float BEAM_FOCUS;
    float CORNER_CORRECTION;
    float DEFLECTION_ANGLE;
    float MAGNETIC_CORRECTION;
    float TRAPEZOIDAL_CORRECTION;
    float UNDERSCAN;
    float USER_H_POS;
    float USER_H_SIZE;
    float USER_UNDERSCAN_TOGGLE;
    float USER_V_POS;
    float USER_V_SIZE;
    float S_CORRECTION_H;
    float S_CORRECTION_V;
    float ASPECT;
    float BEAM_BLOOM;
#ifdef OPTION_DEBUG
    float GEOMETRY_BYPASS;
    float BEAM_FILTER_TYPE;
#endif
} config;

layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

struct BeamFrame {
    float mask_aspect;
    float original_width;
    float original_height;
    float full_height;
    float interlaced;
    float output_width;
    float output_height;
    vec2 active_center;
};

BeamFrame beam_frame_from_timing(vec4 header, vec4 geometry, vec4 storage,
    vec4 placement, double working_width, float active_top, vec4 original_size,
    vec4 source_size, float aspect)
{
    BeamFrame frame;
    frame.mask_aspect = (aspect < 0.5) ? (4.0 / 3.0)
        : (aspect < 1.5) ? (16.0 / 9.0)
        : (aspect < 2.5) ? (5.0 / 4.0) : (16.0 / 10.0);
    frame.full_height = storage.w;
    frame.interlaced = geometry.x;
    frame.original_height = frame.interlaced > 0.5 ? frame.full_height * 0.5 : header.w;
    float presentation_height = frame.interlaced > 0.5 ? frame.full_height : frame.original_height;
    float scale = max(floor(source_size.y / max(presentation_height, 1.0)), 1.0);
    frame.output_width = float(display_component_output_width(working_width));
    frame.output_height = presentation_height * scale;
    frame.original_width = 1.0;
    frame.active_center = vec2(0.0);
    if (header.y > 0.0) {
        frame.original_width = header.z / geometry.w;
        frame.active_center = active_center_offset(header.z, frame.original_height,
            original_size.x, original_size.y, geometry.w, active_top, placement.x, frame.interlaced > 0.5);
    }
    return frame;
}

bool beam_valid_width_chunk(float value)
{
    return value >= 0.0 && value <= 65535.0 && value == floor(value);
}

void main()
{
    if (!timing_send_valid(Timing, vec2(textureSize(Timing, 0)))) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 geometry = texelFetch(Timing, ivec2(1, 0), 0);
    vec4 storage = texelFetch(Timing, ivec2(2, 0), 0);
    vec4 placement = texelFetch(Timing, ivec2(3, 0), 0);
    vec4 chunks = texelFetch(Timing, ivec2(8, 0), 0);
    float active_top = timing_send_beam_active_top(Timing);
    if (!(header.y >= 0.0 && header.y < 2147483648.0 && header.y == floor(header.y))
        || !(header.z > 0.0) || isinf(header.z)
        || !(header.w > 0.0) || isinf(header.w)
        || !(storage.w > 0.0) || isinf(storage.w)
        || !(geometry.x == 0.0 || geometry.x == 1.0)
        || !(geometry.w > 0.0) || isinf(geometry.w)
        || isnan(placement.x) || isinf(placement.x) || isnan(active_top) || isinf(active_top)
        || !beam_valid_width_chunk(chunks.x) || !beam_valid_width_chunk(chunks.y)
        || !beam_valid_width_chunk(chunks.z) || !beam_valid_width_chunk(chunks.w)
        || timing_send_working_geometry(Timing).z != DSP_SD_WORKING_FS) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    double working_width = timing_send_decode_double(chunks);
    if (!(working_width > 0.0lf) || isinf(working_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    BeamFrame frame = beam_frame_from_timing(header, geometry, storage, placement,
        working_width, active_top, config.OriginalSize, config.SourceSize, config.ASPECT);
    BeamGeometry beam = BeamGeometry(config.DEFLECTION_ANGLE, config.MAGNETIC_CORRECTION,
        config.USER_H_SIZE, config.USER_V_SIZE, config.USER_H_POS, config.USER_V_POS,
        config.USER_UNDERSCAN_TOGGLE, config.UNDERSCAN, config.TRAPEZOIDAL_CORRECTION,
        config.CORNER_CORRECTION, config.S_CORRECTION_H, config.S_CORRECTION_V);
    float geometry_bypass = 0.0;
    float beam_filter_type = 0.0;
#ifdef OPTION_DEBUG
    geometry_bypass = config.GEOMETRY_BYPASS;
    beam_filter_type = config.BEAM_FILTER_TYPE;
#endif
    FragColor = beam_render(Source, config.SourceSize, config.OriginalSize, config.OriginalAspect,
        vTexCoord, frame.mask_aspect, frame.original_width, frame.original_height, frame.full_height,
        frame.interlaced, frame.output_width, frame.output_height, frame.active_center, beam,
        config.BEAM_BLOOM, config.BEAM_FOCUS, geometry_bypass, beam_filter_type);
}
