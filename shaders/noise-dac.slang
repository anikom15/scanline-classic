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
#include "include/noise-dac-setup.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"
#include "include/diagnostic.inc"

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

void main()
{
    NoiseDACRenderParameters p;
    if (!noise_dac_read_timing(Timing, config.TimingSize.xy,
            config.SourceSize.xy, config.OutputSize.xy, p)) {
        FragColor = diagnostic_rgb(texture(Source, vTexCoord).a);
        return;
    }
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
