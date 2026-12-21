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

#include "include/display-rgb-filter.inc"
#include "include/frame-width-transport.inc"

#pragma parameter DEBUG_DISPLAY_RGB_BANDLIMIT_HEADER " —— Debug Display RGB Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_RGB_FILTER_BYPASS "Bypass display RGB filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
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
layout(location = 2) flat out KaiserFilter kfilt;
layout(location = 8) flat out float OutputFrameHeight;
layout(location = 9) flat out float InputDataLength;
layout(location = 10) flat out float OutputDataLength;
layout(location = 11) flat out vec3 InputFrameWidthParts;
layout(location = 12) flat out vec3 OutputFrameWidthParts;
layout(location = 16) flat out float InputPackedWidth;
layout(location = 17) flat out float InputTextureFits;
layout(location = 18) flat out float BaseFrameWidthOut;
layout(location = 13) flat out float DeskewSampleRatio;
layout(location = 14) flat out float LineCarryClocksOut;
layout(location = 15) flat out float ClockFactorOut;
layout(location = 19) flat out vec4 vRasterPattern;
layout(location = 20) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(
        config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS,
        config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE
    );
    double InputFrameWidth;
    double OutputFrameWidth;
    display_rgb_frame(
        mode, config.OriginalSize, config.SourceSize, config.OutputSize,
        config.FrameCount, config.FIELD_ODD, 0.0, config.VGA_OUTPUT_FS, true,
        config.DISPLAY_CUTOFF, config.DISPLAY_STOPBAND, kfilt, OutputFrameHeight,
        InputDataLength, OutputDataLength, InputFrameWidth, OutputFrameWidth, InputPackedWidth,
        InputTextureFits, BaseFrameWidthOut, DeskewSampleRatio, LineCarryClocksOut, ClockFactorOut,
        vRasterPattern, vRasterExceptions
    );
    InputFrameWidthParts = frame_width_pack(InputFrameWidth);
    OutputFrameWidthParts = frame_width_pack(OutputFrameWidth);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 2) flat in KaiserFilter kfilt;
layout(location = 8) flat in float OutputFrameHeight;
layout(location = 9) flat in float InputDataLength;
layout(location = 10) flat in float OutputDataLength;
layout(location = 11) flat in vec3 InputFrameWidthParts;
layout(location = 12) flat in vec3 OutputFrameWidthParts;
layout(location = 16) flat in float InputPackedWidth;
layout(location = 17) flat in float InputTextureFits;
layout(location = 18) flat in float BaseFrameWidthOut;
layout(location = 13) flat in float DeskewSampleRatio;
layout(location = 14) flat in float LineCarryClocksOut;
layout(location = 15) flat in float ClockFactorOut;
layout(location = 19) flat in vec4 vRasterPattern;
layout(location = 20) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    float filter_bypass = 0.0;
    float deskew_bypass = 0.0;

#ifdef OPTION_DEBUG
    filter_bypass = config.DISPLAY_RGB_FILTER_BYPASS;
    deskew_bypass = config.DESKEW_BYPASS;
#endif

    FragColor = display_rgb_sample(
        Source, config.SourceSize.xy, vTexCoord * config.OutputSize.xy,
        kfilt, OutputFrameHeight, InputDataLength, OutputDataLength,
        frame_width_unpack(InputFrameWidthParts), frame_width_unpack(OutputFrameWidthParts),
        InputPackedWidth, InputTextureFits, BaseFrameWidthOut,
        DeskewSampleRatio, LineCarryClocksOut, ClockFactorOut, vRasterPattern, vRasterExceptions,
        filter_bypass, deskew_bypass
    );
}
