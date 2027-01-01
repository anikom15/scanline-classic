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
    state.data_top_scaled = 0.0;
    return state;
}

// Returns the fraction of light one output row of a line period keeps. Row zero is the lit row;
// every blank row is darkened alike, so the line emits what framev_average_gain() reports.
float framev_row_gain(float row, float blank_weight)
{
    return row < 1.0 ? 1.0 : 1.0 - blank_weight / 100.0;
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
    return base * framev_row_gain(v_scanline_offset, blank_weight);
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

// Limits the make-up gain a scanline pattern asks for, as the beam cannot brighten without bound.
// Gains up to two are kept. Above two the gain follows the soft limiter's tanh knee, whose
// headroom runs from none at 0 percent (a hard limit of two) to unbounded at 100 percent.
float framev_limited_gain(float gain, float limit_percent)
{
    const float KNEE = 2.0;
    float range = clamp(limit_percent * 0.01, 0.0, 1.0);
    if (gain <= KNEE || range >= 1.0)
        return gain;
    if (range <= 0.0)
        return KNEE;
    float headroom = KNEE * range / (1.0 - range);
    return KNEE + headroom * tanh((gain - KNEE) / headroom);
}

#endif  // FRAMEV_RENDER_INC
