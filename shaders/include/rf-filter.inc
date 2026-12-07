// Filename: rf-filter.inc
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

#include "common.inc"
#include "dsp.inc"
#include "rf-taps.inc"

#ifndef RF_FILTER_INC
#define RF_FILTER_INC

const int IQ_RF_KIND_RECEIVER = 0;
const int IQ_RF_KIND_CONSUMER = 1;
const int IQ_RF_KIND_VSB = 2;

// set is a generated IQ_RF_SET_* channel. Returns false for an unknown channel or,
// for the consumer transmitter, a tracking percentage outside [0, 100]. design is
// (first IQ_RF_TAPS index, shelf tracking, output normalization, unused).
bool rf_filter_design(int set, float tracking_percent, bool transmitter, bool vsb,
                      out vec4 design)
{
    design = vec4(0.0);
    bool consumer = transmitter && !vsb;
    if (set < 0 || set >= IQ_RF_SETS ||
        (consumer && !(tracking_percent >= 0.0 && tracking_percent <= 100.0)))
        return false;
    int kind = !transmitter ? IQ_RF_KIND_RECEIVER : (vsb ? IQ_RF_KIND_VSB : IQ_RF_KIND_CONSUMER);
    float tracking = consumer ? tracking_percent * IQ_RF_TRACKING_SCALE : 0.0;
    design = vec4(float((set * 3 + kind) * IQ_RF_HALF_TAPS), tracking,
                  1.0 / (1.0 + tracking * IQ_RF_SHELF_GAIN[set]), 0.0);
    return true;
}

// Half kernel tap k of a design; the real part is even and the imaginary part odd.
vec2 rf_filter_tap(vec4 design, int k)
{
    vec4 tap = IQ_RF_TAPS[int(design.x) + k];
    return tap.xy + design.y * tap.zw;
}

// Filter the real (zero-Q) transmitter input into packed IQ. Invalid
// allocations are magenta and padding is zero.
vec4 rf_filter_transmit_sample(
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
    vec2 filtered = vec2(rf_filter_tap(design, 0).x *
        fetch_input_sample(source, source_size, index, iq_width, limit).r, 0.0);
    for (int k = 1; k < IQ_RF_HALF_TAPS; ++k) {
        vec2 tap = rf_filter_tap(design, k);
        float before = fetch_input_sample(source, source_size, index - float(k), iq_width, limit).r;
        float after = fetch_input_sample(source, source_size, index + float(k), iq_width, limit).r;
        filtered += vec2(tap.x * (before + after), tap.y * (before - after));
    }
    return vec4(filtered * design.z, 0.0, 1.0);
}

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

#endif  // RF_FILTER_INC
