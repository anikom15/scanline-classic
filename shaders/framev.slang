#version 450

// Filename: framev.slang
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
// Vertical zero-stuffing and interlace expansion for linear field signals.

#pragma name FrameV
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cba-service-scanraster.inc"
#include "menus/parameters/dba-factory-scanraster.inc"

#include "include/framev-render.inc"
#include "include/cfetch-timing.inc"

#pragma parameter DEBUG_FRAMEV_HEADER " —— Debug FrameV —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_ZERO_SCANLINE_BLANK_WEIGHT "Bypass scanlines" 0.0 0.0 1.0 1.0


layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    uint FrameCount;
    uint CurrentSubFrame;
    uint TotalSubFrames;
    float DOUBLE_REFRESH;
    float SCANLINE_BLANK_WEIGHT;
#ifdef OPTION_DEBUG
    float DEBUG_ZERO_SCANLINE_BLANK_WEIGHT;
#endif
} config;

#ifdef OPTION_DEBUG
#define SCANLINE_BLANK_WEIGHT (config.DEBUG_ZERO_SCANLINE_BLANK_WEIGHT > 0.5 ? 0.0 : config.SCANLINE_BLANK_WEIGHT)
#else
#define SCANLINE_BLANK_WEIGHT config.SCANLINE_BLANK_WEIGHT
#endif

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
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D CRTLinearFeedback;
layout(set = 0, binding = 3) uniform sampler2D Timing;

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
    vec4 rates = cfetch_timing_field_rates(Timing);
    if (!(header.y >= 0.0 && header.y < 2147483648.0 && header.y == floor(header.y))
        || !(header.w > 0.0) || isinf(header.w)
        || !(storage.w > 0.0) || isinf(storage.w)
        || !(geometry.x == 0.0 || geometry.x == 1.0)
        || (header.y > 0.0 && !(geometry.y == 0.0 || geometry.y == 1.0))
        || rates.z != 1.0 || !(rates.x > 0.0) || isinf(rates.x)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float field = header.y == 0.0 ? float(config.FrameCount) : geometry.y;
    FrameVState state = framev_state(header.w, storage.w, geometry.x, field, rates.x,
        config.OutputSize.y, config.DOUBLE_REFRESH, config.CurrentSubFrame, config.TotalSubFrames);
    float output_x = floor(vTexCoord.x * config.OutputSize.x);
    float output_y = floor(vTexCoord.y * config.OutputSize.y);
    bool has_subframes = config.TotalSubFrames > 1u;
    vec3 color = framev_sample(Source, CRTLinearFeedback, config.SourceSize, output_x, output_y,
        state, has_subframes, SCANLINE_BLANK_WEIGHT);
    FragColor = vec4(color, framev_average_gain(state, has_subframes, SCANLINE_BLANK_WEIGHT));
}
