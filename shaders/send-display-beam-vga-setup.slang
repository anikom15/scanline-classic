#version 450

// Filename: send-display-beam-vga-setup.slang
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

#pragma name DisplayBeamSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/dca-factory-geometry.inc"
#include "menus/parameters/zzz-vga-dsp.inc"

#include "include/common.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-display-beam-setup.inc"
#include "include/display-beam-frame.inc"

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    vec4 TimingSize;
    float ASPECT;
    // Core display aspect; fallback for timings without a real dot clock.
    float OriginalAspectRotated;
    float VGA_OUTPUT_FS;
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
    DisplayBeamFrame frame;
    if (!display_beam_frame_from_timing_texture(Timing, config.TimingSize.xy,
        config.OriginalSize, config.ASPECT, config.VGA_OUTPUT_FS,
        config.OriginalAspectRotated, frame)) {
        FragColor = vec4(0.0);
        return;
    }
    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record == 0)
        FragColor = vec4(CFETCH_DISPLAY_BEAM_SETUP_VERSION, frame.mask_aspect,
            frame.original_width, frame.original_height);
    else if (record == 1)
        FragColor = vec4(frame.full_height, frame.interlaced,
            frame.output_width, frame.output_height);
    else if (record == 2)
        FragColor = vec4(frame.active_center, frame.pixel_aspect, 0.0);
    else
        FragColor = vec4(0.0);
}
