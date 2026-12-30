#version 450

// Filename: sys-bandlimit-cv.slang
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

#pragma name SysCVBandlimit
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/haa-sys-bandlimit.inc"
#pragma parameter DEBUG_SYS_CV_BANDLIMIT_HEADER " —— Debug Sys CV Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_CV_BANDLIMIT_BYPASS "System CV bandlimit bypass" 0.0 0.0 1.0 1.0

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/timing-send.inc"
#include "include/system-setup.inc"
#include "include/sys-bandlimit-filter.inc"
#include "include/contract-storage-api.inc"

layout(push_constant) uniform Push
{
    vec4 SumSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemSetupSize;
    float SYS_FILTER_TYPE;
#ifdef OPTION_DEBUG
    float SYS_CV_BANDLIMIT_BYPASS;
#endif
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
layout(set = 0, binding = 1) uniform sampler2D Sum;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D SystemSetup;

void main()
{
    if (!system_setup_valid(SystemSetup, config.SystemSetupSize.xy)
        || !timing_send_valid(Timing, config.TimingSize.xy)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    FrameHState empty = FrameHState(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        vec4(0.0), 0, vec4(0.0), ivec2(0));
    FrameHState timing = timing_send_read_frameh(Timing, config.TimingSize.xy, empty);
    vec3 geometry = timing_send_working_geometry(Timing);
    float output_width = timing_send_working_width(Timing);
    if (!(output_width > 0.0) || isinf(output_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float input_length = max(timing.data_length, 1.0);
    float fits = timing.texture_fits
        * (contract_pixel_texture_fits(config.SumSize.xy, input_length, timing.packed_width)
            && contract_pixel_texture_fits(config.OutputSize.xy, geometry.x, geometry.y) ? 1.0 : 0.0);
    vec4 filter_state = system_setup_bandlimit(SystemSetup);
    GaussianFilter gfilt = GaussianFilter(filter_state.x, filter_state.y, filter_state.z, filter_state.w);
    bool bypass = false;

#ifdef OPTION_DEBUG
    bypass = config.SYS_CV_BANDLIMIT_BYPASS > 0.5;
#endif

    FragColor = sys_bandlimit_sample(
        Sum, config.SumSize.xy, vTexCoord * config.OutputSize.xy,
        timing.packed_width, geometry.y, input_length, geometry.x,
        timing.width, output_width, fits, gfilt, config.SYS_FILTER_TYPE, true, bypass
    );
}
