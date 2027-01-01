// Filename: noise-dac-setup.inc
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

// Timing resolution shared by the DAC stage passes. The includer provides the
// contract fetch, storage and raster includes first.

#include "noise-dac-render.inc"

#ifndef NOISE_DAC_SETUP_INC
#define NOISE_DAC_SETUP_INC

// Fill the timing fields of p from the timing send texture. Returns false when
// the contract is invalid or the data does not fit the textures; only
// texture_fits is then meaningful.
bool noise_dac_read_timing(sampler2D timing_texture, vec2 timing_size,
    vec2 source_size, vec2 output_size, out NoiseDACRenderParameters p)
{
    p.texture_fits = 0.0;
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return false;
    vec4 header = cfetch_timing_header(timing_texture);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? cfetch_timing_exception_layout(timing_texture) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout))
        return false;
    FrameHState timing = cfetch_timing_frameh_state(header.x, header,
        cfetch_timing_frame_geometry(timing_texture),
        cfetch_timing_frame_storage(timing_texture),
        cfetch_timing_active_placement(timing_texture),
        cfetch_timing_raster_pattern(timing_texture),
        exception_layout, cfetch_timing_raster_record(timing_texture));
    p.source_size = source_size;
    p.output_size = output_size;
    p.frame_width = timing.width;
    p.data_length = max(timing.data_length, 1.0);
    p.packed_width = timing.packed_width;
    p.raster_pattern = timing.pattern;
    p.raster_exception = timing.exception;
    p.texture_fits = timing.texture_fits
        * (timing.exception.x >= -1
            && contract_pixel_texture_fits(source_size, p.data_length, p.packed_width)
            && contract_pixel_texture_fits(output_size, p.data_length, p.packed_width) ? 1.0 : 0.0);
    return p.texture_fits >= 0.5;
}

#endif  // NOISE_DAC_SETUP_INC
