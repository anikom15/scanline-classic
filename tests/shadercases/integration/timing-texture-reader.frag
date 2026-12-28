#version 450
#extension GL_GOOGLE_include_directive : require

#include "timing-test-profile-data.inc"
#include "timing-test-profiles.inc"
#include "common.inc"
#include "contract-storage.inc"
#include "phase.inc"

#include "frameh-state.inc"
#include "timing-send.inc"
#include "cfetch-timing.inc"
#include "sample-geometry.inc"
#include "rf-frame.inc"
#include "sys-yc-modulate.inc"
#include "noise-trace.inc"
#include "famicom-phase-test.inc"
#include "raster-mapping.inc"
#include "reference-raster-position.inc"
#include "p64-raster.inc"
#include "display-yc-demod.inc"
#include "reference-raster-line-range.inc"
#include "pseudo64-profile-raster.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D timing;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    if (input_data.words[12] == 7u) {
        result = cfetch_timing_field_rates(timing);
        return;
    }
    if (input_data.words[12] == 8u) {
        vec4 header = cfetch_timing_header(timing);
        vec4 signal = cfetch_timing_yc_signal(timing);
        vec4 sample_data = cfetch_timing_sample_geometry(timing);
        vec4 working_data = cfetch_timing_working_geometry(timing);
        vec4 sd = vec4(sample_data.x, working_data.z, sample_data.y, sample_data.z);
        float rate = uintBitsToFloat(input_data.words[10]);
        result = vec4(sample_geometry_from_values(signal.y, header.z, sd, rate),
            sample_geometry(int(input_data.words[0]), rate));
        return;
    }
    if (input_data.words[12] == 9u) {
        vec2 size = vec2(textureSize(timing, 0));
        float version = cfetch_timing_version(timing);
        int count = cfetch_timing_exception_count(timing, version);
        result = cfetch_timing_famicom_available(size, version, count)
            ? vec4(cfetch_timing_famicom_state(timing, count)) : vec4(0.0);
        return;
    }
    if (input_data.words[12] == 10u) {
        vec4 geometry = cfetch_timing_working_geometry(timing);
        vec4 signal = cfetch_timing_yc_signal(timing);
        vec2 source_size = vec2(input_data.words[34], input_data.words[35]);
        vec2 output_size = vec2(input_data.words[36], input_data.words[37]);
        bool source_is_iq = input_data.words[38] != 0u;
        bool output_is_iq = input_data.words[39] != 0u;
        int mode = int(input_data.words[0]);
        RfFrame fetched = rf_frame_from_cv_length(geometry.x, source_size, output_size, source_is_iq, output_is_iq);
        RfFrame direct = rf_frame(int(input_data.words[0]), vec2(256.0, uintBitsToFloat(input_data.words[1])),
            source_size, output_size, input_data.words[2], uintBitsToFloat(input_data.words[3]),
            source_is_iq, output_is_iq);
        if (record == 0)
            result = vec4(fetched.cv_length, fetched.iq_length, fetched.cv_width, fetched.iq_width);
        else if (record == 1)
            result = vec4(direct.cv_length, direct.iq_length, direct.cv_width, direct.iq_width);
        else if (record == 2)
            result = vec4(fetched.texture_fits, direct.texture_fits, 0.5 * geometry.z, signal.z);
        else
            result = vec4(0.5 * contract_working_sample_rate(mode, DSP_SD_WORKING_FS / 1.0e6),
                contract_subcarrier_freq_hz(mode), 0.0, 0.0);
        return;
    }
    FrameHState fallback = frameh_legacy_state(int(input_data.words[0]),
        vec2(256.0, uintBitsToFloat(input_data.words[1])), input_data.words[2], uintBitsToFloat(input_data.words[3]));
    FrameHState state = timing_send_read_frameh(timing, vec2(textureSize(timing, 0)), fallback);
    float timing_version = texelFetch(timing, ivec2(0, 0), 0).x;
    if (timing_version == 1016.0) {
        vec4 timing_header = texelFetch(timing, ivec2(0, 0), 0);
        vec4 geometry = texelFetch(timing, ivec2(1, 0), 0);
        vec4 storage = texelFetch(timing, ivec2(2, 0), 0);
        vec4 placement = texelFetch(timing, ivec2(3, 0), 0);
        vec4 pattern = texelFetch(timing, ivec2(4, 0), 0);
        vec4 exception_header = texelFetch(timing, ivec2(5, 0), 0);
        state = cfetch_timing_frameh_state(timing_header.x, timing_header, geometry,
            storage, placement, pattern, exception_header);
        int count = int(exception_header.x);
        if (count > 1) {
            state.texture_fits = 0.0;
            state.exceptions = ivec2(0, count);
        } else if (count == 1) {
            TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_exception(
                timing, 1016.0, count, int(exception_header.y), 0);
            state.exceptions = ivec2(0, 1);
        } else {
            state.exceptions = ivec2(0, 0);
        }
    }
    if (state.exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = timing_send_raster_exception(timing);
        state.exceptions.x = 0;
    }
    if (input_data.words[12] == 4u) {
        float line = float(input_data.words[13]);
        float width = timing_send_output_width(timing);
        vec2 clocks = p64_raster_line_range(
            p64_width_from_f32(state.clocks), state.pattern, state.exceptions, line);
        vec2 samples = p64_raster_line_range(
            p64_width_from_f32(width), state.pattern, state.exceptions, line);
        result = vec4(contract_hsync_sample_offset(clocks.x, state.clocks, float(width), samples.x),
                      clocks.x, samples.x, 1.0);
        return;
    }
    if (input_data.words[12] == 3u && record < 3) {
        uvec2 bits = experiment_geometry_unpack_width(vec3(timing_send_working_width(timing), 0.0, 0.0));
        uint line = input_data.words[13];
        uint sample_index = input_data.words[14];
        ivec2 exception = timing_send_raster_exception(timing);
        ExperimentGeometry geometry = ExperimentGeometry(uint(state.pattern.x), uint(state.pattern.y),
            uint(state.pattern.z), state.pattern.w, uint(exception.x), exception.y);
        bool is_uniform = state.exceptions.x == -1;
        uint start = is_uniform ? experiment_geometry_boundary(bits, line, 1u)
                             : experiment_geometry_start(bits, geometry, line);
        uint end = is_uniform ? experiment_geometry_boundary(bits, line + 1u, 1u)
                           : experiment_geometry_start(bits, geometry, line + 1u);
        uvec2 position = is_uniform ? experiment_geometry_uniform_position(bits, sample_index)
                                 : experiment_geometry_position(bits, geometry, sample_index);
        double width = timing_send_working_width(timing);
        vec2 reference_range = reference_raster_line_range(
            state.pattern, state.exceptions, float(line), width);
        vec2 reference_position = reference_raster_position(
            state.pattern, state.exceptions, float(sample_index), width);
        if (record == 0)
            result = vec4(float(start), float(end), vec2(position));
        else if (record == 1)
            result = vec4(reference_range.x, reference_range.x + reference_range.y, reference_position);
        else
            result = vec4(float(bits == unpackDouble2x32(width)), 0.0, 0.0, 0.0);
        return;
    }
    if (record == 0)
        result = vec4(float(state.mode), state.width, state.height, state.texture_fits);
    else if (record == 1)
        result = vec4(state.interlaced, state.field, state.clocks, state.factor);
    else if (record == 2) {
        if (input_data.words[12] == 2u || input_data.words[12] == 5u) {
            vec4 signal = timing_send_yc_signal(timing);
            float sample_index = uintBitsToFloat(input_data.words[10]);
            vec2 yc = modulate_sys_component_yc(vec3(0.5, 0.25, -0.125), sample_index, 1.0,
                signal.z, signal.y, signal.x, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
            vec2 raster;
            if (!raster_working_position(timing_send_working_width(timing), state.pattern,
                    state.exceptions, sample_index, raster)) {
                result = vec4(1.0, 0.0, 1.0, 1.0);
                return;
            }
            float phase, phase_with_hue, pal_v_sign;
            vec2 chroma = display_yc_demod_simple(raster, sample_index, signal.z, signal.y,
                signal.x, float(input_data.words[12] == 5u), 0.0, yc.g,
                phase, phase_with_hue, pal_v_sign);
            result = vec4(chroma, 0.0, 0.0);
        } else {
            result = vec4(state.packed_width, state.data_length, state.full_height, 0.0);
        }
    }
    else if (record == 3)
        result = state.placement;
    else if (record == 4)
        result = state.pattern;
    else if (record == 5) {
        if (input_data.words[12] == 6u) {
            vec2 sync = cfetch_timing_sync_dimensions(timing);
            vec4 exception_header = texelFetch(timing, ivec2(5, 0), 0);
            float version = texelFetch(timing, ivec2(0, 0), 0).x;
            result = vec4(float(cfetch_timing_exception_count(timing, version)),
                float(cfetch_timing_exception_offset(version)), sync);
        } else {
            result = vec4(vec2(state.exceptions), timing_send_sync_dimensions(timing));
        }
    }
    else if (record == 6) {
        if (input_data.words[12] == 6u) {
            vec4 exception_header = texelFetch(timing, ivec2(5, 0), 0);
            float version = texelFetch(timing, ivec2(0, 0), 0).x;
            int count = int(exception_header.x);
            int index = int(uintBitsToFloat(input_data.words[10]));
            ivec2 exception = ivec2(0);
            if (index >= 0 && index < count)
                exception = cfetch_timing_exception(timing, version, count, int(exception_header.y), index);
            vec2 sync = cfetch_timing_sync_dimensions(timing);
            result = vec4(vec2(exception), sync);
        } else if (input_data.words[12] != 0u) {
            float initial = timing_send_yc_signal(timing).x;
            float sample_index = uintBitsToFloat(input_data.words[10]);
            float phase = famicom_phase_cycles(sample_index, uvec2(1u, 12u), initial, 0.0, 0.0);
            int phase_index = int(mod(floor(12.0 * phase + 1e-4), 12.0));
            result = vec4(phase, float(phase_index), float(phase_gate_high(5, phase_index)), initial);
        } else {
            result = vec4(vec2(timing_send_raster_exception(timing)),
                          timing_send_clamp_porch_end(timing), timing_send_beam_active_top(timing));
        }
    }
    else if (record == 7)
        result = timing_send_yc_signal(timing);
    else if (record == 8)
        result = vec4(texelFetch(timing, ivec2(8, 0), 0).xyz, float(timing_send_working_width(timing)));
    else if (record == 9) {
        if (input_data.words[12] == 6u) {
            result = texelFetch(timing, ivec2(9, 0), 0);
            return;
        }
        vec4 signal = timing_send_yc_signal(timing);
        float sample_index = uintBitsToFloat(input_data.words[10]);
        vec2 yc = modulate_sys_component_yc(vec3(0.5, 0.25, -0.125), sample_index, 1.0,
            signal.z, signal.y, signal.x, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
        result = vec4(yc.y, trace_subcarrier(sample_index, signal.z, signal.y, signal.x),
                      carrier_phase(sample_index, signal.z, signal.y, signal.x), signal.x);
    } else {
        bool same = state.mode == fallback.mode && state.width == fallback.width && state.height == fallback.height
            && state.interlaced == fallback.interlaced && state.field == fallback.field && state.clocks == fallback.clocks
            && state.factor == fallback.factor && state.packed_width == fallback.packed_width
            && state.data_length == fallback.data_length && state.full_height == fallback.full_height
            && state.placement == fallback.placement && state.pattern == fallback.pattern
            && state.exceptions == fallback.exceptions;
        result = vec4(float(timing_send_valid(timing, vec2(textureSize(timing, 0)))),
            float(timing_send_valid(timing, vec2(10.0, 1.0))),
            float(timing_send_valid(timing, vec2(11.0, 2.0))), float(same));
    }
}
