#version 450

// Filename: display-rgb-vga-filter.slang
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
#pragma name DisplayRGBBandlimitFIR
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/aca-user-pro.inc"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/cca-service-rgb-amp.inc"
#include "menus/parameters/ccb-service-rgb-filter.inc"
#include "menus/parameters/ada-user-input-common.inc"
#include "menus/parameters/zzz-vga-dsp.inc"

#include "include/cfetch-timing.inc"
#include "include/cfetch-display-rgb-filter-setup.inc"
#include "include/display-rgb-filter.inc"

#pragma parameter DEBUG_DISPLAY_RGB_BANDLIMIT_HEADER " —— Debug Display RGB Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_RGB_FILTER_BYPASS "Bypass display RGB filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 RGBFilterInputSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 FilterSetupSize;
    float OriginalFPS;
    uint FrameCount;

    float VGA_OUTPUT_FS;

    float DISPLAY_CUTOFF;
    float DISPLAY_STOPBAND;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;

#ifdef OPTION_DEBUG
    float DISPLAY_RGB_FILTER_BYPASS;
    float DESKEW_BYPASS;
#endif

} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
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
layout(set = 0, binding = 2) uniform sampler2D RGBFilterInput;
layout(set = 0, binding = 3) uniform sampler2D Timing;
layout(set = 0, binding = 4) uniform sampler2D FilterSetup;

void main()
{
    KaiserFilter kfilt;
    if (!cfetch_display_rgb_filter_setup_valid(
        FilterSetup, config.FilterSetupSize.xy, true)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 filter_design = cfetch_display_rgb_filter_setup_design(FilterSetup);
    const float tap_capacity = CFETCH_DISPLAY_RGB_FILTER_SETUP_WIDTH
        - float(CFETCH_DISPLAY_RGB_FILTER_SETUP_TAP_START);
    if (!(filter_design.y >= 1.0 && filter_design.y <= tap_capacity)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    kfilt.fc_norm = filter_design.x;
    kfilt.taps = filter_design.y;
    kfilt.beta = filter_design.z;
    kfilt.gain = filter_design.w;
    kfilt.Delta = cfetch_display_rgb_filter_setup_delta(FilterSetup);
    float OutputFrameHeight;
    float InputDataLength;
    float OutputDataLength;
    float InputFrameWidth;
    float OutputFrameWidth;
    float InputPackedWidth;
    float InputTextureFits;
    float BaseFrameWidthOut;
    float DeskewSampleRatio;
    float LineCarryClocksOut;
    float ClockFactorOut;
    vec4 vRasterPattern;
    ivec2 vRasterExceptions;
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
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
    if (timing.exceptions.y == 1 && timing.exceptions.x >= 0)
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
    vec4 sample_geometry = cfetch_timing_sample_geometry(Timing);
    vec4 working_geometry = cfetch_timing_working_geometry(Timing);
    vec4 yc_signal = cfetch_timing_yc_signal(Timing);
    vec2 vga_output_geometry = sample_geometry_from_values(
        yc_signal.y, timing.width, vec4(sample_geometry.x, working_geometry.z,
            sample_geometry.y, sample_geometry.z), config.VGA_OUTPUT_FS);
    vec4 vga_geometry = vec4(timing.width, vga_output_geometry.x,
        vga_output_geometry.y, sample_geometry.w);
    display_rgb_frame_from_timing(
        timing, config.RGBFilterInputSize, config.OutputSize, vga_geometry,
        working_geometry, yc_signal, config.VGA_OUTPUT_FS, true, kfilt,
        OutputFrameHeight,
        InputDataLength, OutputDataLength, InputFrameWidth, OutputFrameWidth, InputPackedWidth,
        InputTextureFits, BaseFrameWidthOut, DeskewSampleRatio, LineCarryClocksOut, ClockFactorOut,
        vRasterPattern, vRasterExceptions);
    float filter_bypass = 0.0;
    float deskew_bypass = 0.0;

#ifdef OPTION_DEBUG
    filter_bypass = config.DISPLAY_RGB_FILTER_BYPASS;
    deskew_bypass = config.DESKEW_BYPASS;
#endif

    FragColor = display_rgb_sample(
        RGBFilterInput, FilterSetup, true, config.RGBFilterInputSize.xy, vTexCoord * config.OutputSize.xy,
        kfilt, OutputFrameHeight, InputDataLength, OutputDataLength,
        InputFrameWidth, OutputFrameWidth,
        InputPackedWidth, InputTextureFits, BaseFrameWidthOut,
        DeskewSampleRatio, LineCarryClocksOut, ClockFactorOut, vRasterPattern, vRasterExceptions,
        true, filter_bypass, deskew_bypass
    );
}
