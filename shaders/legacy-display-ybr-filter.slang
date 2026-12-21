#version 450

// Filename: legacy-display-ybr-filter.slang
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
// Display-side S-Video decoder II, filter
// ---------------------------------------
// Input: Real YBR voltage
// Output: Real RGB voltage
//
// Implements a polyphase decimator with Kaiser-windowed sinc low-pass prototypes,
// following the same sample-domain resampling model as `display-rgb.slang`.
// Separate filter designs are used for luma (Y) and chroma (C), based on the
// corresponding cutoff and stopband parameters in `cea-service-video.inc`.
//
// After resampling/filtering in the YBR domain, component gain/bias are
// applied, the signal is decoded to RGB, and the final RGB amplifier plus
// blue-only toggle are applied.

#pragma name DisplayYBRFilter
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cea-service-video.inc"
#include "menus/parameters/cca-service-rgb-amp.inc"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/aca-user-pro.inc"
#include "menus/parameters/aba-user-video.inc"

#include "include/color.inc"
#include "include/filter-taps.inc"
#include "include/display-component-frame.inc"
#include "include/contract.inc"
#include "include/frame-width-transport.inc"
#include "include/display-ybr-filter.inc"

#pragma parameter DEBUG_DISPLAY_SVIDEO_FILTER_HEADER " —— Debug Display S-Video Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_COMPONENT_BYPASS "Bypass display S-Video stage" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_COMPONENT_FILTER_BYPASS "Bypass display S-Video filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float DISPLAY_CUTOFF_Y;
    float DISPLAY_CUTOFF_BR;
    float DISPLAY_STOPBAND_Y;
    float DISPLAY_STOPBAND_BR;
    float USER_BLUE_ONLY;

    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float USER_MONOCHROME;
#ifdef OPTION_DEBUG
    float DISPLAY_COMPONENT_FILTER_BYPASS;
    float DISPLAY_COMPONENT_BYPASS;
    float DESKEW_BYPASS;
#endif
} config;

#define DISPLAY_CUTOFF_Y config.DISPLAY_CUTOFF_Y
#define DISPLAY_CUTOFF_BR config.DISPLAY_CUTOFF_BR
#define DISPLAY_STOPBAND_Y config.DISPLAY_STOPBAND_Y
#define DISPLAY_STOPBAND_BR config.DISPLAY_STOPBAND_BR
#define USER_BLUE_ONLY config.USER_BLUE_ONLY

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;

} global;

#ifdef OPTION_DEBUG
#define DISPLAY_COMPONENT_FILTER_BYPASS config.DISPLAY_COMPONENT_FILTER_BYPASS
#define DISPLAY_COMPONENT_BYPASS config.DISPLAY_COMPONENT_BYPASS
#define DESKEW_BYPASS config.DESKEW_BYPASS
#endif  // OPTION_DEBUG

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 2) flat out KaiserFilter yfilt;
layout(location = 7) flat out KaiserFilter cfilt;
layout(location = 12) flat out float OutputFrameHeight;
layout(location = 13) flat out float InputDataLength;
layout(location = 14) flat out float OutputDataLength;
layout(location = 15) flat out vec3 InputFrameWidthParts;
layout(location = 16) flat out vec3 OutputFrameWidthParts;
layout(location = 17) flat out float DeskewSampleRatio;
layout(location = 18) flat out float LineCarryClocksOut;
layout(location = 19) flat out float ClockFactorOut;
layout(location = 20) flat out float InputPackedWidth;
layout(location = 21) flat out float InputTextureFits;
layout(location = 22) flat out float BaseFrameWidthOut;
layout(location = 23) flat out vec4 vRasterPattern;
layout(location = 24) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    vec3 componentGain;
    vec3 componentBias;
    double InputFrameWidth;
    double OutputFrameWidth;
    display_component_frame(
        timingProfileMode, config.OriginalSize, config.SourceSize, config.OutputSize,
        config.FrameCount, config.FIELD_ODD, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625,
        DISPLAY_CUTOFF_Y, DISPLAY_STOPBAND_Y, DISPLAY_CUTOFF_BR, DISPLAY_STOPBAND_BR,
        0.0, 0.0, 0.0, 0.0, false,
        yfilt, cfilt, OutputFrameHeight, InputDataLength, OutputDataLength,
        InputFrameWidth, OutputFrameWidth, componentGain, componentBias, DeskewSampleRatio,
        LineCarryClocksOut, ClockFactorOut, InputPackedWidth, InputTextureFits,
        BaseFrameWidthOut, vRasterPattern, vRasterExceptions
    );
    InputFrameWidthParts = frame_width_pack(InputFrameWidth);
    OutputFrameWidthParts = frame_width_pack(OutputFrameWidth);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 2) flat in KaiserFilter yfilt;
layout(location = 7) flat in KaiserFilter cfilt;
layout(location = 12) flat in float OutputFrameHeight;
layout(location = 13) flat in float InputDataLength;
layout(location = 14) flat in float OutputDataLength;
layout(location = 15) flat in vec3 InputFrameWidthParts;
layout(location = 16) flat in vec3 OutputFrameWidthParts;
layout(location = 17) flat in float DeskewSampleRatio;
layout(location = 18) flat in float LineCarryClocksOut;
layout(location = 19) flat in float ClockFactorOut;
layout(location = 20) flat in float InputPackedWidth;
layout(location = 21) flat in float InputTextureFits;
layout(location = 22) flat in float BaseFrameWidthOut;
layout(location = 23) flat in vec4 vRasterPattern;
layout(location = 24) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    float component_bypass = 0.0;
    float filter_bypass = 0.0;
    float deskew_bypass = 0.0;
#ifdef OPTION_DEBUG
    component_bypass = DISPLAY_COMPONENT_BYPASS;
    filter_bypass = DISPLAY_COMPONENT_FILTER_BYPASS;
    deskew_bypass = DESKEW_BYPASS;
#endif
    FragColor = display_component_sample(
        Source, config.SourceSize.xy, vTexCoord * config.OutputSize.xy,
        yfilt, cfilt, OutputFrameHeight, InputDataLength, OutputDataLength,
        frame_width_unpack(InputFrameWidthParts), frame_width_unpack(OutputFrameWidthParts),
        vec3(1.0), vec3(0.0), DeskewSampleRatio,
        LineCarryClocksOut, ClockFactorOut, InputPackedWidth, InputTextureFits, BaseFrameWidthOut,
        vRasterPattern, vRasterExceptions, RGB_TO_Y_601, false, true,
        config.USER_MONOCHROME, component_bypass, filter_bypass, deskew_bypass
    );
}
