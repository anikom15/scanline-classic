#version 450

// Filename: display-iq-filter.slang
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

#pragma name DisplayIqFilter
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/eaa-sys-rf.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/rf-frame.inc"
#include "include/contract-timing.inc"
#include "include/contract-sampling.inc"
#include "include/timing-properties.inc"
#include "include/cfetch-timing.inc"

#pragma parameter DEBUG_DISPLAY_IQ_FILTER_HEADER " —— Debug: Display IQ Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_BYPASS_DISPLAY_IQ_FILTER "Bypass Display IQ Filter" 0.0 0.0 1.0 1.0

#include "include/mvp-ubo.inc"

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    float REGION_SELECT_625;
    float IQ_RF_TRACKING;

#ifdef OPTION_DEBUG
    float DEBUG_BYPASS_DISPLAY_IQ_FILTER;
#endif

#ifdef OPTION_UBO_NONCOMPATIBLE
    mat4 MVP;
#endif
} config;

#include "include/rf-region.inc"
#include "include/rf-filter-receive.inc"
#include "include/diagnostic.inc"

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out vec4 RFDesign525;
layout(location = 2) flat out vec4 RFDesign625;
layout(location = 3) flat out vec2 FilterDesignValid;

void main()
{
#ifdef OPTION_UBO_NONCOMPATIBLE
    gl_Position = config.MVP * Position;
#else
    gl_Position = global.MVP * Position;
#endif
    vTexCoord = TexCoord;
    // The vertex stage cannot read Timing, so design both line standards.
    FilterDesignValid = vec2(1.0);
    if (!rf_filter_design(rf_region_filter_set(525.0, config.REGION_SELECT_625),
            config.IQ_RF_TRACKING, false, 0.0, RFDesign525))
        FilterDesignValid.x = 0.0;
    if (!rf_filter_design(rf_region_filter_set(625.0, config.REGION_SELECT_625),
            config.IQ_RF_TRACKING, false, 0.0, RFDesign625))
        FilterDesignValid.y = 0.0;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in vec4 RFDesign525;
layout(location = 2) flat in vec4 RFDesign625;
layout(location = 3) flat in vec2 FilterDesignValid;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

void main()
{
#ifdef OPTION_DEBUG
    if (config.DEBUG_BYPASS_DISPLAY_IQ_FILTER > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
#endif

    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = diagnostic_rf(1.0);
        return;
    }
    vec4 header = cfetch_timing_header(Timing);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(Timing) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout)) {
        FragColor = diagnostic_rf(1.0);
        return;
    }
    float cv_length = cfetch_timing_working_geometry(Timing).x;
    RfFrame frame = rf_frame_from_cv_length(
        cv_length, config.SourceSize.xy, config.OutputSize.xy, true, true);
    float line_standard = timing_profile_line_standard(int(header.y));
    bool is_625 = line_standard == 625.0;
    float design_valid = is_625 ? FilterDesignValid.y
        : (line_standard == 525.0 ? FilterDesignValid.x : 0.0);
    float texture_fits = min(frame.texture_fits, design_valid);

    FragColor = rf_filter_receive_sample(
        Source, config.SourceSize.xy, floor(vTexCoord * config.OutputSize.xy),
        frame.iq_width, frame.iq_length, texture_fits, is_625 ? RFDesign625 : RFDesign525
    );
}
