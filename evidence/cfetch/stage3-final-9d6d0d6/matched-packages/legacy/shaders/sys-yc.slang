#version 450

// Filename: sys-yc.slang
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

#pragma name SysComponentYC
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/fba-sys-encode.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/fbd-sys-encode-noise.inc"
#include "menus/parameters/fbe-sys-encode-noise-cv.inc"

#include "include/common.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/region-select.inc"
#include "include/raster-mapping.inc"
#include "include/signal-standard.inc"
#include "include/sys-yc-frame.inc"
#include "include/sys-yc-modulate.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-selection.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_SYS_COMPONENT_YC_HEADER " —— Debug Sys component to YC Modulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SYS_COMPONENT_YC_BYPASS "Bypass Sys Y/C Modulator" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0

#define TIMING_PROFILE_MODE timingProfileMode

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    float PHASE_ZERO;
    float FIELD_ODD;

    float ENCODER_SETUP;
    float CARRIER_SHAPE;

    float SVIDEO;

    float YC_CARRIER_LEAKAGE;
    float YC_IQ_GAIN_IMBALANCE;
    float YC_IQ_PHASE_IMBALANCE;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float CV_DIFFERENTIAL_GAIN;
    float CV_DIFFERENTIAL_PHASE;

#ifdef OPTION_DEBUG
    float DEBUG_SYS_COMPONENT_YC_BYPASS;
    float DEBUG_PAL;
#endif
} config;

#define FIELD_ODD config.FIELD_ODD


#define ENCODER_SETUP region_resolve_encoder_setup(config.ENCODER_SETUP, config.OriginalFPS, config.REGION_SELECT_525)
#define CARRIER_SHAPE config.CARRIER_SHAPE
#ifdef OPTION_DEBUG
#define DEBUG_PAL_VALUE config.DEBUG_PAL
#else
#define DEBUG_PAL_VALUE 0.0
#endif

#define SVIDEO config.SVIDEO

#define YC_CARRIER_LEAKAGE config.YC_CARRIER_LEAKAGE
#define YC_IQ_GAIN_IMBALANCE config.YC_IQ_GAIN_IMBALANCE
#define YC_IQ_PHASE_IMBALANCE config.YC_IQ_PHASE_IMBALANCE

#ifdef OPTION_DEBUG
#define DEBUG_SYS_COMPONENT_YC_BYPASS config.DEBUG_SYS_COMPONENT_YC_BYPASS
#endif

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float FrameWidth;
layout(location = 3) flat out float DataLength;
layout(location = 4) flat out float InitialSubcarrierPhaseFrac;
layout(location = 5) flat out float Fs;
layout(location = 6) flat out float Fsc;
layout(location = 7) flat out float c_leakage;
layout(location = 8) flat out float g_iq;
layout(location = 9) flat out float p_iq;
layout(location = 10) flat out float StorageWidth;
layout(location = 11) flat out float TextureFits;
layout(location = 12) flat out vec4 vRasterPattern;
layout(location = 13) flat out float PalMode;
layout(location = 14) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;

    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        FIELD_ODD, vRasterPattern, vRasterExceptions);
    PalMode = signal_pal(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        FIELD_ODD, DEBUG_PAL_VALUE);
    SysYCFrame frame = sys_yc_frame(timingProfileMode, config.OriginalSize.xy,
        config.FrameCount, FIELD_ODD, config.PHASE_ZERO, false);
    FrameWidth = frame.width;
    DataLength = frame.data_length;
    StorageWidth = contract_pixel_packed_width(DataLength);
    TextureFits = contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth) ? 1.0 : 0.0;
    InitialSubcarrierPhaseFrac = frame.phase;
    Fs = frame.fs;
    Fsc = frame.fsc;
    c_leakage = pow(10.0, YC_CARRIER_LEAKAGE / 20.0);
    g_iq = pow(10.0, YC_IQ_GAIN_IMBALANCE / 20.0);
    p_iq = YC_IQ_PHASE_IMBALANCE * PI / 180.0;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float FrameWidth;
layout(location = 3) flat in float DataLength;
layout(location = 4) flat in float InitialSubcarrierPhaseFrac;
layout(location = 5) flat in float Fs;
layout(location = 6) flat in float Fsc;
layout(location = 7) flat in float c_leakage;
layout(location = 8) flat in float g_iq;
layout(location = 9) flat in float p_iq;
layout(location = 10) flat in float StorageWidth;
layout(location = 11) flat in float TextureFits;
layout(location = 12) flat in vec4 vRasterPattern;
layout(location = 13) flat in float PalMode;
layout(location = 14) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
    float storage_width = StorageWidth;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (DEBUG_SYS_COMPONENT_YC_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    if (isnan(InitialSubcarrierPhaseFrac) || isinf(InitialSubcarrierPhaseFrac)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }

    vec2 UV = vTexCoord * config.OutputSize.xy;
    float sample_x = floor(UV.x);
    float sample_y = floor(UV.y);

    if (sample_x >= storage_width) {
        FragColor = vec4(0.0);
        return;
    }

    float sample_index = sample_y * storage_width + sample_x;
    if (sample_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }

    vec4 rgbs = fetch_input_sample(Source, config.OutputSize.xy, sample_index, storage_width, ceil(DataLength) - 1.0);
    vec3 component = rgb_to_luma_chroma(rgbs.rgb);
    component.r += rgbs.a;

    vec2 raster;
    if (!raster_working_position(FrameWidth, vRasterPattern, vRasterExceptions, sample_index, raster)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 yc = modulate_sys_component_yc(
        component, sample_index, raster.y, Fsc, Fs, InitialSubcarrierPhaseFrac,
        c_leakage, g_iq, p_iq, config.CV_DIFFERENTIAL_GAIN / 100.0,
        config.CV_DIFFERENTIAL_PHASE, PalMode, ENCODER_SETUP, SVIDEO, CARRIER_SHAPE);
    FragColor = vec4(yc, 0.0, 0.0);
}
