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

#include "menus/parameters/dca-factory-geometry.inc"
#include "menus/parameters/cba-service-scanraster.inc"
#include "menus/parameters/caa-service-geometry.inc"
#include "menus/parameters/aca-user-pro.inc"

#include "include/beam-render.inc"
#include "include/cfetch-display-beam-setup.inc"
#include "include/diagnostic.inc"

#pragma parameter DEBUG_BEAM_HEADER " —— Debug Beam —— " 0.0 0.0 0.0 0.0
#pragma parameter GEOMETRY_BYPASS "Bypass beam geometry" 0.0 0.0 1.0 1.0
#pragma parameter BEAM_FILTER_TYPE "Beam filter type (fast, accurate, bilinear)" 0.0 0.0 2.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;     // xy = input size in pixels
    vec4 DisplayBeamSetupSize;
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
    float BEAM_BLOOM;
#ifdef OPTION_DEBUG
    float GEOMETRY_BYPASS;
    float BEAM_FILTER_TYPE;
#endif  // OPTION_DEBUG
} config;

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
} global;

#define BEAM_BLOOM config.BEAM_BLOOM

// Geometry macro bindings

#ifdef OPTION_DEBUG
#define GEOMETRY_BYPASS config.GEOMETRY_BYPASS
#define BEAM_FILTER_TYPE config.BEAM_FILTER_TYPE
#endif // OPTION_DEBUG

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
layout(set = 0, binding = 2) uniform sampler2D DisplayBeamSetup;

void main()
{
    if (!cfetch_display_beam_setup_valid(DisplayBeamSetup, config.DisplayBeamSetupSize.xy)) {
        FragColor = diagnostic_nits(texture(Source, vTexCoord).a);
        return;
    }
    vec4 dimensions = cfetch_display_beam_setup_frame(DisplayBeamSetup);
    vec4 bout = cfetch_display_beam_setup_output(DisplayBeamSetup);
    vec2 active_center = cfetch_display_beam_setup_active_center(DisplayBeamSetup);
    float pixel_aspect = cfetch_display_beam_setup_pixel_aspect(DisplayBeamSetup);
    if (!(dimensions.y > 0.0) || any(isnan(dimensions)) || any(isinf(dimensions))
        || !(bout.x > 0.0) || !(bout.z > 0.0) || !(bout.w > 0.0)
        || any(isnan(bout)) || any(isinf(bout))
        || any(isnan(active_center)) || any(isinf(active_center))
        || !(pixel_aspect > 0.0) || isinf(pixel_aspect)) {
        FragColor = diagnostic_nits(texture(Source, vTexCoord).a);
        return;
    }
    float output_height = cfetch_display_beam_setup_output_height(
        DisplayBeamSetup, config.SourceSize.y);
    if (!(output_height > 0.0) || isnan(output_height) || isinf(output_height)) {
        FragColor = diagnostic_nits(texture(Source, vTexCoord).a);
        return;
    }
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
    FragColor = beam_render(Source, config.SourceSize, pixel_aspect,
        vTexCoord, abs(dFdy(vTexCoord.y)), dimensions.y, dimensions.z, dimensions.w, bout.x,
        bout.y, bout.z, output_height, active_center, geometry,
        BEAM_BLOOM, BEAM_FOCUS, geometry_bypass, beam_filter_type);
}
