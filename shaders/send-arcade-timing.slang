#version 450

// Filename: send-arcade-timing.slang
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

// Arcade General timing send. It derives the timing from the source size, OriginalAspectRotated and
// OriginalFPS, and writes the same 1016 Timing layout as send-timing.slang. It is the one pass
// that reads OriginalFPS; the plan is doc/JAMMA_TIMING.md. OriginalFPS sets the estimated line count
// and the refinement target. The published field rate and pixel clock are modeled from the exact
// pixel clock, so the field rate can differ from OriginalFPS in the last decimal places; see
// doc/jamma/timing-refinement-plan.md.

#pragma name Timing
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/mab-sys-arcade.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/common.inc"

// The send needs the FrameH state's values, not its lookup function.
#define FRAMEH_STATE_DATA_ONLY
#include "include/arcade-send.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 OutputSize;
    // Aspect of the unrotated raster; OriginalAspect is inverted for vertical games.
    float OriginalAspectRotated;
    float OriginalFPS;
    uint FrameCount;
    uint TotalSubFrames;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float ARCADE_MONITOR;
    float ARCADE_INTERLACE;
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

void main()
{
    ArcadeSend send;
    // The one verdict. A false verdict writes zero to every texel, so the version check fails.
    if (!arcade_send_derive(config.OriginalSize.xy, config.OriginalAspectRotated, config.OriginalFPS,
            config.FrameCount, config.FIELD_ODD, config.TotalSubFrames, config.ARCADE_MONITOR,
            config.ARCADE_INTERLACE, config.TIMING_MODE, config.TIMING_PROFILE, send)) {
        FragColor = vec4(0.0);
        return;
    }

    // Arcade General has no line exceptions and no Famicom gate, so records 11 and later are zero.
    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record >= 11) {
        FragColor = vec4(0.0);
    } else if (record == 7) {
        FragColor = send.yc;
    } else if (record == 8) {
        FragColor = send.sample_geometry;
    } else if (record == 9) {
        FragColor = send.working_geometry;
    } else if (record == 10) {
        FragColor = vec4(send.field_rate, 1.0, 1.0);
    } else {
        FragColor = timing_send_frameh_record(send.frame, send.sync, ivec2(0), record);
        if (record == 6)
            FragColor.zw = send.porch_top;
    }
}
