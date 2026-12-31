// Filename: sys-sync-render.inc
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

#include "raster-mapping.inc"

#ifndef SYS_SYNC_RENDER_INC
#define SYS_SYNC_RENDER_INC

struct SyncRenderParameters {
    vec2 source_size;
    vec2 output_size;
    float original_width;
    float base_frame_width;
    float frame_height;
    float active_left_base;
    float active_top;
    float active_source_height;
    float clock_factor;
    float clocks_per_line;
    float data_length;
    float packed_width;
    float texture_fits;
    int timing_mode;
    vec2 sync_dimensions;
    vec4 raster_pattern;
    ivec2 raster_exceptions;
    float sync_type;
};

const float BLANKING_APPROX_FRACTION = 0.07;

vec4 fetch_source_texel(sampler2D source, vec2 source_size, int x, int y)
{
    if (x < 0 || y < 0 || x >= int(source_size.x) || y >= int(source_size.y))
        return vec4(0.0);

    return texelFetch(source, ivec2(x, y), 0);
}

vec4 sys_sync_render(sampler2D source, vec2 tex_coord, SyncRenderParameters p)
{
    vec2 UV = tex_coord * p.output_size;
    int output_x_i = int(floor(UV.x));
    int output_y_i = int(floor(UV.y));
    float output_x = floor(UV.x);
    float output_y = floor(UV.y);

    vec4 sample_in = fetch_source_texel(source, p.source_size, output_x_i, output_y_i);

    if (p.texture_fits < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    float sample_index = output_y * p.packed_width + output_x;
    if (output_x >= p.packed_width || sample_index >= p.data_length)
        return vec4(0.0);
    vec2 raster = raster_pixel_position(
        p.base_frame_width, p.raster_pattern, p.raster_exceptions, sample_index);
    output_x = raster.x;
    output_y = raster.y;
    output_y_i = int(output_y);

    float frame_height_int = ceil(p.frame_height);
    bool in_frame_x = output_x >= 0.0;
    bool in_frame_y = output_y >= 0.0 && output_y < frame_height_int;
    bool in_frame = in_frame_x && in_frame_y;

    int clock_factor_int = max(int(floor(p.clock_factor + 0.5)), 1);
    int phase_step_clocks_int = int(floor(p.clocks_per_line + 0.5)) % clock_factor_int;
    int row_phase_clocks_int = (output_y_i * phase_step_clocks_int) % clock_factor_int;
    float phase_clocks = p.timing_mode == 0 ? float(row_phase_clocks_int) : 0.0;

    float base_x = output_x;
    float source_x_base = (base_x - p.active_left_base - phase_clocks) / max(p.clock_factor, 1.0);
    bool in_active_x = source_x_base >= 0.0 && source_x_base < p.original_width;
    bool in_active_y = output_y >= p.active_top
        && output_y < p.active_top + p.active_source_height;
    bool in_active = in_frame && in_active_x && in_active_y;

    float h_phase = base_x / max(p.base_frame_width, 1.0);
    float v_phase = output_y / max(p.frame_height, 1.0);

    bool in_h_blanking_window = h_phase >= 0.0 && h_phase < BLANKING_APPROX_FRACTION;
    bool in_v_blanking_window = v_phase >= 0.0 && v_phase < BLANKING_APPROX_FRACTION;

    bool h_sync = !in_active_x && in_frame_x && in_h_blanking_window;
    bool v_sync = !in_active_y && in_frame_y && in_v_blanking_window;
    if (p.timing_mode > 0) {
        h_sync = in_frame && base_x < p.sync_dimensions.x;
        v_sync = in_frame && output_y < p.sync_dimensions.y;
    }
    bool blanking_active = h_sync || v_sync;
    bool sync_pulse = h_sync != v_sync;

    vec3 color = blanking_active ? vec3(0.0) : sample_in.rgb;
    float alpha = sample_in.a;

    const float sync_ref_low = 0.0;
    const float sync_ref_ttl = -1.4;
    const float sync_ref_csync = -0.4;

    if (p.sync_type < 0.5) {
        // CSync/RGBHV: Alpha channel carries sync information
        alpha = sync_pulse ? sync_ref_csync : sync_ref_low;
    } else if (p.sync_type < 1.5) {
        // TTL: Alpha channel carries sync information
        alpha = sync_pulse ? sync_ref_ttl : sync_ref_low;
    } else {
        // RGsB: sync rides on green; alpha is zero.
        color.g += sync_pulse ? sync_ref_csync : sync_ref_low;
        alpha = sync_ref_low;
    }

    return vec4(color, alpha);
}

#endif  // SYS_SYNC_RENDER_INC
