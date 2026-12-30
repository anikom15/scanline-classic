// Filename: noise-render-debug.inc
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

#include "noise-render.inc"

#ifndef NOISE_RENDER_DEBUG_INC
#define NOISE_RENDER_DEBUG_INC

#ifdef OPTION_DEBUG
struct NoiseRenderDebugParameters
{
    float bypass;
    float view_delta;
    float debug_lod;
    float sampling;
    float exponent;
    float gain;
};

vec4 noise_render_debug(sampler2D source, vec2 tex_coord, NoiseRenderParameters p, NoiseRenderDebugParameters noise_debug)
{
    vec4 sample_signal;
    int sample_index_i;
    if (!noise_render_input(source, tex_coord, p, sample_signal, sample_index_i))
        return sample_signal;
    if (noise_debug.bypass > 0.5)
        return sample_signal;
    int line_start;
    if (!noise_render_line_start(sample_index_i, p, line_start))
        return vec4(1.0, 0.0, 1.0, 1.0);
    if (noise_debug.view_delta > 0.5) {
        int debug_lod = int(floor(clamp(noise_debug.debug_lod, 0.0, p.frame.max_lod)));
        return noise_render_delta(source, sample_index_i, debug_lod, line_start, p, noise_debug.sampling);
    }
    vec4 mag_delta = noise_render_magnitude(source, sample_index_i, line_start, p,
        noise_debug.sampling, noise_debug.exponent);
    return noise_render_combine(sample_signal, mag_delta, p, noise_debug.gain, sample_index_i);
}
#endif  // OPTION_DEBUG

#endif  // NOISE_RENDER_DEBUG_INC
