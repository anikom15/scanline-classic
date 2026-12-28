#version 450

// Filename: sys-cv-rf-iq.slang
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
// Composite to a real, half-rate RF envelope, with anti-alias filtering.
#pragma name SysCvRfIq
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/common.inc"
#include "include/dsp.inc"
#include "include/rf-frame.inc"
#include "include/cfetch-timing.inc"
#include "include/rf-interpolation.inc"
#include "include/rf-modulation.inc"
#include "include/timing-selection.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    vec4 TimingSize;
    float OriginalFPS;
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_PROFILE;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float CVLength;
layout(location = 2) flat out float IQLength;
layout(location = 3) flat out float CVWidth;
layout(location = 4) flat out float IQWidth;
layout(location = 5) flat out float TextureFits;
layout(location = 6) flat out float InterpGain;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    CVLength = 0.0;
    IQLength = 0.0;
    CVWidth = 0.0;
    IQWidth = 0.0;
    TextureFits = 1.0;
    InterpGain = rf_iq_interpolation_gain();
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float CVLength;
layout(location = 2) flat in float IQLength;
layout(location = 3) flat in float CVWidth;
layout(location = 4) flat in float IQWidth;
layout(location = 5) flat in float TextureFits;
layout(location = 6) flat in float InterpGain;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(set = 0, binding = 2) uniform sampler2D Timing;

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
    vec3 working_geometry = cfetch_timing_working_geometry(Timing).xyz;
    RfFrame frame = rf_frame_from_cv_length(
        working_geometry.x, config.SourceSize.xy, config.OutputSize.xy, false, true);
    float cv_width = frame.cv_width;
    float iq_width = frame.iq_width;
    float iq_length = frame.iq_length;
    float cv_length = frame.cv_length;
    float texture_fits = frame.texture_fits;

    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    float index = pixel.y * iq_width + pixel.x;
    if (texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (pixel.x >= iq_width || index >= iq_length) {
        FragColor = vec4(0.0);
        return;
    }
    float center = 2.0 * index;
    float even = fetch_input_sample(Source, config.SourceSize.xy, center, cv_width, cv_length - 1.0).r;
    float odd = 0.0;
    for (int k = 0; k < CV_IQ_MAX_TAPS; ++k) {
        float offset = float(2 * k - (CV_IQ_MAX_TAPS - 1));
        odd += rf_iq_interpolation_tap(k) * fetch_input_sample(
            Source, config.SourceSize.xy, center - offset, cv_width, cv_length - 1.0).r;
    }
    float cv = 0.5 * (even + odd / InterpGain);
    FragColor = vec4(rf_cv_modulation_amplitude(cv), 0.0, 0.0, 1.0);
}
