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
#pragma parameter DEBUG_SYS_CV_BANDLIMIT_HEADER " —— Debug Sys CV Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_CV_BANDLIMIT_BYPASS "System CV bandlimit bypass" 0.0 0.0 1.0 1.0

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-setup.inc"
#include "include/sys-bandlimit-filter.inc"
#include "include/contract-storage-api.inc"

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemSetupSize;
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
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D SystemSetup;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    vec2 setup_size = config.SystemSetupSize.xy;
    if (!cfetch_system_setup_sd_bandlimit_valid(SystemSetup, setup_size)
        || timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 geometry = cfetch_timing_frame_geometry(Timing);
    vec4 storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(header.x, header, geometry,
        storage, placement, pattern, exception_layout, cfetch_timing_raster_record(Timing));
    vec3 working_geometry = cfetch_timing_working_geometry(Timing).xyz;
    float output_width = cfetch_timing_working_width(Timing);
    if (!(output_width > 0.0) || isinf(output_width)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float input_length = max(timing.data_length, 1.0);
    float fits = timing.texture_fits
        * (contract_pixel_texture_fits(config.SourceSize.xy, input_length, timing.packed_width)
            && contract_pixel_texture_fits(config.OutputSize.xy, working_geometry.x, working_geometry.y) ? 1.0 : 0.0);
    vec4 filter_state = cfetch_system_setup_bandlimit(SystemSetup);
    GaussianFilter gfilt = GaussianFilter(filter_state.x, filter_state.y, filter_state.z, filter_state.w);
    float filter_type = cfetch_system_setup_filter_type(SystemSetup);
    bool bypass = false;

#ifdef OPTION_DEBUG
    bypass = config.SYS_CV_BANDLIMIT_BYPASS > 0.5;
#endif

    FragColor = sys_bandlimit_sample(
        Source, config.SourceSize.xy, vTexCoord * config.OutputSize.xy,
        timing.packed_width, working_geometry.y, input_length, working_geometry.x,
        timing.width, output_width, fits, gfilt, filter_type, true, bypass
    );
}
