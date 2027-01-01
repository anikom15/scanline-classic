// Filename: sys-yc3-pixel-render.inc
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

#include "dsp.inc"
#include "raster-mapping.inc"
#include "sys-yc-modulate.inc"

#include "diagnostic.inc"

#ifndef SYS_YC3_PIXEL_RENDER_INC
#define SYS_YC3_PIXEL_RENDER_INC

struct SysYC3PixelRenderParameters {
    vec2 output_size;
    float frame_width;
    float data_length;
    float storage_width;
    float texture_fits;
    float phase;
    float fs;
    float fsc;
    vec4 raster_pattern;
    ivec2 raster_exception;
    float pal;
    float encoder_setup;
    float carrier_shape;
    bool bypass;
};

vec4 sys_yc3_pixel_render(sampler2D source, vec2 tex_coord, SysYC3PixelRenderParameters p)
{
    if (p.texture_fits < 0.5)
        return diagnostic_luma(diagnostic_input_alpha(source, tex_coord * p.output_size));
    if (p.bypass)
        return texture(source, tex_coord);
    if (isnan(p.phase) || isinf(p.phase))
        return diagnostic_luma(diagnostic_input_alpha(source, tex_coord * p.output_size));

    vec2 UV = tex_coord * p.output_size;
    float sample_x = floor(UV.x);
    float sample_y = floor(UV.y);
    if (sample_x >= p.storage_width)
        return vec4(0.0);
    float sample_index = sample_y * p.storage_width + sample_x;
    if (sample_index >= p.data_length)
        return vec4(0.0);

    vec4 ybrs = fetch_input_sample(source, p.output_size, sample_index,
        p.storage_width, ceil(p.data_length) - 1.0);
    vec2 raster = raster_pixel_position(
        p.frame_width, p.raster_pattern, p.raster_exception, sample_index);
    vec3 yc3 = modulate_sys_component_yc3(
        ybrs.rgb, sample_index, raster.y, p.fsc, p.fs, p.phase,
        p.pal, p.encoder_setup, p.carrier_shape);
    return vec4(yc3, ybrs.a);
}

#endif  // SYS_YC3_PIXEL_RENDER_INC
