#version 450

// Filename: display-ybr-filter.slang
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
// Display-side S-Video decoder II: filter and convert YBR to RGB.

#pragma name DisplayYBRFilter
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cea-service-video.inc"
#include "menus/parameters/aba-user-video.inc"
#include "menus/parameters/aca-user-pro.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/filter-taps.inc"
#include "include/timing-send.inc"
#include "include/display-ybr-timing.inc"
#include "include/display-ybr-filter.inc"

#pragma parameter DEBUG_DISPLAY_SVIDEO_FILTER_HEADER " —— Debug Display S-Video Filter —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_YBR_BYPASS "Bypass display S-Video stage" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_YBR_FILTER_BYPASS "Bypass display S-Video filter" 0.0 0.0 1.0 1.0
#pragma parameter DESKEW_BYPASS "Bypass integrated deskew" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OutputSize;
    float USER_MONOCHROME;
#ifdef OPTION_DEBUG
    float DISPLAY_YBR_FILTER_BYPASS;
    float DISPLAY_YBR_BYPASS;
    float DESKEW_BYPASS;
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
layout(set = 0, binding = 3) uniform sampler2D DisplaySetupYC;

void main()
{
    vec2 timing_size = vec2(textureSize(Timing, 0));
    vec2 setup_size = vec2(textureSize(DisplaySetupYC, 0));
    if (!timing_send_valid(Timing, timing_size)
        || setup_size != vec2(8.0, 1.0)
        || texelFetch(DisplaySetupYC, ivec2(0, 0), 0).x != 4.0) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 header = texelFetch(Timing, ivec2(0, 0), 0);
    if (!(header.y >= 0.0 && header.y < 2147483648.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    FrameHState empty = FrameHState(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
        vec4(0.0), 0, vec4(0.0), ivec2(0));
    FrameHState timing = timing_send_read_frameh(Timing, timing_size, empty);
    if (timing.exceptions.y == 1 && timing.exceptions.x >= 0) {
        TIMING_RASTER_EXCEPTIONS[0] = timing_send_raster_exception(Timing);
        timing.exceptions.x = 0;
    }
    P64Width input_width_p64 = timing_send_working_width_p64(Timing);
    vec3 geometry = timing_send_working_geometry(Timing);
    float pixel_rate = timing_send_yc_signal(Timing).y;
    if (!p64_width_positive_finite(input_width_p64)
        || !(timing.width > 0.0) || isinf(timing.width)
        || !(timing.height > 0.0 && timing.height < 2147483648.0)
        || !(geometry.x >= 1.0 && geometry.x < 2147483648.0)
        || !(geometry.y > 0.0) || isinf(geometry.y)
        || !(geometry.z > 0.0) || isinf(geometry.z)
        || !(timing_send_output_width(Timing) > 0.0) || isinf(timing_send_output_width(Timing))
        || !(timing_send_output_sample_rate(Timing) > 0.0) || isinf(timing_send_output_sample_rate(Timing))
        || !(pixel_rate > 0.0) || isinf(pixel_rate)
        || timing.exceptions.x < -1 || timing.exceptions.y < 0 || timing.exceptions.y > 1
        || (timing.exceptions.y > 0 && timing.exceptions.x < 0)
        || any(isnan(timing.pattern)) || any(isinf(timing.pattern))) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    P64Width output_width_p64 = p64_width_from_f32(timing_send_output_width(Timing));
    float output_width_f32 = p64_width_to_f32(output_width_p64);
    double input_width = frame_width_to_double(input_width_p64);
    double output_width = frame_width_to_double(output_width_p64);
    float output_length = display_ybr_output_length(timing.height,
        timing.width, output_width_f32, timing.pattern, timing.exceptions);
    if (!(output_length >= 1.0 && output_length < 2147483648.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float fits = contract_pixel_texture_fits(config.SourceSize.xy, geometry.x, geometry.y)
        && display_ybr_presentation_fits(timing.height, timing.width,
            output_width_f32, timing.pattern, timing.exceptions, config.OutputSize.xy) ? 1.0 : 0.0;
    vec4 y_design = texelFetch(DisplaySetupYC, ivec2(6, 0), 0);
    vec4 c_design = texelFetch(DisplaySetupYC, ivec2(7, 0), 0);
    if (any(isnan(y_design)) || any(isinf(y_design))
        || any(isnan(c_design)) || any(isinf(c_design))
        || !(y_design.x > 0.0 && y_design.x < 0.5 && y_design.y >= 1.0 && y_design.w > 0.0)
        || !(c_design.x > 0.0 && c_design.x < 0.5 && c_design.y >= 1.0 && c_design.w > 0.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    KaiserFilter kfilty = KaiserFilter(y_design.x, y_design.y, y_design.z, y_design.w, 1.0);
    KaiserFilter kfiltc = KaiserFilter(c_design.x, c_design.y, c_design.z, c_design.w, 1.0);
    kfilty.Delta = float(output_width / max(input_width, 1.0lf));
    kfiltc.Delta = kfilty.Delta;
    float ycc_bypass = 0.0;
    float filter_bypass = 0.0;
    float deskew_bypass = 0.0;
#ifdef OPTION_DEBUG
    ycc_bypass = config.DISPLAY_YBR_BYPASS;
    filter_bypass = config.DISPLAY_YBR_FILTER_BYPASS;
    deskew_bypass = config.DESKEW_BYPASS;
#endif
    FragColor = display_ycc_sample(
        Source, config.SourceSize.xy, vTexCoord * config.OutputSize.xy,
        kfilty, kfiltc, timing.height, geometry.x, output_length, input_width, output_width,
        vec3(1.0), vec3(0.0), timing_send_output_sample_rate(Timing) / max(pixel_rate, EPS), 0.0, timing.factor,
        geometry.y, fits, timing.width, timing.pattern, timing.exceptions, RGB_TO_Y_601, false, true,
        config.USER_MONOCHROME, ycc_bypass, filter_bypass, deskew_bypass
    );
}
