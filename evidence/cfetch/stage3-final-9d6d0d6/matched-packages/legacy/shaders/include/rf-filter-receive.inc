// Filename: rf-filter-receive.inc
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

#include "rf-filter.inc"

#ifndef RF_FILTER_RECEIVE_INC
#define RF_FILTER_RECEIVE_INC

// Filter packed IQ and return only the real output the detector consumes.
vec4 rf_filter_receive_sample(
    sampler2D source, vec2 source_size, vec2 pixel,
    float iq_width, float iq_length, float texture_fits, vec4 design
)
{
    float index = pixel.y * iq_width + pixel.x;
    if (texture_fits < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    if (pixel.x >= iq_width || index >= iq_length)
        return vec4(0.0);

    float limit = iq_length - 1.0;
    float filtered = rf_filter_tap(design, 0).x *
        fetch_input_sample(source, source_size, index, iq_width, limit).r;
    for (int k = 1; k < IQ_RF_HALF_TAPS; ++k) {
        vec2 tap = rf_filter_tap(design, k);
        vec2 before = fetch_input_sample(source, source_size, index - float(k), iq_width, limit).rg;
        vec2 after = fetch_input_sample(source, source_size, index + float(k), iq_width, limit).rg;
        filtered += tap.x * (before.x + after.x) - tap.y * (before.y - after.y);
    }
    return vec4(filtered * design.z, 0.0, 0.0, 1.0);
}

#endif  // RF_FILTER_RECEIVE_INC
