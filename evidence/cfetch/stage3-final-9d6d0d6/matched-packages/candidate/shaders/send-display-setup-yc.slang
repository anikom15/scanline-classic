#version 450

// Filename: send-display-setup-yc.slang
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

#pragma name DisplaySetupYC
#pragma format R32G32B32A32_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cea-service-video.inc"
#include "menus/parameters/ceb-service-video-cv.inc"
#include "menus/parameters/daa-factory-region.inc"

#include "include/common.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-display-setup-yc.inc"
#include "include/display-cv-setup.inc"
#include "include/display-yc-sharpen-setup.inc"
#include "include/display-ybr-design.inc"

#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    float OriginalFPS;
    float DISPLAY_BANDPASS_WIDTH;
    float DECODER_SETUP;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float DISPLAY_CUTOFF_Y;
    float DISPLAY_CUTOFF_BR;
    float DISPLAY_STOPBAND_Y;
    float DISPLAY_STOPBAND_BR;
#ifdef OPTION_DEBUG
    float DEBUG_PAL;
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
layout(set = 0, binding = 1) uniform sampler2D Timing;

void main()
{
    vec2 timing_size = config.TimingSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 timing_header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 timing_layout = timing_header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, timing_header.x, timing_layout)) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 signal = cfetch_timing_yc_signal(Timing);
    vec4 geometry = cfetch_timing_working_geometry(Timing);
    if (timing_header.y < 0.0 || !(geometry.z > EPS) || isinf(geometry.z)
        || isnan(geometry.z) || !(signal.z >= 0.0) || isinf(signal.z)) {
        FragColor = vec4(0.0);
        return;
    }
    int record = int(vTexCoord.x * config.OutputSize.x);
    if (record == 0) {
        FragColor = vec4(CFETCH_DISPLAY_SETUP_YC_VERSION, 0.0, 0.0, 0.0);
        return;
    }
    if (record == 6 || record == 7) {
        float cutoff = record == 6 ? config.DISPLAY_CUTOFF_Y : config.DISPLAY_CUTOFF_BR;
        float stopband = record == 6 ? config.DISPLAY_STOPBAND_Y : config.DISPLAY_STOPBAND_BR;
        KaiserFilter design = design_kaiser_filter(cutoff, stopband, geometry.z, 1.0);
        FragColor = vec4(design.fc_norm, design.taps, design.beta, design.gain);
        return;
    }
    int sharpen_offset = int(config.OutputSize.x) - 1 - record;
    bool sharpen_tap = record >= CFETCH_DISPLAY_SETUP_YC_TAP_START
        && sharpen_offset <= (SHARPEN_MAX_TAPS - 1) / 2;
    if (record == 3 || record == 4 || sharpen_tap) {
        vec4 filters = display_yc_sharpen_filters(geometry.z);
        if (sharpen_tap) {
            float t = float(sharpen_offset);
            vec2 omega = 2.0 * PI * filters.xz / geometry.z;
            FragColor = vec4(gaussian_carrier_kernel(t, filters.y, omega.x),
                gaussian_carrier_kernel(t, filters.w, omega.y), 0.0, 0.0);
        } else {
            FragColor = record == 3 ? filters : display_yc_sharpen_params(filters);
        }
        return;
    }
    if (record >= CFETCH_DISPLAY_SETUP_YC_YBR_TAP_START) {
        int tap = record - CFETCH_DISPLAY_SETUP_YC_YBR_TAP_START;
        float y_taps = display_ybr_kaiser_taps(config.DISPLAY_CUTOFF_Y, config.DISPLAY_STOPBAND_Y, geometry.z);
        float c_taps = display_ybr_kaiser_taps(config.DISPLAY_CUTOFF_BR, config.DISPLAY_STOPBAND_BR, geometry.z);
        float beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
        int y_center = (int(y_taps) - 1) / 2;
        int c_center = (int(c_taps) - 1) / 2;
        float y = tap < int(y_taps) ? kaiser(float(tap - y_center), y_taps, beta) : 0.0;
        float c = tap < int(c_taps) ? kaiser(float(tap - c_center), c_taps, beta) : 0.0;
        FragColor = vec4(y, c, 0.0, 0.0);
        return;
    }
    float horizontal_frequency = cfetch_timing_horizontal_frequency(Timing);
    vec4 receiver = display_cv_setup_signal(signal.z, geometry.z, horizontal_frequency,
        config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625);
    if (record == 5) {
        float receiver_mode = region_display_carrier_mode(
            config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625);
        float debug_pal = 0.0;
#ifdef OPTION_DEBUG
        debug_pal = config.DEBUG_PAL;
#endif
        float system_pal = debug_pal > 0.5 ? 1.0 : signal.w;
        float decoder_pal = region_display_pal(system_pal, config.OriginalFPS, config.REGION_SELECT_525);
        float setup = region_resolve_decoder_setup(config.DECODER_SETUP, config.OriginalFPS, config.REGION_SELECT_525);
        float phase = receiver_mode < 0.0 ? signal.x : uintBitsToFloat(0x7fc00000u);
        FragColor = vec4(phase, receiver.w, decoder_pal, setup);
        return;
    }
    vec2 sigma = display_cv_setup_sigma(geometry.z, config.DISPLAY_BANDPASS_WIDTH);
    if (record == 1) {
        FragColor = display_cv_setup_filter(geometry.z, config.DISPLAY_BANDPASS_WIDTH, receiver.x);
        return;
    }
    float taps = display_cv_setup_taps(sigma);
    if (record == 2) {
        FragColor = vec4(receiver.xyz, taps);
    } else if (record == CFETCH_DISPLAY_SETUP_YC_TAP_START - 1) {
        vec3 sums = vec3(0.0);
        for (int k = 0; k < int(taps); ++k) {
            float t = float(k) - (taps - 1.0) / 2.0;
            float h = gaussian(t, sigma.x);
            float carrier = cos(receiver.x * t);
            sums += vec3(h, h * carrier, h * carrier * carrier);
        }
        FragColor = vec4(sums, 0.0);
    } else {
        int k = record - CFETCH_DISPLAY_SETUP_YC_TAP_START;
        if (k >= int(taps)) {
            FragColor = vec4(0.0);
            return;
        }
        float t = float(k) - (taps - 1.0) / 2.0;
        FragColor = vec4(gaussian_carrier_kernel(t, sigma.x, receiver.x),
            gaussian_carrier_kernel(t, sigma.y, receiver.x), gaussian(t, sigma.x), 0.0);
    }
}
