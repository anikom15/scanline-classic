#version 450

// Filename: display-clamp-rgb-vga.slang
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
// Correct the independent RGB and sync DC offsets in a pixel-clock field.

#pragma name DisplayClampRGBVGA
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

// get_frameh_state is not used by these passes, so it is left out.
#define FRAMEH_STATE_DATA_ONLY
#include "include/clamp-timing.inc"
#include "include/clamp-render.inc"

// Debug section header in the parameter menu.
#pragma parameter DEBUG_CLAMP_RGB_HEADER " —— Debug RGB Clamp —— " 0.0 0.0 0.0 0.0
// Debug bypass: 1 returns the stored sample unchanged.
#pragma parameter CLAMP_RGB_BYPASS "Bypass RGB clamp" 0.0 0.0 1.0 1.0
// Debug: taps per line used for the clamp reference.
#pragma parameter CLAMP_RGB_HORIZONTAL_SAMPLES "Horizontal samples" 16.0 1.0 32.0 1.0

// Push constants: sizes of the source, output and clamp setup, frame counter,
// and the debug bypass and sample count when enabled.
layout(push_constant) uniform Push
{
    vec4 ClampInputSize;
    vec4 OutputSize;
    vec4 DisplayClampSetupSize;
    uint FrameCount;
#ifdef OPTION_DEBUG
    float CLAMP_RGB_BYPASS;
    float CLAMP_RGB_HORIZONTAL_SAMPLES;
#endif  // OPTION_DEBUG
} config;

// Uniform block: model-view-projection matrix for the vertex stage.
layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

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
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
// Texture coordinate from the vertex stage.
layout(location = 0) in vec2 vTexCoord;
// Output: the clamped sample.
layout(location = 0) out vec4 FragColor;
// Input: packed RGBA samples in pixel-clock order to be clamped.
layout(set = 0, binding = 1) uniform sampler2D ClampInput;
// Clamp setup texture: window and raster parameters from the setup send.
layout(set = 0, binding = 2) uniform sampler2D DisplayClampSetup;

// Fragment stage: removes the clamp reference from the sampled signal.
void main()
{
#ifdef OPTION_DEBUG
    // Debug bypass: a texel passthrough. It reads no setup and checks nothing, so it
    // runs before the setup read; the texel is clamped to the texture.
    if (config.CLAMP_RGB_BYPASS > 0.5) {
        ivec2 texel = clamp(ivec2(vTexCoord * config.ClampInputSize.xy), ivec2(0),
            textureSize(ClampInput, 0) - ivec2(1));
        FragColor = texelFetch(ClampInput, texel, 0);
        return;
    }
#endif  // OPTION_DEBUG
    float horizontal_count = 16.0;

#ifdef OPTION_DEBUG
    horizontal_count = clamp_horizontal_count(config.CLAMP_RGB_HORIZONTAL_SAMPLES);
#endif  // OPTION_DEBUG

    ClampState state;
    DSPStorage storage;
    if (!clamp_read_setup(DisplayClampSetup, config.DisplayClampSetupSize.xy,
        config.ClampInputSize.xy, config.OutputSize.xy, state, storage)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    FragColor = clamp_sample(
        ClampInput, state, storage, vTexCoord * config.OutputSize.xy,
        config.FrameCount, horizontal_count, true);
}
