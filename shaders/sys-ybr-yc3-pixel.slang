#version 450

// Filename: sys-ybr-yc3-pixel.slang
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
// Input: Y, B-Y, R-Y, and separate sync in alpha.
// Output: Y, modulated B-Y, modulated R-Y, and sync in alpha.

#pragma name SysYC3Pixel
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/fba-sys-encode.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/timing-properties.inc"
#include "include/region-select.inc"
#include "include/cfetch-timing.inc"
#include "include/sys-yc3-pixel-render.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_SYS_COMPONENT_YC_HEADER " —— Debug Sys component to YC Modulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SYS_COMPONENT_YC_BYPASS "Bypass Sys Y/C Modulator" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0


#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    float ENCODER_SETUP;
    float CARRIER_SHAPE;
    float REGION_SELECT_525;
#ifdef OPTION_DEBUG
    float DEBUG_SYS_COMPONENT_YC_BYPASS;
    float DEBUG_PAL;
#endif
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;


#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
    if (config.TimingSize.x < CFETCH_TIMING_MIN_WIDTH
        || config.TimingSize.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(config.TimingSize.xy, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 geometry = cfetch_timing_frame_geometry(Timing);
    vec4 storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, geometry,
        storage, placement, pattern, exception_layout);
    if (timing.texture_fits < 0.5 || timing.exceptions.y < 0 || timing.exceptions.y > 1) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    ivec2 exceptions = timing.exceptions;
    if (exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
        exceptions.x = 0;
    }
    vec4 signal = cfetch_timing_yc_signal(Timing);
    SysYC3PixelRenderParameters p;
    p.output_size = config.OutputSize.xy;
    p.frame_width = timing.width;
    p.data_length = max(timing.data_length, 1.0);
    p.storage_width = timing.packed_width;
    p.texture_fits = contract_pixel_texture_fits(p.output_size, p.data_length, p.storage_width) ? 1.0 : 0.0;
    p.phase = signal.x;
    p.fs = signal.y;
    p.fsc = signal.z;
    p.raster_pattern = timing.pattern;
    p.raster_exceptions = exceptions;
    p.pal = signal.w;
    p.encoder_setup = region_resolve_encoder_setup(config.ENCODER_SETUP,
        timing_profile_line_standard(int(header.y)), config.REGION_SELECT_525);
    p.carrier_shape = config.CARRIER_SHAPE;
#ifdef OPTION_DEBUG
    if (config.DEBUG_PAL > 0.5)
        p.pal = 1.0;
    p.bypass = config.DEBUG_SYS_COMPONENT_YC_BYPASS > 0.5;
#else
    p.bypass = false;
#endif
    FragColor = sys_yc3_pixel_render(Source, vTexCoord, p);
}
