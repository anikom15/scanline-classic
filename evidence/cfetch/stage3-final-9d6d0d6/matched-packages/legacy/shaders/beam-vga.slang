#version 450

// Filename: beam-vga.slang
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

#include "menus/parameters/zzz-vga-dsp.inc"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/dca-factory-geometry.inc"
#include "menus/parameters/cba-service-scanraster.inc"
#include "menus/parameters/caa-service-geometry.inc"
#include "menus/parameters/aca-user-pro.inc"

#include "include/beam-frame.inc"
#include "include/timing-selection.inc"

#pragma parameter DEBUG_BEAM_HEADER " —— Debug Beam —— " 0.0 0.0 0.0 0.0
#pragma parameter GEOMETRY_BYPASS "Bypass beam geometry" 0.0 0.0 1.0 1.0
#pragma parameter BEAM_FILTER_TYPE "Beam filter type (fast, accurate, bilinear)" 0.0 0.0 2.0 1.0

#define VGA_RATE_DOMAIN

layout(push_constant) uniform Push
{
    vec4 SourceSize;     // xy = input size in pixels
    vec4 OriginalSize;   // xy = input size in pixels
    float OriginalAspect;
    float VGA_OUTPUT_FS;
    float BEAM_FOCUS;
    float CORNER_CORRECTION;      // %
    float DEFLECTION_ANGLE; // degrees
    float MAGNETIC_CORRECTION;    // % (0..100)
    float TRAPEZOIDAL_CORRECTION; // %
    float UNDERSCAN;        // %
    float USER_H_POS;            // % (50 = center)
    float USER_H_SIZE;            // % (50 = 1.0)
    float USER_UNDERSCAN_TOGGLE; // toggle
    float USER_V_POS;            // % (50 = center)
    float USER_V_SIZE;            // % (50 = 1.0)
    float S_CORRECTION_H;   // %
    float S_CORRECTION_V;   // %
    float ASPECT;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    uint FrameCount;
    float BEAM_BLOOM;
} config;

#ifdef VGA_RATE_DOMAIN
#define DSP_WORKING_FS 0.0
#define DSP_OUTPUT_FS config.VGA_OUTPUT_FS
#else
#define DSP_WORKING_FS (DSP_SD_WORKING_FS / 1.0e6)
#define DSP_OUTPUT_FS (DSP_SD_OUTPUT_FS / 1.0e6)
#endif
#define BEAM_FOCUS config.BEAM_FOCUS
#define USER_H_SIZE config.USER_H_SIZE
#define USER_V_SIZE config.USER_V_SIZE
#define TRAPEZOIDAL_CORRECTION config.TRAPEZOIDAL_CORRECTION
#define CORNER_CORRECTION config.CORNER_CORRECTION
#define MAGNETIC_CORRECTION config.MAGNETIC_CORRECTION
#define USER_H_POS config.USER_H_POS
#define USER_V_POS config.USER_V_POS
#define USER_UNDERSCAN_TOGGLE config.USER_UNDERSCAN_TOGGLE
#define DEFLECTION_ANGLE config.DEFLECTION_ANGLE
#define UNDERSCAN config.UNDERSCAN
#define ASPECT config.ASPECT
#define S_CORRECTION_H config.S_CORRECTION_H
#define S_CORRECTION_V config.S_CORRECTION_V

layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
    float OriginalFPS;

#ifdef OPTION_DEBUG
    // Debug-only stage bypass / diagnostics controls
    float GEOMETRY_BYPASS;
    float BEAM_FILTER_TYPE;
#endif  // OPTION_DEBUG

} global;

#define BEAM_BLOOM config.BEAM_BLOOM

// Geometry macro bindings

#ifdef OPTION_DEBUG
#define GEOMETRY_BYPASS global.GEOMETRY_BYPASS
#define BEAM_FILTER_TYPE global.BEAM_FILTER_TYPE
#endif // OPTION_DEBUG

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float maskAR;
layout(location = 2) flat out float OriginalFrameWidth;
layout(location = 3) flat out float OriginalFrameHeight;
layout(location = 4) flat out float OriginalFullFrameHeight;
layout(location = 5) flat out float IsInterlaced;
layout(location = 6) flat out float OutputFrameWidth;
layout(location = 7) flat out float OutputFrameHeight;
layout(location = 8) flat out vec2 ActiveCenterOffset;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, global.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    beam_frame(mode, config.OriginalSize, config.SourceSize, config.FrameCount, config.FIELD_ODD,
        DSP_WORKING_FS, DSP_OUTPUT_FS, ASPECT, maskAR, OriginalFrameWidth, OriginalFrameHeight,
        OriginalFullFrameHeight, IsInterlaced, OutputFrameWidth, OutputFrameHeight, ActiveCenterOffset);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float maskAR;
layout(location = 2) flat in float OriginalFrameWidth;
layout(location = 3) flat in float OriginalFrameHeight;
layout(location = 4) flat in float OriginalFullFrameHeight;
layout(location = 5) flat in float IsInterlaced;
layout(location = 6) flat in float OutputFrameWidth;
layout(location = 7) flat in float OutputFrameHeight;
layout(location = 8) flat in vec2 ActiveCenterOffset;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    BeamGeometry geometry = BeamGeometry(
        DEFLECTION_ANGLE, MAGNETIC_CORRECTION, USER_H_SIZE, USER_V_SIZE,
        USER_H_POS, USER_V_POS, USER_UNDERSCAN_TOGGLE, UNDERSCAN,
        TRAPEZOIDAL_CORRECTION, CORNER_CORRECTION, S_CORRECTION_H, S_CORRECTION_V);
    float geometry_bypass = 0.0;
    float beam_filter_type = 0.0;
#ifdef OPTION_DEBUG
    geometry_bypass = GEOMETRY_BYPASS;
    beam_filter_type = BEAM_FILTER_TYPE;
#endif
    FragColor = beam_render(Source, config.SourceSize, config.OriginalSize, config.OriginalAspect,
        vTexCoord, maskAR, OriginalFrameWidth, OriginalFrameHeight, OriginalFullFrameHeight,
        IsInterlaced, OutputFrameWidth, OutputFrameHeight, ActiveCenterOffset,
        geometry, BEAM_BLOOM, BEAM_FOCUS, geometry_bypass, beam_filter_type);
}
