#version 450

// Filename: noise-trace.slang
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

#pragma name NoiseTrace
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/iaa-noise-trace.inc"
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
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

#include "include/noise-frame.inc"
#include "include/noise-render.inc"
#include "include/noise-render-debug.inc"
#include "include/cfetch-timing.inc"
#include "include/timing-properties.inc"
#include "include/contract-timing.inc"
#include "include/contract-phase.inc"
#include "include/timing-selection.inc"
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
    float TRACE_NOISE_FEEDBACK_DB;
    float TRACE_NOISE_XTALK_DB;
    uint FrameCount;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float TRACE_LAYOUT;
    float PHASE_ZERO;
#ifdef OPTION_DEBUG
    float TRACE_NOISE_BYPASS;
    float TRACE_NOISE_VIEW_MAG_DELTAV;
    float TRACE_NOISE_MAG_DELTAV_MIP_LOD;
    float TRACE_NOISE_EXP;
    float TRACE_NOISE_SAMPLING;
#endif
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

struct NoiseTxRxState
{
    float frame_width;
    float data_length;
    float storage_width;
    float texture_fits;
    float max_lod;
    float fs;
    float fsc;
    float initial_subcarrier_phase_frac;
};

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out NoiseTxRxState vNoiseState;
layout(location = 11) flat out vec4 vRasterPattern;
layout(location = 12) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vNoiseState.frame_width = 0.0;
    vNoiseState.data_length = 1.0;
    vNoiseState.storage_width = 1.0;
    vNoiseState.texture_fits = 1.0;
    vNoiseState.max_lod = 0.0;
    vNoiseState.fs = 0.0;
    vNoiseState.fsc = 0.0;
    vNoiseState.initial_subcarrier_phase_frac = 0.0;
    vRasterPattern = vec4(0.0);
    vRasterExceptions = ivec2(0);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in NoiseTxRxState vNoiseState;
layout(location = 11) flat in vec4 vRasterPattern;
layout(location = 12) flat in ivec2 vRasterExceptions;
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
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 geometry = cfetch_timing_frame_geometry(Timing);
    vec4 storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, geometry,
        storage, placement, pattern, exception_layout);
    ivec2 exceptions = timing.exceptions;
    if (exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
        exceptions.x = 0;
    }
    vec4 yc = cfetch_timing_yc_signal(Timing);
    float fs = yc.y;
    float fsc = yc.z;
    float texture_fits = contract_pixel_texture_fits(
        config.SourceSize.xy, timing.data_length, timing.packed_width)
        && contract_pixel_texture_fits(config.OutputSize.xy, timing.data_length, timing.packed_width) ? 1.0 : 0.0;
    float max_lod = float(dyadic_max_lod(int(timing.data_length), OPTION_XTALK_SAMPLE_COUNT));

    NoiseRenderParameters p;
    p.frame = NoiseFrame(timing.width, timing.data_length,
        timing.packed_width, texture_fits, max_lod);
    p.trace_state = NoiseTraceSampling(config.SourceSize.xy, timing.packed_width,
        timing.data_length, config.TRACE_LAYOUT, fs, fsc, yc.x);
    p.output_size = config.OutputSize.xy;
    p.raster_pattern = pattern;
    p.raster_exceptions = exceptions;
    p.carrier_present = 1.0;
    p.feedback_db = config.TRACE_NOISE_FEEDBACK_DB;
    p.crosstalk_db = config.TRACE_NOISE_XTALK_DB;
    p.awgn_sigma = 0.0;
    p.frame_count = 0u;
    p.current_subframe = 0u;
    p.total_subframes = 0u;
    p.stream = NOISE_STREAM_DSP;
    p.sample_count = OPTION_XTALK_SAMPLE_COUNT;
    p.pixel_domain = true;
    p.trace = true;
    p.iq = false;
    p.check_carrier = false;
#ifdef OPTION_DEBUG
    NoiseRenderDebugParameters noise_debug;
    noise_debug.bypass = config.TRACE_NOISE_BYPASS;
    noise_debug.view_delta = config.TRACE_NOISE_VIEW_MAG_DELTAV;
    noise_debug.debug_lod = config.TRACE_NOISE_MAG_DELTAV_MIP_LOD;
    noise_debug.sampling = config.TRACE_NOISE_SAMPLING;
    noise_debug.exponent = config.TRACE_NOISE_EXP;
    noise_debug.gain = 1.0;
    FragColor = noise_render_debug(Source, vTexCoord, p, noise_debug);
#else
    FragColor = noise_render(Source, vTexCoord, p);
#endif
}
