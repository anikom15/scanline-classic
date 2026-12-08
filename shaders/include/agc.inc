// Filename: agc.inc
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

#include "clamp.inc"

#ifndef AGC_INC
#define AGC_INC

vec4 agc_sample(sampler2D source, vec2 source_size, vec2 pixel,
    ClampState state, int mode, vec2 original_size, uint frame, bool bypass,
    float horizontal_count, float setup)
{
    if ((bypass ? state.texture_fits : state.valid) < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    float x = floor(pixel.x);
    float index = floor(pixel.y) * state.packed_width + x;
    if (x >= state.packed_width || index >= state.data_length)
        return vec4(0.0);
    if (bypass)
        return fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0);

    vec4 sync;
    vec4 porch;
    if (isnan(setup) || isinf(setup)
        || !clamp_reference(source, source_size, index, state, mode, original_size.x,
            frame, horizontal_count, true, sync)
        || !clamp_reference(source, source_size, index, state, mode, original_size.x,
            frame, horizontal_count, false, porch))
        return vec4(1.0, 0.0, 1.0, 1.0);
    float measured = sync.r - porch.r;
    if (!(measured < -EPS) || isinf(measured))
        return vec4(1.0, 0.0, 1.0, 1.0);
    float value = fetch_input_sample(source, source_size, index, state.packed_width, state.data_length - 1.0).r;
    float output_value = value * (-0.4 - 0.075 * setup) / measured;
    if (isnan(output_value) || isinf(output_value) || abs(output_value) > 65504.0)
        return vec4(1.0, 0.0, 1.0, 1.0);
    return vec4(output_value, 0.0, 0.0, 1.0);
}

#endif  // AGC_INC
