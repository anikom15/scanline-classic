#version 450

// Filename: send-display-rgb-vga-clamp-setup.slang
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

#pragma name DisplayClampSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "include/common.inc"
#include "include/cfetch-display-clamp-setup.inc"
#include "include/display-clamp-setup.inc"

#include "include/mvp-ubo.inc"

// Push constants: size of the Timing texture, and the MVP matrix in the non-compatible
// UBO layout.
layout(push_constant) uniform Push
{
    vec4 TimingSize;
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
// Output: one clamp setup record per texel.
layout(location = 0) out vec4 FragColor;
// Timing texture: the frame's timing state, read by the setup send.
layout(set = 0, binding = 1) uniform sampler2D Timing;

// Fragment stage: writes the clamp setup record for this texel's column, in the native pixel domain.
void main()
{
    FragColor = display_clamp_setup_render(Timing, config.TimingSize.xy, true, vTexCoord.x);
}
