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

// IQ_TX_FILTER_MODE values.
const float IQ_TX_FILTER_CONSUMER = 0.0;
const float IQ_TX_FILTER_BROADCAST = 1.0;
const float IQ_TX_FILTER_LEGACY = 2.0;

// set is a generated IQ_RF_SET_* channel; the receiver ignores filter_mode.
// Returns false for an unknown channel or transmitter mode, or for a consumer or
// legacy transmitter with a tracking percentage outside [0, 100]. design is
// (first IQ_RF_TAPS index, shelf tracking, output normalization, causal
// Chebyshev channel or -1 for the Hamming taps).
bool rf_filter_design(int set, float tracking_percent, bool transmitter, float filter_mode,
                      out vec4 design)
{
    design = vec4(0.0);
    bool vsb = transmitter && filter_mode == IQ_TX_FILTER_BROADCAST;
    bool chebyshev = transmitter && filter_mode == IQ_TX_FILTER_CONSUMER;
    bool tracked = chebyshev || (transmitter && filter_mode == IQ_TX_FILTER_LEGACY);
    if (set < 0 || set >= IQ_RF_SETS || (transmitter && !vsb && !tracked) ||
        (tracked && !(tracking_percent >= 0.0 && tracking_percent <= 100.0)))
        return false;
    int kind = !transmitter ? IQ_RF_KIND_RECEIVER : (vsb ? IQ_RF_KIND_VSB : IQ_RF_KIND_CONSUMER);
    float tracking = tracked ? tracking_percent * IQ_RF_TRACKING_SCALE : 0.0;
    design = vec4(float((set * 3 + kind) * IQ_RF_HALF_TAPS), tracking,
                  1.0 / (1.0 + tracking * IQ_RF_SHELF_GAIN[set]), chebyshev ? float(set) : -1.0);
    return true;
}

// Half kernel tap k of a design; the real part is even and the imaginary part odd.
vec2 rf_filter_tap(vec4 design, int k)
{
    vec4 tap = IQ_RF_TAPS[int(design.x) + k];
    return tap.xy + design.y * tap.zw;
}

#endif  // RF_FILTER_INC
