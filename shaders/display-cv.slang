#version 450

// Filename: display-cv.slang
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
// Display-side composite separation using timing and display setup sends.

#pragma name DisplayCV
#pragma format R16G16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/cea-service-video.inc"
#include "menus/parameters/ceb-service-video-cv.inc"

#define FRAMEH_STATE_DATA_ONLY
#include "include/common.inc"
#include "include/dsp.inc"
#include "include/contract-storage.inc"
#include "include/frameh-state.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-display-setup-yc.inc"
#include "include/raster-mapping.inc"
#include "include/gaussian.inc"
#include "include/bandpass.inc"
#include "include/filter-taps.inc"
#include "include/comb.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_DISPLAY_COMPOSITE_PREFILTER_HEADER " —— Debug Display Composite Prefilter —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_COMPOSITE_PREFILTER_BYPASS "Bypass display composite prefilter" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_NOTCH_BYPASS "Bypass display luma notch" 0.0 0.0 1.0 1.0
#pragma parameter DISPLAY_BANDPASS_BYPASS "Bypass display chroma bandpass" 0.0 0.0 1.0 1.0

layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 InputSignalSize;
    vec4 TimingSize;
    vec4 DisplaySetupYCSize;
    float COLOR_FILTER_MODE;
    float COMB_FILTER_LUMA_ADAPT;

#ifdef OPTION_DEBUG
    float DISPLAY_COMPOSITE_PREFILTER_BYPASS;
    float DISPLAY_NOTCH_BYPASS;
    float DISPLAY_BANDPASS_BYPASS;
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
layout(set = 0, binding = 1) uniform sampler2D InputSignal;
layout(set = 0, binding = 2) uniform sampler2D Timing;
layout(set = 0, binding = 3) uniform sampler2D DisplaySetupYC;

vec2 filter_notch_bandpass(float index, float composite, float storage_width,
    float data_length, vec2 sigma, vec2 gain, float chroma_frequency, float taps)
{
#ifdef OPTION_DEBUG
    if (config.DISPLAY_BANDPASS_BYPASS > 0.5)
        return vec2(composite, 0.0);
#endif

    vec2 accum = vec2(0.0);
    float weight = 0.0;
    float carrier_cos = 0.0;
    float carrier_square = 0.0;
    float dc_accum = 0.0;
    for (int k = 0; k < int(taps); ++k) {
        float t = float(k) - (taps - 1.0) / 2.0;
        float sample_cv = fetch_input_sample(InputSignal, config.InputSignalSize.xy,
            index + t, storage_width, ceil(data_length) - 1.0).r;
        vec2 h = vec2(gaussian(t, sigma.x), gaussian(t, sigma.y));
        accum.x += gaussian_carrier_kernel(t, sigma.x, chroma_frequency) * sample_cv;
        accum.y += gaussian_carrier_kernel(t, sigma.y, chroma_frequency) * sample_cv;
        float carrier = cos(chroma_frequency * t);
        weight += h.x;
        carrier_cos += h.x * carrier;
        carrier_square += h.x * carrier * carrier;
        dc_accum += h.x * sample_cv;
    }

    vec2 band = accum / gain;
    float notch_component = gaussian_dc_orthogonal_notch(
        accum.x, dc_accum, weight, carrier_cos, carrier_square);
    float y = composite - notch_component;
#ifdef OPTION_DEBUG
    y = config.DISPLAY_NOTCH_BYPASS < 0.5 ? y : composite;
#endif
    return vec2(y, band.y);
}

