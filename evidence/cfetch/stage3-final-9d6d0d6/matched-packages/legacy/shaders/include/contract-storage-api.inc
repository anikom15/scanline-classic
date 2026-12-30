// Filename: contract-storage-api.inc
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

#include "timing-properties.inc"
#include "timing-sample-data.inc"
#include "timing-storage-data.inc"
#include "contract-storage.inc"

#ifndef CONTRACT_STORAGE_API_INC
#define CONTRACT_STORAGE_API_INC

// Contract getters are independently callable; derive values from profile or
// leaf APIs rather than calling another `contract_*` getter.

// Computes generated profile storage from the authoritative binary32 width.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: binary32 row width
//
// Returns: rounded storage length, or NaN for invalid mode/height, invalid
//   width, out-of-bound results, or an exceptional field with an unknown width.
//   Arbitrary widths outside the shipped domains are not certified.
float contract_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    float width)
{
    vec4 geometry = timing_profile_storage_geometry(mode, height, frame_count, field_odd);
    float nominal = timing_profile_clocks_per_line(mode);
    if (!(geometry.x > 0.0 && nominal > 0.0 && width >= 1.0 && !isinf(width)))
        return uintBitsToFloat(0x7fc00000u);
    if (width == nominal)
        return geometry.x;
    if (geometry.y > 0.0) {
        float lines = geometry.y * 0.5;
        precise float product = width * lines;
        if (!(product < 16777216.0
                || (product == 16777216.0 && fma(width, lines, -product) <= 0.0)))
            return uintBitsToFloat(0x7fc00000u);
        float half_width = width * 0.5;
        float whole = floor(half_width);
        precise float integral = geometry.y * whole;
        precise float fractional = geometry.y * (half_width - whole);
        return integral + ceil(fractional);
    }
    vec4 sd = timing_profile_sd_sample_geometry(mode);
    if (width == sd.x)
        return geometry.z;
    if (width == sd.z)
        return geometry.w;
    return uintBitsToFloat(0x7fc00000u);
}

// Packs the field in either pixel or working samples into a nearly square
// power-of-two grid, independently of allocation size.
//
// Parameters:
//   - `data_length`: length of the data to be packed
//
// Returns: the width of the nearly square power-of-two grid
float contract_pixel_packed_width(float data_length)
{
    return exp2(ceil(log2(sqrt(max(ceil(data_length), 1.0)))));
}

#endif  // CONTRACT_STORAGE_API_INC
