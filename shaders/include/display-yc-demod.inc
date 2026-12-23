// Filename: display-yc-demod.inc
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
#include "dsp.inc"
#include "p64-raster.inc"

#ifndef DISPLAY_YC_DEMOD_INC
#define DISPLAY_YC_DEMOD_INC

// Demodulates the current chroma sample before optional PAL delay-line mixing.
//
// Parameters:
//   - `width`, `pattern`, `exceptions`: raster geometry for the sample
//   - `sample_index`: index of the input sample
//   - `fsc`, `fs`, `initial_phase`: subcarrier frequency, sample rate and initial phase
//   - `decoder_pal`: PAL alternation selector
//   - `tint`: user tint in degrees
//   - `chroma`: input chroma voltage
//   - `raster`, `phase`, `phase_with_hue`, `pal_v_sign`: intermediate values for delay-line mixing
//
// Returns: the two demodulated chroma components
vec2 display_yc_demod_simple(P64Width width, vec4 pattern, ivec2 exceptions,
    float sample_index, float fsc, float fs, float initial_phase, float decoder_pal,
    float tint, float chroma, out vec2 raster, out float phase,
    out float phase_with_hue, out float pal_v_sign)
{
    phase = 2.0 * PI * carrier_phase(sample_index, fsc, fs, initial_phase);
    raster = p64_raster_position(width, pattern, exceptions, sample_index);
    // PAL V-axis alternation is applied after delay-line component separation.
    pal_v_sign = 1.0 - 2.0 * floor(mod(raster.y, 2.0)) * decoder_pal;
    float c_phase = PI * tint / 180.0;
    phase_with_hue = phase + c_phase;
    return vec2(2.0 * chroma * sin(phase_with_hue),
        pal_v_sign * 2.0 * chroma * cos(phase_with_hue));
}

#endif
