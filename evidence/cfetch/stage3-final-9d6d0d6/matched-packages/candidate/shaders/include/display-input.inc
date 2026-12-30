// Filename: display-input.inc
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
// Display input handling

#ifndef DISPLAY_INPUT_INC
#define DISPLAY_INPUT_INC

// Masks for different monitor modes, RGBS input
const vec4 BW_MASKS_RGBS[7] = vec4[7](
    vec4(1.0, 1.0, 1.0, 1.0),  // RGB
    vec4(1.0, 0.0, 0.0, 1.0),  // R
    vec4(0.0, 1.0, 0.0, 1.0),  // G
    vec4(0.0, 0.0, 1.0, 1.0),  // B
    vec4(1.0, 1.0, 0.0, 1.0),  // RG
    vec4(1.0, 0.0, 1.0, 1.0),  // RB
    vec4(0.0, 1.0, 1.0, 1.0)   // GB
);

// Vectors for different monitor modes, RGBS input
const vec4 BW_VECTORS_RGBS[7] = vec4[7](
    vec4(0.299, 0.587, 0.114, 0.0),  // R+G+B
    vec4(1.0, 0.0, 0.0, 0.0),  // R
    vec4(0.0, 1.0, 0.0, 0.0),  // G
    vec4(0.0, 0.0, 1.0, 0.0),  // B
    vec4(0.337, 0.663, 0.0, 0.0),  // R+G
    vec4(0.724, 0.0, 0.276, 0.0),  // R+B
    vec4(0.0, 0.837, 0.163, 0.0)   // G+B
);

// Masks for different monitor modes, YPbPr input
const vec3 BW_MASKS_YPBPR[7] = vec3[7](
    vec3(1.0, 1.0, 1.0),  // YPbPr
    vec3(1.0, 0.0, 0.0),  // Y
    vec3(0.0, 1.0, 0.0),  // Pb
    vec3(0.0, 0.0, 1.0),  // Pr
    vec3(1.0, 1.0, 0.0),  // YPb
    vec3(1.0, 0.0, 1.0),  // YPr
    vec3(0.0, 1.0, 1.0)   // PbPr
);

// Offsets for different monitor modes, YPbPr input
const vec3 BW_OFFSETS_YPBPR[7] = vec3[7](
    vec3(0.0, 0.5, 0.5),  // Y+Pb+Pr
    vec3(0.0, 0.0, 0.0),  // Y
    vec3(0.0, 0.5, 0.0),  // Pb
    vec3(0.0, 0.0, 0.5),  // Pr
    vec3(0.0, 0.5, 0.0),  // Y+Pb
    vec3(0.0, 0.0, 0.5),  // Y+Pr
    vec3(0.0, 0.5, 0.5)   // Pb+Pr
);

// Vectors for different monitor modes, YPbPr input
const vec3 BW_VECTORS_YPBPR[7] = vec3[7](
    vec3(0.587, 0.114, 0.299),  // Y+Pb+Pr
    vec3(1.0, 0.0, 0.0),  // Y
    vec3(0.0, 1.0, 0.0),  // Pb
    vec3(0.0, 0.0, 1.0),  // Pr
    vec3(0.837, 0.163, 0.0),  // Y+Pb
    vec3(0.724, 0.0, 0.276),  // Y+Pr
    vec3(0.0, 0.276, 0.724)   // Pb+Pr
);

// Masks for different monitor modes, YC input
const vec2 BW_MASKS_YC[3] = vec2[3](
    vec2(1.0, 1.0),  // YC
    vec2(1.0, 0.0),  // Y
    vec2(0.0, 1.0)  // C
);

// Offsets for different monitor modes, 2-channel input
const vec2 BW_OFFSETS_YC[3] = vec2[3](
    vec2(0.0, 0.0),  // Y+C
    vec2(0.0, 0.0),  // Y
    vec2(0.0, 0.33)   // C
);

// Vectors for different monitor modes, 2-channel input
const vec2 BW_VECTORS_YC[3] = vec2[3](
    vec2(0.752, 0.752),  // Y+C
    vec2(1.0, 0.0),  // Y
    vec2(0.0, 1.52)  // C
);

// Get monitor luma from RGBS input
//
// Parameters:
//   - vec4 rgbs: The RGBS input signal
//   - int bw_mode: The monitor mode index
// Returns:
//   - float: The luma value of the RGBS input
float bw_y_rgbs(vec4 rgbs, int bw_mode)
{
    return dot(rgbs * BW_MASKS_RGBS[bw_mode], BW_VECTORS_RGBS[bw_mode]);
}

// Get monitor luma from YPbPr input
//
// Parameters:
//   - vec3 ypbpr: The YPbPr input signal
//   - int bw_mode: The monitor mode index
// Returns:
//   - float: The luma value of the YPbPr input
float bw_y_ypbpr(vec3 ypbpr, int bw_mode)
{
    return dot((ypbpr + BW_OFFSETS_YPBPR[bw_mode]) * BW_MASKS_YPBPR[bw_mode], BW_VECTORS_YPBPR[bw_mode]);
}

// Get monitor luma from YC input
//
// Parameters:
//   - vec2 yc: The YC input signal
//   - int bw_mode: The monitor mode index
// Returns:
//   - float: The luma value of the YC input
float bw_y_yc(vec2 yc, int bw_mode)
{
    return dot((yc + BW_OFFSETS_YC[bw_mode]) * BW_MASKS_YC[bw_mode], BW_VECTORS_YC[bw_mode]);
}

#endif  // DISPLAY_INPUT_INC
