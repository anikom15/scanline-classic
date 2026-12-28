#version 450

// Filename: noise-dac.slang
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
// DAC-stage RGB and sync noise injection in the pixel-clock domain
// ------------------------------------------------------
// Input: RGB and sync voltages
// Output: RGB and sync voltages
//
// Covered effects:
//  - blue-noise-like DAC noise
//  - sample jitter / phase noise

#pragma name NoiseDAC
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/jaa-noise-dac.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/cfetch-timing.inc"
#include "include/noise-dac-render.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_DAC_NOISE_HEADER " —— Debug DAC Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter DAC_NOISE_BYPASS "Bypass DAC noise" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    uint FrameCount;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float DAC_NOISE_AWGN_DB;
    float DAC_NOISE_JITTER_UI;
#ifdef OPTION_DEBUG
    float DAC_NOISE_BYPASS;
#endif
} config;

#define CURRENT_SUBFRAME config.CurrentSubFrame
#define TOTAL_SUBFRAMES config.TotalSubFrames
#define DAC_NOISE_AWGN_DB config.DAC_NOISE_AWGN_DB
#define DAC_NOISE_JITTER_UI config.DAC_NOISE_JITTER_UI

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#ifdef OPTION_DEBUG
#define DAC_NOISE_BYPASS config.DAC_NOISE_BYPASS
#endif  // OPTION_DEBUG

struct NoiseDACState {
    float frame_width;
    float frame_height;
    float data_length;
    float packed_width;
    float texture_fits;
};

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

NoiseDACState noise_dac_state_from_timing(FrameHState timing, vec2 source_size, vec2 output_size)
{
    NoiseDACState state;
    state.frame_width = timing.width;
    state.frame_height = timing.height;
    state.data_length = max(timing.data_length, 1.0);
    state.packed_width = timing.packed_width;
    state.texture_fits = timing.texture_fits
        * (timing.exceptions.y >= 0 && timing.exceptions.y <= 1
            && contract_pixel_texture_fits(source_size, state.data_length, state.packed_width)
            && contract_pixel_texture_fits(output_size, state.data_length, state.packed_width) ? 1.0 : 0.0);
    return state;
}

NoiseDACState vNoiseState;
vec4 vRasterPattern;
ivec2 vRasterExceptions;

void noise_dac_read_timing()
{
    vNoiseState.texture_fits = 0.0;
    if (config.TimingSize.x < CFETCH_TIMING_1015_WIDTH
        || config.TimingSize.y != CFETCH_TIMING_HEIGHT)
        return;
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(config.TimingSize.xy, header.x, exception_layout))
        return;
    vec4 geometry = cfetch_timing_frame_geometry(Timing);
    vec4 storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, geometry,
        storage, placement, pattern, exception_layout);
    vNoiseState = noise_dac_state_from_timing(timing, config.SourceSize.xy, config.OutputSize.xy);
    vRasterPattern = timing.pattern;
    vRasterExceptions = timing.exceptions;
    if (vRasterExceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, header.x);
        vRasterExceptions.x = 0;
    }
}

void main()
{
    noise_dac_read_timing();
    if (vNoiseState.texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    NoiseDACRenderParameters p;
    p.source_size = config.SourceSize.xy;
    p.output_size = config.OutputSize.xy;
    p.frame_width = vNoiseState.frame_width;
    p.data_length = vNoiseState.data_length;
    p.packed_width = vNoiseState.packed_width;
    p.texture_fits = vNoiseState.texture_fits;
    p.raster_pattern = vRasterPattern;
    p.raster_exceptions = vRasterExceptions;
    p.frame_count = config.FrameCount;
    p.current_subframe = CURRENT_SUBFRAME;
    p.total_subframes = TOTAL_SUBFRAMES;
    p.noise_db = DAC_NOISE_AWGN_DB;
    p.jitter_ui = DAC_NOISE_JITTER_UI;
#ifdef OPTION_DEBUG
    p.bypass = DAC_NOISE_BYPASS > 0.5;
#else
    p.bypass = false;
#endif  // OPTION_DEBUG
    FragColor = noise_dac_render(Source, vTexCoord, p);
}
