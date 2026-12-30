// Filename: display-ybr-design.inc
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

#include "common.inc"
#include "filter-taps.inc"
#include "window.inc"

#ifndef DISPLAY_YBR_DESIGN_INC
#define DISPLAY_YBR_DESIGN_INC

const float KAISER_ATTEN_DB = 40.0;

// Return the odd tap count shared by the design and the transported window.
float display_ybr_kaiser_taps(float cutoff_mhz, float stopband_mhz, float sample_rate)
{
    return display_kaiser_taps(cutoff_mhz * 1.0e6, stopband_mhz * 1.0e6,
        max(sample_rate, EPS), KAISER_ATTEN_DB, float(DISPLAY_YBR_FILTER_MAX_TAPS));
}

// Designs a Kaiser-windowed display filter. A too-narrow transition is widened
// by the shared minimum-transition rule without raising the cutoff.
//
// Parameters:
//   - `cutoff_mhz`: filter cutoff frequency in MHz
//   - `stopband_mhz`: stopband frequency in MHz
//   - `fs_out`: filter design sample rate in samples per second
//   - `delta`: output-to-input sample-width ratio, forwarded unchanged
//
// Returns: a KaiserFilter containing the normalized cutoff capped below
// Nyquist, odd tap count, beta, EPS-floored DC gain, and delta
KaiserFilter design_kaiser_filter(float cutoff_mhz, float stopband_mhz, float fs_out, float delta)
{
    KaiserFilter filt;

    float cutoff = cutoff_mhz * 1.0e6;
    filt.fc_norm = min(cutoff / max(fs_out, EPS), 0.5 - EPS);
    filt.beta = kaiser_beta_from_atten(KAISER_ATTEN_DB);
    filt.taps = display_ybr_kaiser_taps(cutoff_mhz, stopband_mhz, fs_out);
    filt.gain = max(kaiser_sinc_gain(filt.fc_norm, filt.taps, filt.beta), EPS);
    filt.Delta = delta;

    return filt;
}

#endif
