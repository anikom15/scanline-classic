#version 450

// Filename: sys-bandlimit-vga.slang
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
#pragma name SysRGBBandlimit
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"
#pragma parameter DEBUG_SYS_BANDLIMIT_HEADER " —— Debug Sys Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_RGB_BANDLIMIT_BYPASS "System RGB bandlimit bypass" 0.0 0.0 1.0 1.0

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/sys-bandlimit-filter.inc"
#include "include/cfetch-timing.inc"
#include "include/contract-storage-api.inc"
#include "include/contract-sampling.inc"
#include "include/cfetch-system-setup.inc"

layout(push_constant) uniform Push
{
    vec4 SystemInputSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemSetupSize;
#ifdef OPTION_DEBUG
    float SYS_RGB_BANDLIMIT_BYPASS;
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
layout(set = 0, binding = 2) uniform sampler2D SystemInput;
layout(set = 0, binding = 3) uniform sampler2D Timing;
layout(set = 0, binding = 4) uniform sampler2D SystemSetup;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    if (!cfetch_system_setup_vga_bandlimit_valid(SystemSetup, config.SystemSetupSize.xy)
        || timing_size.x < CFETCH_TIMING_1015_WIDTH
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
    vec4 storage = cfetch_timing_frame_storage(Timing);
    float native_rate = cfetch_timing_yc_signal(Timing).y;
    if (!(storage.x > 0.0) || !(storage.y > 0.0)
        || !(native_rate > 0.0) || isinf(native_rate)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float fits = contract_pixel_texture_fits(config.SystemInputSize.xy, storage.y, storage.x)
        && contract_pixel_texture_fits(config.OutputSize.xy, storage.y, storage.x) ? 1.0 : 0.0;
    vec4 filter_state = cfetch_system_setup_bandlimit_vga(SystemSetup);
    GaussianFilter gfilt = GaussianFilter(
        filter_state.x, filter_state.y, filter_state.z, filter_state.w);
    float filter_type = cfetch_system_setup_filter_type(SystemSetup);
    bool bypass = false;
#ifdef OPTION_DEBUG
    bypass = config.SYS_RGB_BANDLIMIT_BYPASS > 0.5;
#endif

    FragColor = sys_bandlimit_sample(SystemInput, config.SystemInputSize.xy,
        vTexCoord * config.OutputSize.xy,
        storage.x, storage.x, storage.y, storage.y,
        header.z, header.z, fits, gfilt, filter_type,
        false, bypass);
}
