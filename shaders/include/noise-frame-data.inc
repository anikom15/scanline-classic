// Filename: noise-frame-data.inc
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

#include "p64-width.inc"

#ifndef NOISE_FRAME_DATA_INC
#define NOISE_FRAME_DATA_INC

struct NoiseFrame
{
    double frame_width;
    P64Width frame_width_p64;
    float data_length;
    float storage_width;
    float texture_fits;
    float max_lod;
};

#endif  // NOISE_FRAME_DATA_INC
