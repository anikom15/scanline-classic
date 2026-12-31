// Filename: framev-render.inc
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

#ifndef FRAMEV_RENDER_INC
#define FRAMEV_RENDER_INC

struct FrameVState {
    float v_scale;
    float data_top_scaled;
    float frame_height;
    float full_height;
    float is_interlaced;
    float field;
    float effective_double_refresh;
    float subframe_field_offset;
    float num_blanks;
    float is_odd_blanks;
    float line_period;
};

FrameVState framev_state(float frame_height, float full_height, float interlaced, float field,
    float field_rate, float output_height, float double_refresh, uint current_subframe, uint total_subframes)
{
    FrameVState state;
    state.frame_height = max(frame_height, 1.0);
    state.full_height = max(full_height, state.frame_height);
    state.is_interlaced = interlaced;
    state.field = field;
    state.v_scale = max(floor(output_height / max(state.full_height, 1.0)), 1.0);
    state.effective_double_refresh = (double_refresh > 1.5
        || (double_refresh > 0.5 && field_rate <= 55.0)) ? 1.0 : 0.0;
    state.subframe_field_offset = 0.0;
    if (state.is_interlaced > 0.5 && total_subframes > 1u && state.effective_double_refresh > 0.5)
        state.subframe_field_offset = float(current_subframe);
    state.line_period = (state.is_interlaced > 0.5) ? state.v_scale * 2.0 : state.v_scale;
    state.num_blanks = max(state.line_period - 1.0, 0.0);
    state.is_odd_blanks = mod(state.num_blanks, 2.0) > 0.5 ? 1.0 : 0.0;
    state.data_top_scaled = 0.0;
    return state;
}

float framev_blank_mix(float blank_index, float line_period, FrameVState state, float blank_weight)
{
    float blank_center = blank_index + 0.5;
    float blank_mix = blank_weight / 100.0;
    if (state.num_blanks > 1.0) {
        float dist_current = blank_center - 0.5;
        float dist_next = (line_period + 0.5) - blank_center;
        float min_dist = min(dist_current, dist_next);
        float max_min_dist = line_period / 2.0;
        float weight_factor = min_dist / max_min_dist;
        float sum_of_dists = state.is_odd_blanks > 0.5
            ? (state.num_blanks + 1.0) * (state.num_blanks + 1.0) / 4.0
            : state.num_blanks * (state.num_blanks + 2.0) / 4.0;
        float sum_weights = 2.0 * sum_of_dists / line_period;
        blank_mix *= weight_factor / sum_weights * state.num_blanks;
    }
    return blank_mix;
}

vec3 framev_sample_source(sampler2D source, vec4 source_size, float output_x, float source_y)
{
    if (output_x < 0.0 || output_x >= source_size.x || source_y < 0.0 || source_y >= source_size.y)
        return vec3(0.0);
    vec2 source_tex = (vec2(floor(output_x), floor(source_y)) + 0.5) * source_size.zw;
    return texture(source, source_tex).rgb;
}

vec3 framev_sample(sampler2D source, sampler2D feedback, vec4 source_size, float output_x,
    float output_y, FrameVState state, bool has_subframes, float blank_weight)
{
    float effective_field = state.field + state.subframe_field_offset;
    float field_phase_offset = (state.is_interlaced > 0.5)
        ? mod(effective_field, 2.0) * state.v_scale : 0.0;
    float scaled_signal_y = output_y - state.data_top_scaled;
    float original_y = floor(scaled_signal_y / state.line_period);
    if (scaled_signal_y < 0.0 || original_y < 0.0 || original_y >= ceil(state.frame_height))
        return vec3(0.0);
    float v_scanline_offset = mod(scaled_signal_y - field_phase_offset, state.line_period);
    if (state.is_interlaced > 0.5 && state.effective_double_refresh > 0.5
        && !has_subframes && v_scanline_offset >= 1.0) {
        return framev_sample_source(feedback, source_size, output_x, original_y);
    }
    vec3 base = framev_sample_source(source, source_size, output_x, original_y);
#ifdef OPTION_NOSCANLINES
    return base;
#endif
    if (v_scanline_offset < 1.0)
        return base;
    float blank_mix = framev_blank_mix(floor(v_scanline_offset), state.line_period, state, blank_weight);
    return mix(base, vec3(0.0), blank_mix);
}

float framev_average_gain(FrameVState state, bool has_subframes, float blank_weight)
{
#ifdef OPTION_NOSCANLINES
    return 1.0;
#endif
    if (state.is_interlaced > 0.5 && state.effective_double_refresh > 0.5 && !has_subframes)
        return 1.0;
    float num_blanks_local = max(state.line_period - 1.0, 0.0);
    float base = blank_weight / 100.0;
    float avg_blank_mix = (state.line_period > 0.0) ? base * (num_blanks_local / state.line_period) : 0.0;
    return clamp(1.0 - avg_blank_mix, 0.0, 1.0);
}

#endif  // FRAMEV_RENDER_INC
