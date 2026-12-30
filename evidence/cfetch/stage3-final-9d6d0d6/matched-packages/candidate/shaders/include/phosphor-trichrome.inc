// Filename: phosphor-trichrome.inc
//
// Copyright (C) 2023, 2025, 2026 W. M. Martinez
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
#include "color.inc"

#ifndef PHOSPHOR_TRICHROME_INC
#define PHOSPHOR_TRICHROME_INC

void phosphor_decay_parameters(vec3 decay_10, vec3 decay_0p1, out vec3 n, out vec3 tau)
{
    vec3 t10 = max(0.001 * decay_10, vec3(EPS));
    vec3 t0p1 = max(decay_0p1, vec3(0.01));
    vec3 R = t0p1 / t10;
    vec3 a = (-1.0 + sqrt(4.0 * R - 3.0)) / 2.0;
    n = log(10.0) / log(a);
    tau = t10 / (pow(vec3(10.0), 1.0 / n) - 1.0);
}

vec3 phosphor_luma_weights(float preset, vec2 red, vec2 green, vec2 blue, vec2 white)
{
    mat3 RGB_to_XYZ;
#ifdef OPTION_NOCOLOR
    RGB_to_XYZ = sRGB_TO_XYZ;
#else
    if (preset < 0.5) {
        vec3 ref_XYZ = xyY_to_XYZ(vec3(white, 1.0));
        vec3 red_XYZ = xyY_to_XYZ(vec3(red, 1.0));
        vec3 green_XYZ = xyY_to_XYZ(vec3(green, 1.0));
        vec3 blue_XYZ = xyY_to_XYZ(vec3(blue, 1.0));
        RGB_to_XYZ = get_RGB_to_XYZ(red_XYZ, green_XYZ, blue_XYZ, ref_XYZ);
    } else if (preset < 1.5) {
        RGB_to_XYZ = SMPTE_C_TO_XYZ;
    } else if (preset < 2.5) {
        RGB_to_XYZ = NTSC_J_TO_XYZ;
    } else if (preset < 3.5) {
        RGB_to_XYZ = EBU_TO_XYZ;
    } else {
        RGB_to_XYZ = sRGB_TO_XYZ;
    }
#endif
    return vec3(RGB_to_XYZ[0][1], RGB_to_XYZ[1][1], RGB_to_XYZ[2][1]);
}

vec3 phosphor_persistence(vec3 x, vec3 tau, vec3 n)
{
    vec3 decay = pow(1.0 + 1.0 / tau * pow(x, 1.0 / n), n);
    return min(x / max(decay, vec3(EPS)), x * (1.0 - EPS));
}

#endif  // PHOSPHOR_TRICHROME_INC
