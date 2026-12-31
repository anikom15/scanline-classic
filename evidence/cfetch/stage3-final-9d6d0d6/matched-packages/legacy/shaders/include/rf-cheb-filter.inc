// Filename: rf-cheb-filter.inc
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
#include "rf-cheb-taps.inc"

#ifndef RF_CHEB_FILTER_INC
#define RF_CHEB_FILTER_INC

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

#endif  // RF_CHEB_FILTER_INC
