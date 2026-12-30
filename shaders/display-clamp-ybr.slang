#version 450

// Filename: display-clamp-ybr.slang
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
// Remove the luma, B-Y and R-Y DC offsets in one pass; alpha passes through.

#pragma name DisplayClampYBR
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

// Debug section header in the parameter menu.
#pragma parameter DEBUG_CLAMP_YBR_HEADER " —— Debug YBR Clamp —— " 0.0 0.0 0.0 0.0
// Debug bypass: 1 returns the stored sample unchanged.
#pragma parameter CLAMP_YBR_BYPASS "Bypass YBR clamp" 0.0 0.0 1.0 1.0
// Debug: taps per line used for the clamp reference.
#pragma parameter CLAMP_YBR_HORIZONTAL_SAMPLES "Horizontal samples" 16.0 1.0 32.0 1.0

#define FRAMEH_STATE_DATA_ONLY
#include "include/clamp-timing.inc"
#include "include/clamp-render.inc"

#include "include/mvp-ubo.inc"

// Push constants: source, output and clamp setup sizes, frame counter,
// and the debug bypass and sample count when enabled.
layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 DisplayClampSetupSize;
    uint FrameCount;
#ifdef OPTION_DEBUG
    float CLAMP_YBR_BYPASS;
    float CLAMP_YBR_HORIZONTAL_SAMPLES;
#endif
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;


#pragma stage vertex
// Vertex position from the quad geometry.
layout(location = 0) in vec4 Position;
// Texture coordinate from the quad geometry.
layout(location = 1) in vec2 TexCoord;
// Texture coordinate passed to the fragment stage.
layout(location = 0) out vec2 vTexCoord;

// Vertex stage: transforms the quad and passes the texture coordinate.
void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;
}

#pragma stage fragment
// Texture coordinate from the vertex stage.
layout(location = 0) in vec2 vTexCoord;
// Output: the clamped YBR sample; alpha unchanged.
layout(location = 0) out vec4 FragColor;
// Input: demodulated YBR samples (Y in R, B-Y in G, R-Y in B).
layout(set = 0, binding = 1) uniform sampler2D Source;
// Clamp setup texture: window and raster parameters from the setup send.
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;

// Fragment stage: removes the luma, B-Y and R-Y clamp references in one pass.
void main()
{
#ifdef OPTION_DEBUG
    // Debug bypass: a texel passthrough. It reads no setup and checks nothing, so it
    // runs before the setup read; the texel is clamped to the texture.
    if (config.CLAMP_YBR_BYPASS > 0.5) {
        ivec2 texel = clamp(ivec2(vTexCoord * config.SourceSize.xy), ivec2(0),
            textureSize(Source, 0) - ivec2(1));
        FragColor = texelFetch(Source, texel, 0);
        return;
    }
#endif  // OPTION_DEBUG
    ClampState state;
    DSPStorage storage;
    if (!clamp_read_setup(DisplayClampSetup, config.DisplayClampSetupSize.xy,
        config.SourceSize.xy, config.OutputSize.xy, state, storage)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float horizontal_count = 16.0;
#ifdef OPTION_DEBUG
    horizontal_count = clamp_horizontal_count(config.CLAMP_YBR_HORIZONTAL_SAMPLES);
#endif
    FragColor = clamp_ybr_sample(Source, state, storage, vTexCoord * config.OutputSize.xy,
        config.FrameCount, horizontal_count, false);
}
