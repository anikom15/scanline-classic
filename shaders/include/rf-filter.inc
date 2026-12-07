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

// Causal consumer tap n of a channel; tracking is the scaled shelf amount.
vec2 rf_cheb_tap(int set, float tracking, int n)
{
    vec4 tap = RF_CHEB_RESPONSE[set * RF_CHEB_TAPS + n];
    return tap.xy + tracking * tap.zw;
}

// Response of the causal taps at omega radians per sample.
vec2 rf_cheb_response(int set, float tracking, float omega)
{
    vec2 response = vec2(0.0);
    for (int n = 0; n < RF_CHEB_TAPS; ++n) {
        vec2 tap = rf_cheb_tap(set, tracking, n);
        float angle = omega * float(n);
        vec2 z = vec2(cos(angle), -sin(angle));
        response += vec2(tap.x * z.x - tap.y * z.y, tap.x * z.y + tap.y * z.x);
    }
    return response;
}

// Eight-point Lagrange interpolation of the already filtered signal.
float rf_cheb_interpolation_weight(int tap, float fraction)
{
    float position = float(tap - 3);
    float weight = 1.0;
    for (int j = 0; j < 8; ++j) {
        if (j != tap)
            weight *= (fraction - float(j - 3)) / (position - float(j - 3));
    }
    return weight;
}

// Choose the phase-correct advance nearest the real output's DC group delay.
// The interpolator's actual phase is included in the fractional adjustment.
// Returns the whole-sample advance and the eight interpolation weights.
bool rf_cheb_alignment(int set, float tracking, float color_hz, float sample_rate,
                       out float whole, out vec4 weights_low, out vec4 weights_high)
{
    whole = 0.0;
    weights_low = vec4(0.0, 0.0, 0.0, 1.0);
    weights_high = vec4(0.0);
    if (set < 0 || set >= IQ_RF_SETS ||
        !(sample_rate > 0.0) || isinf(sample_rate) || isnan(color_hz) || isinf(color_hz) ||
        color_hz < 0.0 || color_hz >= 0.5 * sample_rate)
        return false;
    // Unit carrier gain makes Re(sum n h[n]) the real output's DC group delay.
    float delay = RF_CHEB_DELAY[set].x + tracking * RF_CHEB_DELAY[set].y;
    float advance = delay;
    if (color_hz > 0.0) {
        float omega = 2.0 * PI * color_hz / sample_rate;
        vec2 plus = rf_cheb_response(set, tracking, omega);
        vec2 minus = rf_cheb_response(set, tracking, -omega);
        vec2 real_response = 0.5 * (plus + vec2(minus.x, -minus.y));
        // A suppressed subcarrier has no meaningful phase to align.
        if (dot(real_response, real_response) > EPS * EPS) {
            float phase = atan(real_response.y, real_response.x);
            float cycles = floor((omega * delay + phase) / (2.0 * PI) + 0.5);
            float ideal = (2.0 * PI * cycles - phase) / omega;
            float desired_phase = omega * (ideal - floor(ideal));
            float lo = 0.0;
            float hi = 1.0;
            for (int i = 0; i < 16; ++i) {
                float fraction = 0.5 * (lo + hi);
                vec2 response = vec2(0.0);
                for (int tap = 0; tap < 8; ++tap) {
                    float angle = omega * float(tap - 3);
                    response += rf_cheb_interpolation_weight(tap, fraction) *
                        vec2(cos(angle), sin(angle));
                }
                if (atan(response.y, response.x) < desired_phase)
                    lo = fraction;
                else
                    hi = fraction;
            }
            advance = floor(ideal) + 0.5 * (lo + hi);
        }
    }
    whole = floor(advance);
    float fraction = advance - whole;
    weights_low = vec4(rf_cheb_interpolation_weight(0, fraction),
                       rf_cheb_interpolation_weight(1, fraction),
                       rf_cheb_interpolation_weight(2, fraction),
                       rf_cheb_interpolation_weight(3, fraction));
    weights_high = vec4(rf_cheb_interpolation_weight(4, fraction),
                        rf_cheb_interpolation_weight(5, fraction),
                        rf_cheb_interpolation_weight(6, fraction),
                        rf_cheb_interpolation_weight(7, fraction));
    return true;
}

// The truncated causal response is interpolated by the vertex weights to align
// its delayed result to the raster. Input samples outside the current frame are
// zero-filled, including lookahead at the end. The real (zero-Q) input yields IQ.
vec4 rf_cheb_consumer_sample(
    sampler2D source, vec2 source_size, vec2 pixel, float iq_width, float iq_length,
    float texture_fits, int set, float tracking, float whole,
    vec4 weights_low, vec4 weights_high
)
{
    float index = pixel.y * iq_width + pixel.x;
    if (texture_fits < 0.5)
        return vec4(1.0, 0.0, 1.0, 1.0);
    if (pixel.x >= iq_width || index >= iq_length)
        return vec4(0.0);

    float weights[8] = float[](weights_low.x, weights_low.y, weights_low.z, weights_low.w,
                               weights_high.x, weights_high.y, weights_high.z, weights_high.w);
    // Output = sum_j w_j y[base - 3 + j], with y the causal response to x.
    int base = int(index) + int(whole);
    vec2 result = vec2(0.0);
    for (int q = 0; q < RF_CHEB_TAPS + 7; ++q) {
        int position = base + 4 - q;
        if (position < 0)
            break;
        if (float(position) >= iq_length)
            continue;
        vec2 tap = vec2(0.0);
        for (int j = 0; j < 8; ++j) {
            int n = q + j - 7;
            if (n >= 0 && n < RF_CHEB_TAPS)
                tap += weights[j] * rf_cheb_tap(set, tracking, n);
        }
        result += tap * fetch_input_sample(source, source_size, float(position),
            iq_width, iq_length - 1.0).r;
    }
    return vec4(result, 0.0, 1.0);
}

#endif  // RF_FILTER_INC
