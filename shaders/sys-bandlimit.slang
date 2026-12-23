#version 450

// Filename: sys-bandlimit.slang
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
#pragma name SysRGBBandlimit
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"
#pragma parameter DEBUG_SYS_BANDLIMIT_HEADER " —— Debug Sys Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_RGB_BANDLIMIT_BYPASS "System RGB bandlimit bypass" 0.0 0.0 1.0 1.0

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/haa-sys-bandlimit.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/contract.inc"
#include "include/frame-width-transport.inc"
#include "include/timing-profiles.inc"
#include "include/sys-bandlimit-filter.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float PHASE_ZERO;
    float SYS_FILTER_ATTEN;
    float COMPENSATE_SINC_ROLLOFF;
    float SYS_FILTER_TYPE;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
#ifdef OPTION_DEBUG
    float SYS_RGB_BANDLIMIT_BYPASS;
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
layout(location = 2) flat out float InputPackedWidth;
layout(location = 3) flat out GaussianFilter gfilt;
layout(location = 9) flat out float InputDataLength;
layout(location = 10) flat out float OutputDataLength;
layout(location = 11) flat out vec3 OutputFrameWidthParts;
layout(location = 12) flat out float InputTextureFits;
layout(location = 13) flat out float OutputPackedWidth;
layout(location = 14) flat out float InputFrameWidth;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);

    float PixelClock = contract_pixel_clock(timingProfileMode);


    float BaseFrameWidth = contract_frame_width(timingProfileMode);
    InputFrameWidth = BaseFrameWidth;

    float InputFrameHeight = timing_profile_v_freq(timingProfileMode, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, 59.94);

    float WorkingSampleRate = contract_working_sample_rate(timingProfileMode, (DSP_SD_WORKING_FS / 1.0e6));


    double OutputFrameWidth = contract_working_frame_width(timingProfileMode, (DSP_SD_WORKING_FS / 1.0e6));
    OutputFrameWidthParts = frame_width_pack(OutputFrameWidth);
    InputDataLength = max(contract_profile_storage_length(timingProfileMode, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, BaseFrameWidth,
        contract_data_length(BaseFrameWidth, InputFrameHeight)), 1.0);
    OutputDataLength = max(contract_profile_storage_length(timingProfileMode, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, OutputFrameWidth,
        contract_data_length(OutputFrameWidth, InputFrameHeight)), 1.0);
    InputPackedWidth = contract_pixel_packed_width(InputDataLength);
    OutputPackedWidth = contract_pixel_packed_width(OutputDataLength);
    InputTextureFits = contract_pixel_texture_fits(config.SourceSize.xy, InputDataLength, InputPackedWidth) &&
        contract_pixel_texture_fits(config.OutputSize.xy, OutputDataLength, OutputPackedWidth) ? 1.0 : 0.0;


    sys_bandlimit_design(PixelClock, WorkingSampleRate, config.SYS_FILTER_ATTEN,
        config.COMPENSATE_SINC_ROLLOFF, config.SYS_FILTER_TYPE, gfilt);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 2) flat in float InputPackedWidth;
layout(location = 3) flat in GaussianFilter gfilt;
layout(location = 9) flat in float InputDataLength;
layout(location = 10) flat in float OutputDataLength;
layout(location = 11) flat in vec3 OutputFrameWidthParts;
layout(location = 12) flat in float InputTextureFits;
layout(location = 13) flat in float OutputPackedWidth;
layout(location = 14) flat in float InputFrameWidth;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    bool bypass = false;

#ifdef OPTION_DEBUG
    bypass = config.SYS_RGB_BANDLIMIT_BYPASS > 0.5;
#endif

    FragColor = sys_bandlimit_sample(
        Source, config.SourceSize.xy, vTexCoord * config.OutputSize.xy,
        InputPackedWidth, OutputPackedWidth, InputDataLength, OutputDataLength,
        InputFrameWidth, frame_width_unpack(OutputFrameWidthParts), InputTextureFits, gfilt, config.SYS_FILTER_TYPE,
        false, bypass
    );
}
