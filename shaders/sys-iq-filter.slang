#version 450

// Filename: sys-iq-filter.slang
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

#pragma name SysIqFilter
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/eaa-sys-rf.inc"

#include "include/rf-frame.inc"
#include "include/rf-filter-transmit.inc"
#include "include/rf-cheb-filter.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-system-rf-transmit-setup.inc"

#include "include/mvp-ubo.inc"
#include "include/diagnostic.inc"

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 SystemRFTransmitSetupSize;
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
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D SystemRFTransmitSetup;

void main()
{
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
    vec2 setup_header = cfetch_system_rf_transmit_header(
        SystemRFTransmitSetup, config.SystemRFTransmitSetupSize.xy);
    if (setup_header.x != CFETCH_SYSTEM_RF_TRANSMIT_SETUP_VERSION) {
        FragColor = diagnostic_rf(1.0);
        return;
    }

    float cv_length = cfetch_timing_working_geometry(Timing).x;
    RfFrame frame = rf_frame_from_cv_length(
        cv_length, config.SourceSize.xy, config.OutputSize.xy, true, true);
    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    vec4 design = cfetch_system_rf_transmit_design(SystemRFTransmitSetup);
    if (design.w >= 0.0) {
        FragColor = rf_cheb_consumer_sample(
            Source, config.SourceSize.xy, pixel, frame.iq_width, frame.iq_length,
            frame.texture_fits, int(design.w), design.y, setup_header.y,
            cfetch_system_rf_transmit_weights_low(SystemRFTransmitSetup),
            cfetch_system_rf_transmit_weights_high(SystemRFTransmitSetup));
        return;
    }
    FragColor = rf_filter_transmit_sample(
        Source, config.SourceSize.xy, pixel, frame.iq_width, frame.iq_length, frame.texture_fits, design);
}
