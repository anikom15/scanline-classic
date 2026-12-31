#version 450

// Filename: sys-ybr-yc.slang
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
#include "menus/parameters/fbd-sys-encode-noise.inc"
#include "menus/parameters/fbe-sys-encode-noise-cv.inc"

#include "include/common.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/region-select.inc"
#include "include/raster-mapping.inc"
#include "include/sys-yc-frame.inc"
#include "include/sys-yc-modulate.inc"
#include "include/contract-storage-api.inc"
#include "include/cfetch-timing.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_SYS_COMPONENT_YC_HEADER " —— Debug Sys component to YC Modulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_SYS_COMPONENT_YC_BYPASS "Bypass Sys Y/C Modulator" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    float OriginalFPS;

    float ENCODER_SETUP;
    float CARRIER_SHAPE;

    float SVIDEO;

    float YC_CARRIER_LEAKAGE;
    float YC_IQ_GAIN_IMBALANCE;
    float YC_IQ_PHASE_IMBALANCE;
    float REGION_SELECT_525;
    float CV_DIFFERENTIAL_GAIN;
    float CV_DIFFERENTIAL_PHASE;

#ifdef OPTION_DEBUG
    float DEBUG_SYS_COMPONENT_YC_BYPASS;
    float DEBUG_PAL;
#endif
} config;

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
layout(location = 1) flat out vec3 vModulation;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vModulation = vec3(pow(10.0, YC_CARRIER_LEAKAGE / 20.0),
        pow(10.0, YC_IQ_GAIN_IMBALANCE / 20.0), YC_IQ_PHASE_IMBALANCE * PI / 180.0);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in vec3 vModulation;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 sample_geometry = cfetch_timing_sample_geometry(Timing);
    vec4 working_geometry = cfetch_timing_working_geometry(Timing);
    vec4 signal = cfetch_timing_yc_signal(Timing);
    SysYCFrame frame = sys_yc_frame_from_timing(
        sample_geometry, working_geometry, signal);
    if (!(frame.width > 0.0) || !(frame.data_length >= 1.0)
        || !(frame.fs > 0.0) || isinf(frame.fs)
        || !(frame.fsc >= 0.0) || isinf(frame.fsc)
        || isnan(frame.phase) || isinf(frame.phase)
        || isnan(signal.w) || isinf(signal.w)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float storage_width = contract_pixel_packed_width(frame.data_length);
    if (!contract_pixel_texture_fits(config.SourceSize.xy, frame.data_length, storage_width)
        || !contract_pixel_texture_fits(config.OutputSize.xy, frame.data_length, storage_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 raster_pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header,
        cfetch_timing_frame_geometry(Timing), cfetch_timing_frame_storage(Timing),
        cfetch_timing_active_placement(Timing), raster_pattern, exception_layout);
    ivec2 raster_exceptions = timing.exceptions;
    if (raster_exceptions.y < 0 || raster_exceptions.y > 1
        || (raster_exceptions.y == 1 && raster_exceptions.x < 0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (raster_exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
        raster_exceptions.x = 0;
    }
    float pal_mode = DEBUG_PAL_VALUE > 0.5 ? 1.0 : signal.w;

#ifdef OPTION_DEBUG
    if (DEBUG_SYS_COMPONENT_YC_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    vec2 UV = vTexCoord * config.OutputSize.xy;
    float sample_x = floor(UV.x);
    float sample_y = floor(UV.y);

    if (sample_x >= storage_width) {
        FragColor = vec4(0.0);
        return;
    }
    float sample_index = sample_y * storage_width + sample_x;
    if (sample_index >= frame.data_length) {
        FragColor = vec4(0.0);
        return;
    }
    vec3 component = fetch_input_sample(
        Source, config.SourceSize.xy, sample_index, storage_width,
        ceil(frame.data_length) - 1.0).rgb;

    vec2 raster;
    if (!raster_working_position(frame.width, raster_pattern, raster_exceptions, sample_index, raster)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec2 yc = modulate_sys_component_yc(
        component, sample_index, raster.y, frame.fsc, frame.fs, frame.phase,
        vModulation.x, vModulation.y, vModulation.z, config.CV_DIFFERENTIAL_GAIN / 100.0,
        config.CV_DIFFERENTIAL_PHASE, pal_mode, ENCODER_SETUP, SVIDEO, CARRIER_SHAPE);
    vec2 cv = vec2(yc.r + yc.g, 0.0);
    FragColor = vec4(mix(cv, yc, SVIDEO), 0.0, 0.0);
}
