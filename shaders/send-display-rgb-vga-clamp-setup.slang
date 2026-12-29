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

layout(push_constant) uniform Push
{
    vec4 TimingSize;
#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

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
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Timing;

void main()
{
    ClampState state;
    int mode;
    ivec2 raster_exception;
    if (!display_clamp_setup_from_timing(Timing, config.TimingSize.xy, true,
        state, mode, raster_exception)) {
        FragColor = vec4(0.0);
        return;
    }

    FragColor = display_clamp_setup_record(state, mode, raster_exception,
        int(vTexCoord.x * CFETCH_DISPLAY_CLAMP_SETUP_WIDTH));
}
