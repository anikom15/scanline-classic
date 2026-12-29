#version 450

// Filename: send-system-setup.slang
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

#pragma name SystemSetup
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/haa-sys-bandlimit.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/dsp.inc"
#include "include/frameh-state.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-setup.inc"
#include "include/sys-bandlimit-filter.inc"

#ifndef OPTION_XTALK_SAMPLE_COUNT
#define OPTION_XTALK_SAMPLE_COUNT 11
#endif
#if OPTION_XTALK_SAMPLE_COUNT < 1 || OPTION_XTALK_SAMPLE_COUNT > 21
#error OPTION_XTALK_SAMPLE_COUNT must be between 1 and 21
#endif

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 TimingSize;
    vec4 OutputSize;
    float SYS_FILTER_ATTEN;
    float COMPENSATE_SINC_ROLLOFF;
    float SYS_FILTER_TYPE;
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
    if (config.TimingSize.x < CFETCH_TIMING_1015_WIDTH
        || config.TimingSize.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 timing_header = cfetch_timing_header(Timing);
    vec4 timing_layout = timing_header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(config.TimingSize.xy, timing_header.x, timing_layout)) {
        FragColor = vec4(0.0);
        return;
    }
    int record = int(vTexCoord.x * config.OutputSize.x);
    vec4 geometry = cfetch_timing_working_geometry(Timing);
    if (record == 0) {
        FragColor = vec4(CFETCH_SYSTEM_SETUP_COMBINED_VERSION,
            config.SYS_FILTER_TYPE, 0.0, 0.0);
        return;
    }
    if (record == 2) {
        float length = geometry.x;
        if (!(length >= 1.0) || length >= 2147483648.0) {
            FragColor = vec4(-1.0, 0.0, 0.0, 0.0);
            return;
        }
        FragColor = vec4(float(dyadic_max_lod(int(ceil(length)), OPTION_XTALK_SAMPLE_COUNT)), 0.0, 0.0, 0.0);
        return;
    }
    vec4 signal = cfetch_timing_yc_signal(Timing);
    GaussianFilter gfilt;
    sys_bandlimit_design(signal.y, geometry.z, config.SYS_FILTER_ATTEN,
        config.COMPENSATE_SINC_ROLLOFF, config.SYS_FILTER_TYPE, gfilt);
    FragColor = vec4(gfilt.sigma, gfilt.t_limit, gfilt.gain, gfilt.taps);
}
