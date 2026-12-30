#version 450

// Filename: legacy-noise-dac.slang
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
#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#pragma parameter DEBUG_DAC_NOISE_HEADER " —— Debug DAC Noise —— " 0.0 0.0 0.0 0.0
#pragma parameter DAC_NOISE_BYPASS "Bypass DAC noise" 0.0 0.0 1.0 1.0

#include "include/common.inc"
#include "include/decibel.inc"
#include "include/random.inc"
#include "include/dsp.inc"
#include "include/subframe.inc"
#include "include/raster-mapping.inc"
#include "include/noise-dac-render.inc"
#include "include/timing-properties.inc"
#include "include/contract-timing.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-selection.inc"
#include "include/timing-raster.inc"

#define TIMING_PROFILE_MODE timingProfileMode

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float DAC_NOISE_AWGN_DB;
    float DAC_NOISE_JITTER_UI;
    float FIELD_ODD;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
#ifdef OPTION_DEBUG
    float DAC_NOISE_BYPASS;
#endif
} config;

#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD, 59.94)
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
layout(location = 1) flat out NoiseDACState vNoiseState;
layout(location = 6) flat out vec4 vRasterPattern;
layout(location = 7) flat out ivec2 vRasterExceptions;

// Derive field dimensions and packed storage for the selected timing profile;
// texture_fits indicates whether both source and output have sufficient space.
NoiseDACState compute_noise_state(int timingProfileMode)
{
    NoiseDACState state;

    state.frame_width = contract_frame_width(TIMING_PROFILE_MODE);
    state.frame_height = V_FREQ;
    state.data_length = max(contract_profile_storage_length(TIMING_PROFILE_MODE, config.OriginalSize.y,
        config.FrameCount, config.FIELD_ODD, state.frame_width), 1.0);
    state.packed_width = contract_pixel_packed_width(state.data_length);
    state.texture_fits = contract_pixel_texture_fits(config.OutputSize.xy, state.data_length, state.packed_width) &&
        contract_pixel_texture_fits(config.SourceSize.xy, state.data_length, state.packed_width) ? 1.0 : 0.0;

    return state;
}

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int timingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    timing_profile_raster_descriptor(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        config.FIELD_ODD, vRasterPattern, vRasterExceptions);
    vNoiseState = compute_noise_state(timingProfileMode);
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in NoiseDACState vNoiseState;
layout(location = 6) flat in vec4 vRasterPattern;
layout(location = 7) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

void main()
{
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