void main()
{
#ifdef OPTION_DEBUG
    if (config.DISPLAY_COMPOSITE_PREFILTER_BYPASS > 0.5) {
        FragColor = texture(InputSignal, vTexCoord);
        return;
    }
#endif  // OPTION_DEBUG

    vec2 timing_size = config.TimingSize.xy;
    vec2 setup_size = config.DisplaySetupYCSize.xy;
    vec2 input_size = config.InputSignalSize.xy;
    if (!cfetch_display_setup_yc_valid(DisplaySetupYC, setup_size)
        || timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 timing_header = texelFetch(Timing, ivec2(0, 0), 0);
    vec4 timing_layout = timing_header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(Timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, timing_header.x, timing_layout)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 filter_design = cfetch_display_setup_yc_cv_filter(DisplaySetupYC);
    vec4 signal = cfetch_display_setup_yc_cv_receiver(DisplaySetupYC);
    float frame_width = cfetch_timing_working_width(Timing);
    vec3 geometry = cfetch_timing_working_geometry(Timing).xyz;
    float data_length = geometry.x;
    float storage_width = geometry.y;
    float taps = signal.w;
    if (!(frame_width > 0.0) || isinf(frame_width) || !(data_length >= 1.0)
        || data_length >= 2147483648.0 || isnan(data_length)
        || !(storage_width > 0.0) || isinf(storage_width)
        || !(taps >= 1.0 && taps <= float(DISPLAY_COMPOSITE_MAX_TAPS)) || floor(taps) != taps
        || !(filter_design.z > 0.0 && filter_design.w > 0.0)
        || any(isnan(filter_design)) || any(isinf(filter_design))
        || any(isnan(signal)) || any(isinf(signal)) || !(signal.y > 0.0)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    vec4 frame_geometry = cfetch_timing_frame_geometry(Timing);
    vec4 frame_storage = cfetch_timing_frame_storage(Timing);
    vec4 placement = cfetch_timing_active_placement(Timing);
    vec4 raster_pattern = cfetch_timing_raster_pattern(Timing);
    FrameHState timing = cfetch_timing_frameh_state(timing_header.x, timing_header,
        frame_geometry, frame_storage, placement, raster_pattern, timing_layout);
    if (timing.mode < 0 || timing.exceptions.y < 0 || timing.exceptions.y > 1) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    ivec2 exceptions = timing.exceptions;
    if (exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_raster_exception(Timing, timing_header.x);
        exceptions.x = 0;
    }
    float texture_fits = contract_pixel_texture_fits(
        input_size, data_length, storage_width)
        && contract_pixel_texture_fits(config.OutputSize.xy, data_length, storage_width) ? 1.0 : 0.0;
    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    if (texture_fits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float index = pixel.y * storage_width + pixel.x;
    if (pixel.x >= storage_width || index >= data_length) {
        FragColor = vec4(0.0);
        return;
    }
    float composite = fetch_input_sample(InputSignal, input_size, index, storage_width, ceil(data_length) - 1.0).r;

    vec2 notch = signal.z > 0.5 && signal.x > 0.0
        ? filter_notch_bandpass(index, composite, storage_width, data_length,
            filter_design.xy, filter_design.zw, signal.x, taps)
        : vec2(composite, 0.0);
    vec2 yc = notch;
    bool use_comb = config.COLOR_FILTER_MODE >= 1.0;
    bool adaptive_comb = config.COLOR_FILTER_MODE >= 1.5;
    if (use_comb && signal.z > 0.5 && signal.x > 0.0 && signal.y > 0.0) {
        vec2 raster;
        if (!raster_working_position(frame_width, timing.pattern, exceptions, index, raster)) {
            FragColor = vec4(1.0, 0.0, 1.0, 1.0);
            return;
        }
        float previous_y = max(raster.y - 1.0, 0.0);
        vec2 previous_range;
        if (!raster_working_line_range(frame_width, timing.pattern, exceptions, previous_y, previous_range)) {
            FragColor = vec4(1.0, 0.0, 1.0, 1.0);
            return;
        }
        float subcarrier_frequency = signal.x / (2.0 * PI);
        float system_phase_shift = comb_system_phase_shift(subcarrier_frequency, signal.y);
        if (exceptions.x >= 0)
            system_phase_shift = comb_system_phase_shift(subcarrier_frequency, 1.0 / previous_range.y);
        float phase_offset = comb_phase_offset(PI, system_phase_shift, signal.x);
        float previous_line = fetch_comb_line_sample(InputSignal, input_size,
            raster.x - phase_offset, previous_range, storage_width, ceil(data_length), 0);
        float y_comb = 0.5 * (composite + previous_line);
        float c_comb = 0.5 * (composite - previous_line);
        if (adaptive_comb) {
            float correlation = comb_point_correlation(abs(composite), abs(previous_line));
            float luma_weight = smoothstep(config.COMB_FILTER_LUMA_ADAPT - 0.05,
                config.COMB_FILTER_LUMA_ADAPT + 0.05, correlation);
            yc = vec2(mix(notch.x, y_comb, luma_weight), c_comb);
        } else {
            yc = vec2(y_comb, c_comb);
        }
    }
    FragColor = vec4(yc, 0.0, 1.0);
}
