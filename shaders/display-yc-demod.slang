#version 450

// Filename: display-yc-demod.slang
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
// Display-side S-Video decoder I, demodulator
// -------------------------------------------
// Input: Real Y, modulated C voltage
// Output: Real YBR voltage (unfiltered)
//
// Demodulates the chroma channel from a real subcarrier.  The sample rate
// must be high enough to avoid aliasing from mixer images.

#pragma name DisplayYCDemod
#pragma format R16G16B16A16_SFLOAT

#pragma include_optional "../config/options.cfg"
#include "menus/parameters/cea-service-video.inc"
#include "menus/parameters/aba-user-video.inc"

#define FRAMEH_STATE_DATA_ONLY

#include "include/common.inc"
#include "include/modulation.inc"
#include "include/color.inc"
#include "include/dsp.inc"
#include "include/comb.inc"
#include "include/contract-storage.inc"
#include "include/cfetch-timing.inc"
#include "include/cfetch-display-setup-yc.inc"
#include "include/raster-mapping.inc"
#include "include/display-yc-demod.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-raster.inc"

#pragma parameter DEBUG_DISPLAY_SVIDEO_DEMOD_HEADER " —— Debug Display S-Video Demodulator —— " 0.0 0.0 0.0 0.0
#pragma parameter DISPLAY_SVIDEO_DEMOD_BYPASS "Bypass display S-Video stage" 0.0 0.0 1.0 1.0
#pragma parameter CORRELATION "PAL delay-line correlation" 0.5 0.0 1.0 0.01
#pragma parameter COMB_ADJUST_X "PAL delay-line phase adjustment X (samples)" 0.0 -10.0 10.0 0.01


layout(push_constant) uniform Push
{
    vec4 OutputSize;
    vec4 TimingSize;
    vec4 DisplaySetupYCSize;
    float PAL_DECODER_MODE;
    float USER_COLOR;
    float USER_TINT;
#ifdef OPTION_DEBUG
    float DISPLAY_SVIDEO_DEMOD_BYPASS;
    float CORRELATION;
    float COMB_ADJUST_X;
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
    vec2 timing_size = config.TimingSize.xy;
    vec2 setup_size = config.DisplaySetupYCSize.xy;
    if (timing_size.x < CFETCH_TIMING_1015_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT
        || !cfetch_display_setup_yc_valid(DisplaySetupYC, setup_size)) {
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
    vec3 geometry = cfetch_timing_working_geometry(Timing).xyz;
    float DataLength = geometry.x;
    float StorageWidth = geometry.y;
    float Fs = geometry.z;
    if (!(DataLength >= 1.0 && DataLength < 2147483648.0)
        || !(StorageWidth > 0.0) || isinf(StorageWidth)
        || !contract_pixel_texture_fits(config.OutputSize.xy, DataLength, StorageWidth)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
#ifdef OPTION_DEBUG
    if (config.DISPLAY_SVIDEO_DEMOD_BYPASS > 0.5) {
        FragColor = texture(Source, vTexCoord);
        return;
    }
    float correlation_threshold = config.CORRELATION;
    float comb_adjust_x = config.COMB_ADJUST_X;
#else
    float correlation_threshold = 0.5;
    float comb_adjust_x = 0.0;
#endif
    vec4 decoder = cfetch_display_setup_yc_decoder(DisplaySetupYC);
    vec4 receiver = cfetch_display_setup_yc_cv_receiver(DisplaySetupYC);
    float FrameWidth = cfetch_timing_working_width(Timing);
    if (any(isnan(decoder)) || any(isinf(decoder))
        || isnan(receiver.y) || isinf(receiver.y) || isnan(receiver.z) || isinf(receiver.z)
        || !(FrameWidth > 0.0) || isinf(FrameWidth) || !(Fs > 0.0) || isinf(Fs)) {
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
    float InitialSubcarrierPhaseFrac = decoder.x;
    float Fsc = decoder.y;
    float DecoderPal = decoder.z;
    float decoder_setup = decoder.w;
    float HorizontalFrequency = receiver.y;
    float ColorLock = receiver.z;
    vec2 UV = vTexCoord * config.OutputSize.xy;
    float sample_x = floor(UV.x);
    float sample_y = floor(UV.y);
    if (sample_x >= StorageWidth) {
        FragColor = vec4(0.0);
        return;
    }
    float sample_index = sample_y * StorageWidth + sample_x;
    if (sample_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }
    vec2 yc = fetch_input_sample(Source, config.OutputSize.xy, sample_index, StorageWidth, ceil(DataLength) - 1.0).rg;
    float setup_gain = mix(1.0, 1.0 / 0.925, decoder_setup);
    if (ColorLock < 0.5) {
        FragColor = vec4(setup_gain * yc.r, 0.0, 0.0, 1.0);
        return;
    }

    // Demodulate chroma from real subcarrier.
    vec2 raster;
    if (!raster_working_position(FrameWidth, timing.pattern, exceptions, sample_index, raster)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float phase, phase_with_hue, pal_v_sign;
    vec2 simple_components = display_yc_demod_simple(
        raster, sample_index, Fsc, Fs,
        InitialSubcarrierPhaseFrac, DecoderPal, config.USER_TINT, yc.g,
        phase, phase_with_hue, pal_v_sign);
    float c_gain = 0.01 * (2.0 * config.USER_COLOR);
    vec2 chroma_components = simple_components;

    if (DecoderPal > 0.5 && config.PAL_DECODER_MODE > 0.5
        && Fsc > 0.0 && Fs > 0.0 && HorizontalFrequency > 0.0) {
        float phase_inc_per_sample = 2.0 * PI * Fsc / Fs;
        float previous_y = max(raster.y - 1.0, 0.0);
        vec2 previous_range;
        if (!raster_working_line_range(
                FrameWidth, timing.pattern, exceptions, previous_y, previous_range)) {
            FragColor = vec4(1.0, 0.0, 1.0, 1.0);
            return;
        }
        float system_phase_shift = comb_system_phase_shift(Fsc, HorizontalFrequency);
        if (exceptions.x >= 0)
            system_phase_shift = comb_system_phase_shift(Fsc, Fs / previous_range.y);
        float phase_offset = comb_phase_offset(0.0, system_phase_shift, phase_inc_per_sample);
        phase_offset += comb_adjust_x;
        float pal_delay = fetch_comb_line_sample(Source, config.OutputSize.xy,
            raster.x - phase_offset, previous_range, StorageWidth, ceil(DataLength), 1);
        vec2 delay_components = vec2((yc.g + pal_delay) * sin(phase_with_hue),
            pal_v_sign * (yc.g - pal_delay) * cos(phase_with_hue));
        if (config.PAL_DECODER_MODE > 1.5) {
            float previous_phase = 2.0 * PI * carrier_phase(sample_index - previous_range.y,
                Fsc, Fs, InitialSubcarrierPhaseFrac);
            float actual_phase_shift = normalize_phase(phase - previous_phase);
            float phase_error = normalize_phase(actual_phase_shift - system_phase_shift);
            float phase_blend = smoothstep(0.017453, 0.087266, abs(phase_error));
            float correlation = comb_point_correlation(yc.g, pal_delay);
            float correlation_weight = smoothstep(correlation_threshold - 0.05,
                correlation_threshold + 0.05, correlation);
            chroma_components = mix(simple_components, delay_components, max(phase_blend, correlation_weight));
        } else {
            chroma_components = delay_components;
        }
    }
    vec3 component = vec3(setup_gain * yc.r, setup_gain * chroma_components * c_gain);
    FragColor = vec4(yuv_to_ybr(component), 1.0);
}
