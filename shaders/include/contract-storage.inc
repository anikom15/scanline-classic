// Filename: contract-storage.inc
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

#include "fp32x-scaling.inc"

#ifndef CONTRACT_STORAGE_INC
#define CONTRACT_STORAGE_INC

// Offset from the first stored sample to the exact physical line boundary.
float contract_hsync_sample_offset(
    float clock_line_start, float base_width, float output_width, float stored_line_start)
{
    uint clocks = uint(clock_line_start);
    uint nominal = uint(base_width);
    uint stored = uint(stored_line_start);
    float residual;
    if (!fp32x_scaled_residual_rn64(
            clocks, output_width, nominal, stored, residual))
        return 0.0;
    return residual;
}

// Convert a row's wrapped integer-clock carry to samples at the output rate.
float contract_row_carry_sample_offset(int row, float line_carry_clocks,
    float clock_factor, float sample_ratio)
{
    int carry = int(line_carry_clocks);
    int factor = int(clock_factor);
    int row_carry = (factor > 0) ? (row * carry) % factor : 0;
    return float(row_carry) * sample_ratio;
}

// texture_size is the allocated 2D extent; data_length is the number of packed
// samples and width is the positive chosen row width.
bool contract_pixel_texture_fits(vec2 texture_size, float data_length, float width)
{
    return texture_size.x >= width && texture_size.y >= ceil(ceil(data_length) / width);
}

#endif  // CONTRACT_STORAGE_INC
