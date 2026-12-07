// Filename: rf-taps.inc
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
//
// IDE-only placeholders; update declarations when the generator's API changes.
// The build excludes this file and generates the runtime include separately.

#ifndef RF_TAPS_INC
#define RF_TAPS_INC

const int IQ_RF_SETS = 5;
const int IQ_RF_SET_M_N = 0;
const int IQ_RF_SET_B_G = 1;
const int IQ_RF_SET_H = 2;
const int IQ_RF_SET_I = 3;
const int IQ_RF_SET_D_K = 4;
const int IQ_RF_HALF_TAPS = 1;
const float IQ_RF_TRACKING_SCALE = 0.02;
const float IQ_RF_SHELF_GAIN[IQ_RF_SETS] = float[](0.0, 0.0, 0.0, 0.0, 0.0);
const vec4 IQ_RF_TAPS[15] = vec4[](
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0),
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0),
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0),
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0),
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0));
#ifdef OPTION_DEBUG
const int RF_CHEB_TAPS = 1;
const vec2 RF_CHEB_DELAY[IQ_RF_SETS] = vec2[](vec2(0.0), vec2(0.0), vec2(0.0), vec2(0.0), vec2(0.0));
const vec4 RF_CHEB_RESPONSE[IQ_RF_SETS] = vec4[](
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0),
    vec4(1.0, 0.0, 0.0, 0.0), vec4(1.0, 0.0, 0.0, 0.0));
#endif  // OPTION_DEBUG

#endif  // RF_TAPS_INC
