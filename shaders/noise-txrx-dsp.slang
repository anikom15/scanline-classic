#version 450

// Filename: noise-txrx-dsp.slang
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

#pragma name NoiseTxRx
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/eba-noise-txrx.inc"

#pragma parameter DEBUG_TRACE_NOISE_HEADER " —— Debug Trace Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter TRACE_NOISE_BYPASS "Bypass trace noise" 0.0 0.0 1.0 1.0
#pragma parameter TRACE_NOISE_VIEW_MAG_DELTAV "View trace signed DeltaV" 0.0 0.0 1.0 1.0
#pragma parameter TRACE_NOISE_MAG_DELTAV_MIP_LOD "Trace DeltaV stage LOD" 0.0 0.0 20.0 1.0
#pragma parameter TRACE_NOISE_EXP "Trace noise exponent" 1.0 1.0 10.0 0.1
#pragma parameter TRACE_NOISE_SAMPLING "Trace DeltaV shaping (fixed, uniform, triangular)" 0.0 0.0 2.0 1.0
#pragma parameter DEBUG_RGB_NOISE_HEADER " —— Debug Tx/Rx Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter TXRX_NOISE_BYPASS "Bypass Tx/Rx noise" 0.0 0.0 1.0 1.0
#pragma parameter TXRX_NOISE_VIEW_MAG_DELTAV "View signed DeltaV" 0.0 0.0 1.0 1.0
#pragma parameter TXRX_NOISE_MAG_DELTAV_MIP_LOD "DeltaV stage LOD" 0.0 0.0 20.0 1.0
#pragma parameter TXRX_NOISE_GAIN "Tx/Rx Noise Gain" 1.0 1.0 10.0 0.1
#pragma parameter TXRX_NOISE_SAMPLING "DeltaV sampling (fixed, uniform, triangular)" 2.0 0.0 2.0 1.0

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-setup.inc"
#include "include/noise-render.inc"
#include "include/noise-render-debug.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"

#ifndef OPTION_XTALK_SAMPLE_COUNT
#define OPTION_XTALK_SAMPLE_COUNT 11
#endif
#if OPTION_XTALK_SAMPLE_COUNT < 1 || OPTION_XTALK_SAMPLE_COUNT > 21
#error OPTION_XTALK_SAMPLE_COUNT must be between 1 and 21
#endif

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemSetupSize;
    float TXRX_NOISE_FEEDBACK_DB;
    float TXRX_NOISE_XTALK_DB;
    float TXRX_NOISE_AWGN_DB;
    uint FrameCount;
    uint CurrentSubFrame;
    uint TotalSubFrames;
#ifdef OPTION_DEBUG
    float TXRX_NOISE_BYPASS;
    float TXRX_NOISE_VIEW_MAG_DELTAV;
    float TXRX_NOISE_MAG_DELTAV_MIP_LOD;
    float TXRX_NOISE_GAIN;
    float TXRX_NOISE_SAMPLING;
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
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D SystemSetup;

NoiseFrame noise_txrx_frame_from_timing(
    float width, vec3 geometry, float max_lod, vec2 source_size, vec2 output_size)
{
    NoiseFrame frame;
    frame.frame_width = width;
    frame.data_length = geometry.x;
    frame.storage_width = geometry.y;
    frame.texture_fits = contract_pixel_texture_fits(source_size, frame.data_length, frame.storage_width)
        && contract_pixel_texture_fits(output_size, frame.data_length, frame.storage_width) ? 1.0 : 0.0;
    frame.max_lod = max_lod;
    return frame;
}

void main()
{
    if (config.TimingSize.x < CFETCH_TIMING_1015_WIDTH
        || config.TimingSize.y != CFETCH_TIMING_HEIGHT
        || !cfetch_system_setup_noise_valid(SystemSetup, config.SystemSetupSize.xy)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(config.TimingSize.xy, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 frame_geometry = cfetch_timing_frame_geometry(Timing);
    vec4 frame_storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 raster_pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, frame_geometry,
        frame_storage, placement, raster_pattern, exception_layout);
    vec3 geometry = cfetch_timing_working_geometry(Timing).xyz;
    float width = cfetch_timing_working_width(Timing);
    float max_lod = cfetch_system_setup_noise_max_lod(SystemSetup);
    if (timing.mode < 0 || timing.exceptions.y < 0 || timing.exceptions.y > 1
        || !(width > 0.0) || isinf(width)
        || !(geometry.x >= 1.0) || geometry.x >= 2147483648.0 || isnan(geometry.x)
        || !(geometry.y > 0.0) || isinf(geometry.y)
        || !(max_lod >= 0.0) || max_lod > float(OPTION_XTALK_SAMPLE_COUNT - 1) || floor(max_lod) != max_lod) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    ivec2 exceptions = timing.exceptions;
    if (exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
        exceptions.x = 0;
    }
    float sc_hz = cfetch_timing_yc_signal(Timing).z;
    float carrier_present = isnan(sc_hz) || isinf(sc_hz) || sc_hz < 0.0
        ? uintBitsToFloat(0x7fc00000u) : (sc_hz == 0.0 ? 0.0 : 1.0);
    NoiseRenderParameters p;
    p.frame = noise_txrx_frame_from_timing(
        width, geometry, max_lod, config.SourceSize.xy, config.OutputSize.xy);
    p.trace_state = NoiseTraceSampling(config.SourceSize.xy, p.frame.storage_width,
        p.frame.data_length, 0.0, 0.0, 0.0, 0.0);
    p.output_size = config.OutputSize.xy;
    p.raster_pattern = timing.pattern;
    p.raster_exceptions = exceptions;
    p.carrier_present = carrier_present;
    p.feedback_db = config.TXRX_NOISE_FEEDBACK_DB;
    p.crosstalk_db = config.TXRX_NOISE_XTALK_DB;
    p.awgn_sigma = db_to_linear(config.TXRX_NOISE_AWGN_DB);
    p.frame_count = config.FrameCount;
    p.current_subframe = config.CurrentSubFrame;
    p.total_subframes = config.TotalSubFrames;
    p.stream = NOISE_STREAM_DSP;
    p.sample_count = OPTION_XTALK_SAMPLE_COUNT;
    p.pixel_domain = false;
    p.trace = false;
    p.iq = false;
    p.check_carrier = true;
#ifdef OPTION_DEBUG
    NoiseRenderDebugParameters noise_debug;
    noise_debug.bypass = config.TXRX_NOISE_BYPASS;
    noise_debug.view_delta = config.TXRX_NOISE_VIEW_MAG_DELTAV;
    noise_debug.debug_lod = config.TXRX_NOISE_MAG_DELTAV_MIP_LOD;
    noise_debug.sampling = config.TXRX_NOISE_SAMPLING;
    noise_debug.exponent = 1.0;
    noise_debug.gain = config.TXRX_NOISE_GAIN;
    FragColor = noise_render_debug(Source, vTexCoord, p, noise_debug);
#else
    FragColor = noise_render(Source, vTexCoord, p);
#endif
}
